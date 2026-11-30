"""Descriptive test reports of the local G3 final models (second test release, R-331).

Release configs/capsprom_g3_local_final_v1_test_descriptive_release_v1.yaml. It trains no
CapsProm model and scores no checkpoint: it reads the row predictions that the first test
release returned (capsprom.g3_test), each checked against the test plan state that this
release pins, and adds the other descriptive reports of training contract v2:

- the GC-only and CDS-only one-feature references (R-052, R-211): a logistic regression with
  intercept and no penalty on the GC fraction or the CDS base fraction of the 81 nt window,
  fitted on the training partitions of the build only, decided as the models are (positive
  only above 0.5); MCC with its homology-group interval, AUROC, and the paired difference
  of each strategy's seed median from each reference on the same resamples;
- the coding, non-coding, and mixed strata, and intragenic and intergenic positives against
  all negatives (R-223, specs/negative_control_protocol_v2.md section 6): a locus is coding
  when at least 41 of its 81 bases fall in a CDS on either strand of the RefSeq annotation of
  its exact assembly; a record is coding only when every locus is, non-coding only when none
  is, and mixed otherwise; a stratum or subset with fewer than 30 positives or 30 negatives
  gets counts only;
- the per-source reading of protocol v6 (CDBProm and CNNProm against iPro-MP), within each
  analysis scope.

Everything here is descriptive, outside the Holm family, and never used for selection.
"""

from __future__ import annotations

import bisect
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import yaml

from .data.cds_controls import read_gff
from .data.loading import sha256_file
from .g3_final import FinalStage
from .g3_test import GATE, STRATEGIES, decide, open_protocol
from .recon_global import check_release
from .state import write_json_atomic
from .statistical_comparison import group_bootstrap_mcc_intervals

WINDOW = 81
CODING_BASES = 41  # R-211: at least 41 of the 81 bases in a CDS on either strand
MINIMUM = 30  # R-223 D5: fewer positives or negatives than this gets counts only
REFERENCES = ("gc_only", "cds_only")
STRATA = ("coding", "non_coding", "mixed")
SOURCES = (("cdbprom-", "cdbprom_cnnprom"), ("cnnprom-", "cdbprom_cnnprom"), ("ipro-mp-", "ipro_mp"))


@dataclass(frozen=True)
class Build:
    records: Path
    records_sha256: str  # pinned by training contract v2
    loci: Path
    loci_sha256: str  # from the build manifest whose records hash is the pinned one


@dataclass(frozen=True)
class DescriptiveStage:
    contract_sha256: str
    release_sha256: str
    datasets: tuple[str, ...]
    scopes: Mapping[str, str]
    seeds: tuple[int, ...]
    test_dir: Path  # output folder of the first test release
    test_plan_sha256: str
    builds: Mapping[str, Build]
    annotations: tuple[Path, ...]  # hash-checked RefSeq GFF3 files, one per assembly
    uncertainty: Mapping[str, Any]

    @property
    def output_dir(self) -> Path:
        return self.test_dir / "descriptive"


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_descriptive_stage(stage: FinalStage, root: Path, release_path: Path | None) -> DescriptiveStage:
    """Check the release and every pin it names; the contract alone never opens this stage."""

    if release_path is None:
        raise ValueError("the descriptive test stage needs its release")
    release_sha256 = check_release(release_path, "final_contract_sha256", stage.sha256, GATE)
    scope = _load(release_path)["scope"]
    uncertainty = open_protocol(root, scope)
    if not scope.get("test_plan_state_sha256"):
        raise ValueError("the release does not pin the test plan state of the first test release")
    if [int(seed) for seed in scope["seeds"]] != list(stage.seeds):
        raise ValueError("the release seeds differ from the stage-3 contract")
    annotations = []
    for entry in scope["annotations"]:
        path = root / entry["path"]
        if sha256_file(path) != entry["sha256"]:
            raise ValueError(f"annotation differs from the release pin: {entry['path']}")
        annotations.append(path)
    from .data.common_training import materialized_dataset_id

    contract = stage.study.training_contract
    patterns = contract["data"]["established"]["records_path_patterns"]
    builds, scopes = {}, {}
    for entry in contract["data"]["established"]["datasets"]:
        dataset = materialized_dataset_id(contract, entry)
        records = root / patterns[entry["build"]].replace("<dataset_id>", entry["dataset_id"])
        manifest = json.loads((records.parent / "build_manifest.json").read_text(encoding="utf-8"))
        if manifest["outputs"]["records.csv"] != entry["records_sha256"]:
            raise ValueError(f"the build manifest of {dataset} names other records")
        builds[dataset] = Build(records, entry["records_sha256"], records.parent / "loci.csv",
                                manifest["outputs"]["loci.csv"])  # fmt: skip
        scopes[dataset] = entry["analysis_scope"]
    return DescriptiveStage(
        contract_sha256=stage.sha256, release_sha256=release_sha256, datasets=stage.study.datasets,
        scopes=scopes, seeds=stage.seeds, test_dir=stage.output_root / "test",
        test_plan_sha256=scope["test_plan_state_sha256"], builds=builds, annotations=tuple(annotations),
        uncertainty=uncertainty,
    )  # fmt: skip


def cds_intervals(paths: Sequence[Path]) -> dict[str, tuple[list[int], list[int]]]:
    """Merged CDS intervals (either strand, zero-based, end-exclusive) per sequence id.

    A sequence id found in two annotation files stops the run: each assembly enters once.
    """

    owner: dict[str, Path] = {}
    raw: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for path in paths:
        seen = set()
        for feature in read_gff(path):
            seen.add(feature.seqid)
            if feature.feature_type == "CDS":
                raw[feature.seqid].append((feature.start, feature.end))
        for seqid in seen:
            if seqid in owner:
                raise ValueError(f"{seqid} is in two annotations: {owner[seqid].name} and {path.name}")
            owner[seqid] = path
    merged = {}
    for seqid in owner:
        starts: list[int] = []
        ends: list[int] = []
        for start, end in sorted(raw.get(seqid, [])):
            if ends and start <= ends[-1]:
                ends[-1] = max(ends[-1], end)
            else:
                starts.append(start)
                ends.append(end)
        merged[seqid] = (starts, ends)
    return merged


def cds_bases(intervals: tuple[list[int], list[int]], start: int, end: int) -> int:
    """Bases of [start, end) inside the merged CDS intervals."""

    starts, ends = intervals
    total = 0
    for i in range(bisect.bisect_right(ends, start), len(starts)):
        if starts[i] >= end:
            break
        total += min(end, ends[i]) - max(start, starts[i])
    return total


def covariates(build: Build, intervals: Mapping[str, tuple[list[int], list[int]]]) -> dict[str, dict[str, Any]]:
    """Per record: partition, label, sequence GC fraction, mean CDS base fraction, and stratum."""

    for path, sha in ((build.records, build.records_sha256), (build.loci, build.loci_sha256)):
        if sha256_file(path) != sha:
            raise ValueError(f"build file differs from its pin: {path}")
    loci: dict[str, list[int]] = defaultdict(list)
    with build.loci.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            start, end = int(row["start"]), int(row["end"])
            if end - start != WINDOW:
                raise ValueError(f"locus of {row['record_id']} is not {WINDOW} nt")
            if row["contig"] not in intervals:
                raise ValueError(f"no registered annotation holds {row['contig']}")
            loci[row["record_id"]].append(cds_bases(intervals[row["contig"]], start, end))
    table = {}
    with build.records.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            bases = loci.get(row["record_id"])
            if not bases:
                raise ValueError(f"record {row['record_id']} has no locus")
            coding = [b >= CODING_BASES for b in bases]
            sequence = row["sequence"].upper()
            table[row["record_id"]] = {
                "partition": row["partition"], "label": int(row["label"]), "group": row["group"],
                "n_loci": len(bases), "gc_only": (sequence.count("G") + sequence.count("C")) / len(sequence),
                "cds_only": float(np.mean(bases)) / WINDOW,
                "stratum": "coding" if all(coding) else "non_coding" if not any(coding) else "mixed",
            }  # fmt: skip
    return table


def reference_scores(table: Mapping[str, Mapping[str, Any]], test_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Fit each one-feature reference on the training partitions and score the test rows."""

    from sklearn.linear_model import LogisticRegression

    train = [row for row in table.values() if row["partition"].startswith("train:")]
    labels = np.array([row["label"] for row in train])
    fitted = {}
    for name in REFERENCES:
        model = LogisticRegression(C=np.inf).fit(np.array([[row[name]] for row in train]), labels)
        scores = model.predict_proba(np.array([[table[i][name]] for i in test_ids]))[:, 1]
        fitted[name] = {"scores": scores, "y_pred": decide(scores), "training_rows": len(train),
                        "coefficient": float(model.coef_[0][0]), "intercept": float(model.intercept_[0])}  # fmt: skip
    return fitted


def _read_predictions(path: Path, sha256: str) -> dict[str, list]:
    if sha256_file(path) != sha256:
        raise ValueError(f"prediction file differs from the test plan state: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {"record_id": [r["record_id"] for r in rows], "label": [int(r["label"]) for r in rows],
            "group": [r["group"] for r in rows], "y_score": [float(r["y_score"]) for r in rows],
            "y_pred": [int(r["y_pred"]) for r in rows]}  # fmt: skip


def _auroc(labels: np.ndarray, scores: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(labels, scores))


def _block(stage: DescriptiveStage, mask: np.ndarray, labels: np.ndarray, groups: Sequence[str],
           decisions: Mapping[str, np.ndarray], scores: Mapping[str, np.ndarray]) -> dict[str, Any]:  # fmt: skip
    """MCC with intervals and AUROC of every model and reference on the rows of `mask`."""

    y = labels[mask]
    entry: dict[str, Any] = {"positives": int(y.sum()), "negatives": int((1 - y).sum())}
    if entry["positives"] < MINIMUM or entry["negatives"] < MINIMUM:
        entry["counts_only"] = True
        return entry
    summaries = {f"{k}:seed_median": [f"{k}:{s}" for s in stage.seeds] for k in STRATEGIES}
    differences = {f"{k}-{r}": (f"{k}:seed_median", r) for k in STRATEGIES for r in REFERENCES}
    intervals = group_bootstrap_mcc_intervals(
        y, [g for g, m in zip(groups, mask) if m], {key: v[mask] for key, v in decisions.items()},
        resamples=stage.uncertainty["bootstrap_resamples"], random_seed=stage.uncertainty["resampling_seed"],
        confidence_level=stage.uncertainty["confidence_level"], summaries=summaries, differences=differences,
    )  # fmt: skip
    auroc = {key: _auroc(y, v[mask]) for key, v in scores.items()}
    entry["strategies"] = {
        k: {"seed_median": dict(intervals[f"{k}:seed_median"],
                                auroc=float(np.median([auroc[f"{k}:{s}"] for s in stage.seeds]))),
            "seeds": {str(s): dict(intervals[f"{k}:{s}"], auroc=auroc[f"{k}:{s}"]) for s in stage.seeds},
            "margin_over": {r: intervals[f"{k}-{r}"] for r in REFERENCES}}
        for k in STRATEGIES
    }  # fmt: skip
    entry["references"] = {r: dict(intervals[r], auroc=auroc[r]) for r in REFERENCES}
    return entry


def _positive_side(stage: DescriptiveStage, keep: np.ndarray, labels: np.ndarray,
                   decisions: Mapping[str, np.ndarray], scores: Mapping[str, np.ndarray]) -> dict[str, Any]:  # fmt: skip
    """AUROC and recall of one positive subset against all negatives (R-223 D3); no MCC."""

    mask = keep | (labels == 0)
    y = labels[mask]
    entry: dict[str, Any] = {"positives": int(y.sum()), "negatives": int((1 - y).sum())}
    if entry["positives"] < MINIMUM or entry["negatives"] < MINIMUM:
        entry["counts_only"] = True
        return entry
    auroc = {key: _auroc(y, v[mask]) for key, v in scores.items()}
    recall = {key: float(v[keep].mean()) for key, v in decisions.items()}
    entry["strategies"] = {
        k: {"seed_median": {"auroc": float(np.median([auroc[f"{k}:{s}"] for s in stage.seeds])),
                            "recall": float(np.median([recall[f"{k}:{s}"] for s in stage.seeds]))},
            "seeds": {str(s): {"auroc": auroc[f"{k}:{s}"], "recall": recall[f"{k}:{s}"]} for s in stage.seeds}}
        for k in STRATEGIES
    }  # fmt: skip
    entry["references"] = {r: {"auroc": auroc[r], "recall": recall[r]} for r in REFERENCES}
    return entry


def dataset_report(stage: DescriptiveStage, dataset: str, jobs: Sequence[Mapping[str, Any]],
                   intervals: Mapping[str, tuple[list[int], list[int]]]) -> dict[str, Any]:  # fmt: skip
    table = covariates(stage.builds[dataset], intervals)
    reference = None
    decisions: dict[str, np.ndarray] = {}
    scores: dict[str, np.ndarray] = {}
    for job in jobs:
        path = stage.test_dir / "predictions" / dataset / f"seed-{job['seed']}-{job['strategy']}.csv"
        rows = _read_predictions(path, job["predictions_sha256"])
        if reference is None:
            reference = rows
        elif rows["record_id"] != reference["record_id"]:
            raise ValueError(f"prediction files of {dataset} do not share their rows")
        key = f"{job['strategy']}:{job['seed']}"
        decisions[key], scores[key] = np.array(rows["y_pred"]), np.array(rows["y_score"])
    assert reference is not None
    ids = reference["record_id"]
    test_ids = [i for i, row in table.items() if row["partition"] == "test"]
    if sorted(ids) != sorted(test_ids):
        raise ValueError(f"the predictions of {dataset} do not cover exactly the test partition of its build")
    labels = np.array(reference["label"])
    if [table[i]["label"] for i in ids] != reference["label"]:
        raise ValueError(f"prediction labels of {dataset} differ from its build")
    fitted = reference_scores(table, ids)
    for name, fit in fitted.items():
        decisions[name], scores[name] = fit["y_pred"], fit["scores"]
    stratum = np.array([table[i]["stratum"] for i in ids])
    groups = reference["group"]
    everything = np.ones(len(ids), dtype=bool)
    positives = labels == 1
    _write_covariates(stage.output_dir / "covariates" / f"{dataset}.csv", table)
    return {
        "analysis_scope": stage.scopes[dataset],
        "rows": len(ids),
        "multi_locus_rows": int(sum(table[i]["n_loci"] > 1 for i in ids)),
        "references": {name: {k: fit[k] for k in ("training_rows", "coefficient", "intercept")}
                       for name, fit in fitted.items()},  # fmt: skip
        "panel": _block(stage, everything, labels, groups, decisions, scores),
        "strata": {s: _block(stage, stratum == s, labels, groups, decisions, scores) for s in STRATA},
        "intragenic_fraction": float((stratum[positives] == "coding").mean()),
        "positive_side": {
            "intragenic": _positive_side(stage, positives & (stratum == "coding"), labels, decisions, scores),
            "intergenic": _positive_side(stage, positives & (stratum == "non_coding"), labels, decisions, scores),
        },
    }


def _write_covariates(path: Path, table: Mapping[str, Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    columns = ["record_id", "partition", "label", "n_loci", "gc_only", "cds_only", "stratum"]
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for record_id, row in table.items():
            writer.writerow([record_id] + [row[c] for c in columns[1:]])
    temporary.replace(path)


def source_family(dataset: str) -> str:
    return next(family for prefix, family in SOURCES if dataset.startswith(prefix))


def per_source(datasets: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Median over datasets of the panel MCC and margins, by analysis scope and source family."""

    cells: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for dataset, entry in datasets.items():
        cells[(entry["analysis_scope"], source_family(dataset))].append(entry["panel"])
    reading = {}
    for (scope, family), panels in sorted(cells.items()):
        usable = [p for p in panels if not p.get("counts_only")]
        cell: dict[str, Any] = {"datasets": len(panels), "with_metrics": len(usable)}
        if usable:
            for k in STRATEGIES:
                cell[k] = float(np.median([p["strategies"][k]["seed_median"]["mcc"] for p in usable]))
                for r in REFERENCES:
                    cell[f"{k}-{r}"] = float(np.median([p["strategies"][k]["margin_over"][r]["mcc"] for p in usable]))
            for r in REFERENCES:
                cell[r] = float(np.median([p["references"][r]["mcc"] for p in usable]))
        reading.setdefault(scope, {})[family] = cell
    return reading


def run_descriptive(stage: DescriptiveStage) -> dict[str, Any]:
    """Write the descriptive report after checking the test plan state and every prediction file."""

    plan_path = stage.test_dir / "plan_state.json"
    if not plan_path.exists() or sha256_file(plan_path) != stage.test_plan_sha256:
        raise ValueError("the test plan state differs from the one the release pins")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["contract_sha256"] != stage.contract_sha256:
        raise ValueError("the test plan state belongs to another stage-3 contract")
    expected = {(d, s, k) for d in stage.datasets for s in stage.seeds for k in STRATEGIES}
    if {(j["dataset"], j["seed"], j["strategy"]) for j in plan["jobs"] if j["status"] == "completed"} != expected:
        raise ValueError("the first test release has not completed every score job")
    intervals = cds_intervals(stage.annotations)
    datasets = {d: dataset_report(stage, d, [j for j in plan["jobs"] if j["dataset"] == d], intervals)
                for d in stage.datasets}  # fmt: skip
    report = {
        "contract_sha256": stage.contract_sha256,
        "release_sha256": stage.release_sha256,
        "test_plan_sha256": stage.test_plan_sha256,
        "uncertainty": dict(stage.uncertainty, bootstrap_unit="homology_group"),
        "rules": {"coding_bases": CODING_BASES, "window": WINDOW, "minimum_per_class": MINIMUM,
                  "reference_model": "logistic regression, one feature, intercept, no penalty, training partitions",
                  "threshold": "positive only above 0.5"},  # fmt: skip
        "status": "descriptive; outside the Holm family; never used for selection",
        "datasets": datasets,
        "per_source": per_source(datasets),
    }
    write_json_atomic(stage.output_dir / "descriptive_report.json", report)
    return report
