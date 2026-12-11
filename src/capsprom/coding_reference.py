"""Coding-fraction reference and coding strata of the local final models (configs/coding_reference_v1.yaml).

The descriptive reports of specs/negative_control_protocol_v2.md section 6 (R-211, R-223) for
the final models of G3 refit v3, G2a, G1 and G0 on both test panels, orig-common-v1 and recon
(the genomic GC-matched controls). It trains no model and scores no checkpoint: it reads the
row predictions each authorized test release returned, every file checked against its plan
state, and the builds, coordinates and annotations of each dataset. Per model, panel and
dataset: the GC-only and CDS-only one-feature references fitted on the training partitions of
the panel's own build, the coding, non-coding and mixed strata, and intragenic and intergenic
positives against all negatives. Descriptive, outside every Holm family, never used for
selection. The core rules are those of capsprom.g3_test_descriptive.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import yaml

from .data.loading import sha256_file
from .eda import eligible_scope as es
from .g3_test import open_protocol
from .g3_test_descriptive import (
    CODING_BASES,
    MINIMUM,
    REFERENCES,
    STRATA,
    WINDOW,
    _auroc,
    cds_bases,
    reference_scores,
    source_family,
)
from .recon_global import check_release, read_recon_records
from .state import write_json_atomic
from .statistical_comparison import group_bootstrap_mcc_intervals

GATE = "descriptive_reading_enabled"
PANELS = ("orig", "recon")


@dataclass(frozen=True)
class Source:
    """One test release output: its plan state and the folder of its prediction files."""

    plan_state: Path
    plan_state_sha256: str
    predictions: Path
    datasets: tuple[str, ...] | None  # None: every dataset the plan state scores


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def prediction_name(job: Mapping[str, Any]) -> tuple[str, str]:
    """(member, file name) of one plan-state job: neural strategies A and C, or a G0 family."""

    if "strategy" in job:
        return job["strategy"], f"seed-{job['seed']}-{job['strategy']}.csv"
    return job["family"], f"{job['family']}-seed-{job['seed']}.csv"


def source_jobs(root: Path, source: Source, dataset: str) -> list[tuple[str, str, Path, str]]:
    """(member, key, path, sha256) of every completed job of `dataset` in a hash-checked plan state."""

    if sha256_file(root / source.plan_state) != source.plan_state_sha256:
        raise ValueError(f"plan state differs from the release pin: {source.plan_state}")
    plan = json.loads((root / source.plan_state).read_text(encoding="utf-8"))
    jobs = []
    for job in plan["jobs"]:
        if job["dataset"] != dataset:
            continue
        if job["status"] != "completed":
            raise ValueError(f"an incomplete job of {dataset} in {source.plan_state}")
        member, name = prediction_name(job)
        jobs.append(
            (
                member,
                f"{member}:{job['seed']}",
                root / source.predictions / dataset / name,
                job["predictions_sha256"],
            )
        )
    return jobs


def read_intervals(paths: Sequence[Path]) -> dict[str, tuple[list[int], list[int]]]:
    """Merged CDS intervals per sequence id from RefSeq GFF3 or GenBank files."""

    merged: dict[str, tuple[list[int], list[int]]] = {}
    for path in paths:
        reader = (
            es.read_cds_intervals
            if path.name.endswith(".gff.gz")
            else es.read_cds_intervals_genbank
        )
        intervals = reader(path)
        if not any(starts for starts, _ in intervals.values()):
            raise ValueError(f"annotation without CDS: {path}")
        merged.update(intervals)
    return merged


def orig_loci(path: Path) -> dict[str, list[tuple[str, int, int]]]:
    loci: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            loci[row["record_id"]].append((row["contig"], int(row["start"]), int(row["end"])))
    return loci


def recon_loci(
    ledger: Path, positives: Mapping[str, list[tuple[str, int, int]]]
) -> dict[str, list[tuple[str, int, int]]]:
    """The positives' build loci, and each genomic control's own window from the pair ledger."""

    loci = dict(positives)
    with ledger.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["control_id"]:
                loci[row["control_id"]] = [
                    (row["contig"], int(row["control_start"]), int(row["control_end"]))
                ]
    return loci


def covariate_table(rows: Sequence[Mapping[str, Any]], loci: Mapping[str, Sequence[tuple[str, int, int]]],
                    intervals: Mapping[str, tuple[list[int], list[int]]]) -> dict[str, dict[str, Any]]:  # fmt: skip
    """Per record: partition, label, group, GC fraction, mean CDS base fraction and stratum (R-211, R-223 D4)."""

    table = {}
    for row in rows:
        windows = loci.get(row["record_id"])
        if not windows:
            raise ValueError(f"record {row['record_id']} has no locus")
        bases = []
        for contig, start, end in windows:
            if end - start != WINDOW:
                raise ValueError(f"locus of {row['record_id']} is not {WINDOW} nt")
            if contig not in intervals:
                raise ValueError(f"no registered annotation holds {contig}")
            bases.append(cds_bases(intervals[contig], start, end))
        coding = [b >= CODING_BASES for b in bases]
        sequence = row["sequence"].upper()
        table[row["record_id"]] = {
            "partition": row["partition"], "label": int(row["label"]), "group": str(row["group"]), "n_loci": len(bases),
            "gc_only": (sequence.count("G") + sequence.count("C")) / len(sequence),
            "cds_only": float(np.mean(bases)) / WINDOW,
            "stratum": "coding" if all(coding) else "non_coding" if not any(coding) else "mixed",
        }  # fmt: skip
    return table


def _read(path: Path, sha256: str) -> dict[str, list]:
    if sha256_file(path) != sha256:
        raise ValueError(f"prediction file differs from its plan state: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {"record_id": [r["record_id"] for r in rows], "label": [int(r["label"]) for r in rows],
            "group": [r["group"] for r in rows], "y_score": np.array([float(r["y_score"]) for r in rows]),
            "y_pred": np.array([int(r["y_pred"]) for r in rows])}  # fmt: skip


def block(uncertainty: Mapping[str, Any], members: Mapping[str, Sequence[str]], mask: np.ndarray, labels: np.ndarray,
          groups: Sequence[str], decisions: Mapping[str, np.ndarray], scores: Mapping[str, np.ndarray]) -> dict[str, Any]:  # fmt: skip
    """MCC with homology-group intervals and AUROC of every member and reference on the rows of `mask`."""

    y = labels[mask]
    entry: dict[str, Any] = {"positives": int(y.sum()), "negatives": int((1 - y).sum())}
    if entry["positives"] < MINIMUM or entry["negatives"] < MINIMUM:
        entry["counts_only"] = True
        return entry
    summaries = {f"{m}:seed_median": list(keys) for m, keys in members.items()}
    differences = {f"{m}-{r}": (f"{m}:seed_median", r) for m in members for r in REFERENCES}
    intervals = group_bootstrap_mcc_intervals(
        y, [g for g, keep in zip(groups, mask) if keep], {k: v[mask] for k, v in decisions.items()},
        resamples=uncertainty["bootstrap_resamples"], random_seed=uncertainty["resampling_seed"],
        confidence_level=uncertainty["confidence_level"], summaries=summaries, differences=differences,
    )  # fmt: skip
    auroc = {k: _auroc(y, v[mask]) for k, v in scores.items()}
    entry["members"] = {
        m: {"seed_median": dict(intervals[f"{m}:seed_median"], auroc=float(np.median([auroc[k] for k in keys]))),
            "seeds": {k: dict(intervals[k], auroc=auroc[k]) for k in keys},
            "margin_over": {r: intervals[f"{m}-{r}"] for r in REFERENCES}}
        for m, keys in members.items()
    }  # fmt: skip
    entry["references"] = {r: dict(intervals[r], auroc=auroc[r]) for r in REFERENCES}
    return entry


def positive_side(members: Mapping[str, Sequence[str]], keep: np.ndarray, labels: np.ndarray,
                  decisions: Mapping[str, np.ndarray], scores: Mapping[str, np.ndarray]) -> dict[str, Any]:  # fmt: skip
    """AUROC and recall of one positive subset against all negatives (R-223 D3); no MCC."""

    mask = keep | (labels == 0)
    y = labels[mask]
    entry: dict[str, Any] = {"positives": int(y.sum()), "negatives": int((1 - y).sum())}
    if entry["positives"] < MINIMUM or entry["negatives"] < MINIMUM:
        entry["counts_only"] = True
        return entry
    auroc = {k: _auroc(y, v[mask]) for k, v in scores.items()}
    recall = {k: float(v[keep].mean()) for k, v in decisions.items()}
    entry["members"] = {m: {"auroc": float(np.median([auroc[k] for k in keys])),
                            "recall": float(np.median([recall[k] for k in keys]))} for m, keys in members.items()}  # fmt: skip
    entry["references"] = {r: {"auroc": auroc[r], "recall": recall[r]} for r in REFERENCES}
    return entry


def dataset_report(uncertainty: Mapping[str, Any], table: Mapping[str, Mapping[str, Any]],
                   jobs: Sequence[tuple[str, str, Path, str]]) -> dict[str, Any]:  # fmt: skip
    """One model on one panel of one dataset."""

    members: dict[str, list[str]] = defaultdict(list)
    decisions: dict[str, np.ndarray] = {}
    scores: dict[str, np.ndarray] = {}
    reference = None
    for member, key, path, sha in jobs:
        rows = _read(path, sha)
        if reference is None:
            reference = rows
        elif rows["record_id"] != reference["record_id"]:
            raise ValueError(f"prediction files do not share their rows: {path}")
        members[member].append(key)
        decisions[key], scores[key] = rows["y_pred"], rows["y_score"]
    if reference is None:
        raise ValueError("no prediction file")
    ids = reference["record_id"]
    if sorted(ids) != sorted(i for i, row in table.items() if row["partition"] == "test"):
        raise ValueError("the predictions do not cover exactly the test partition of the build")
    if [table[i]["label"] for i in ids] != reference["label"]:
        raise ValueError("prediction labels differ from the build")
    labels = np.array(reference["label"])
    fitted = reference_scores(table, ids)
    for name, fit in fitted.items():
        decisions[name], scores[name] = fit["y_pred"], fit["scores"]
    stratum = np.array([table[i]["stratum"] for i in ids])
    positives = labels == 1
    groups = reference["group"]
    return {
        "rows": len(ids),
        "multi_locus_rows": int(sum(table[i]["n_loci"] > 1 for i in ids)),
        "references": {
            name: {k: fit[k] for k in ("training_rows", "coefficient", "intercept")}
            for name, fit in fitted.items()
        },
        "panel": block(
            uncertainty, members, np.ones(len(ids), dtype=bool), labels, groups, decisions, scores
        ),
        "strata": {
            s: block(uncertainty, members, stratum == s, labels, groups, decisions, scores)
            for s in STRATA
        },
        "stratum_counts": {
            s: {
                "positives": int(((stratum == s) & positives).sum()),
                "negatives": int(((stratum == s) & ~positives).sum()),
            }
            for s in STRATA
        },  # fmt: skip
        "intragenic_fraction": float((stratum[positives] == "coding").mean()),
        "positive_side": {
            "intragenic": positive_side(
                members, positives & (stratum == "coding"), labels, decisions, scores
            ),
            "intergenic": positive_side(
                members, positives & (stratum == "non_coding"), labels, decisions, scores
            ),
        },
    }


def summary(datasets: Mapping[str, Mapping[str, Any]], scopes: Mapping[str, str]) -> dict[str, Any]:
    """Medians over datasets of panel MCC, AUROC and margins, by analysis scope and source family."""

    cells: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for dataset, entry in datasets.items():
        cells[(scopes[dataset], source_family(dataset))].append(entry["panel"])
        cells[(scopes[dataset], "all")].append(entry["panel"])
    reading: dict[str, Any] = {}
    for (scope, family), panels in sorted(cells.items()):
        usable = [p for p in panels if not p.get("counts_only")]
        cell: dict[str, Any] = {"datasets": len(panels), "with_metrics": len(usable)}
        if usable:
            for m in usable[0]["members"]:
                for metric in ("mcc", "auroc"):
                    cell[f"{m}:{metric}"] = float(
                        np.median([p["members"][m]["seed_median"][metric] for p in usable])
                    )
                for r in REFERENCES:
                    cell[f"{m}-{r}:mcc"] = float(
                        np.median([p["members"][m]["margin_over"][r]["mcc"] for p in usable])
                    )
            for r in REFERENCES:
                for metric in ("mcc", "auroc"):
                    cell[f"{r}:{metric}"] = float(
                        np.median([p["references"][r][metric] for p in usable])
                    )
        reading.setdefault(scope, {})[family] = cell
    return reading


@dataclass(frozen=True)
class Stage:
    root: Path
    contract_sha256: str
    release_sha256: str
    scope: Mapping[str, Any]
    output_dir: Path


def open_stage(root: Path, contract_path: Path, release_path: Path) -> Stage:
    contract_sha256 = sha256_file(root / contract_path)
    if _load(root / contract_path)["execution_gates"].get("owner_contract_approval") is not True:
        raise ValueError("the owner has not approved the contract")
    release_sha256 = check_release(release_path, "contract_sha256", contract_sha256, GATE)
    scope = _load(release_path)["scope"]
    return Stage(root, contract_sha256, release_sha256, scope, root / scope["output"])


def _sources(entries: Sequence[Mapping[str, Any]]) -> list[Source]:
    return [Source(Path(e["plan_state"]), e["plan_state_sha256"], Path(e["predictions"]),
                   tuple(e["datasets"]) if e.get("datasets") else None) for e in entries]  # fmt: skip


def owner(sources: Sequence[Source], dataset: str) -> Source:
    """The source that scores `dataset`: one listing it, else the one without a list (G1 Table 2, as Experiment 2)."""

    listed = [s for s in sources if s.datasets and dataset in s.datasets]
    if len(listed) > 1:
        raise ValueError(f"{dataset} is listed by two sources")
    if listed:
        return listed[0]
    open_ = [s for s in sources if s.datasets is None]
    if len(open_) != 1:
        raise ValueError(f"{dataset} needs exactly one source without a dataset list")
    return open_[0]


def dataset_tables(stage: Stage, entry: Mapping[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Covariate tables of one dataset for both panels, every input checked by hash."""

    root = stage.root
    paths = []
    for annotation in entry["annotations"]:
        path = root / annotation["path"]
        if sha256_file(path) != annotation["sha256"]:
            raise ValueError(f"annotation differs from the release pin: {annotation['path']}")
        paths.append(path)
    intervals = read_intervals(paths)
    orig = root / entry["orig_build"]
    manifest = json.loads((orig / "build_manifest.json").read_text(encoding="utf-8"))
    for name in ("records.csv", "loci.csv"):
        if sha256_file(orig / name) != manifest["outputs"][name]:
            raise ValueError(f"{orig / name} differs from its build manifest")
    if manifest["outputs"]["records.csv"] != entry["orig_records_sha256"]:
        raise ValueError(
            f"the orig build of {entry['dataset']} is not the one the training contract pins"
        )
    with (orig / "records.csv").open(encoding="utf-8", newline="") as handle:
        orig_rows = list(csv.DictReader(handle))
    loci = orig_loci(orig / "loci.csv")
    recon = root / entry["recon_build"]
    recon_rows = [{"record_id": r.record_id, "sequence": r.sequence, "label": r.label, "group": r.group,
                   "partition": r.partition} for r in read_recon_records(recon, entry["recon_build_manifest_sha256"])]  # fmt: skip
    recon_manifest = json.loads((recon / "build_manifest.json").read_text(encoding="utf-8"))
    if sha256_file(recon / "pair_ledger.csv") != recon_manifest["outputs"]["pair_ledger.csv"]:
        raise ValueError(f"{recon / 'pair_ledger.csv'} differs from its build manifest")
    return {
        "orig": covariate_table(orig_rows, loci, intervals),
        "recon": covariate_table(
            recon_rows, recon_loci(recon / "pair_ledger.csv", loci), intervals
        ),
    }


def _write_covariates(path: Path, table: Mapping[str, Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = ["record_id", "partition", "label", "n_loci", "gc_only", "cds_only", "stratum"]
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for record_id, row in table.items():
            writer.writerow([record_id] + [row[c] for c in columns[1:]])
    temporary.replace(path)


def run(stage: Stage) -> dict[str, Any]:
    """Write the report of every model, panel and dataset; the covariate tables stay on the host."""

    scope = stage.scope
    uncertainty = open_protocol(stage.root, scope)
    models = {
        name: {panel: _sources(spec[panel]) for panel in PANELS}
        for name, spec in scope["models"].items()
    }
    scopes = {e["dataset"]: e["analysis_scope"] for e in scope["datasets"]}
    results: dict[str, dict[str, dict[str, Any]]] = {m: {p: {} for p in PANELS} for m in models}
    for entry in scope["datasets"]:
        dataset = entry["dataset"]
        tables = dataset_tables(stage, entry)
        for panel in PANELS:
            _write_covariates(
                stage.output_dir / "covariates" / panel / f"{dataset}.csv", tables[panel]
            )
            for name, panels in models.items():
                jobs = source_jobs(stage.root, owner(panels[panel], dataset), dataset)
                report = dataset_report(uncertainty, tables[panel], jobs)
                results[name][panel][dataset] = dict(report, analysis_scope=scopes[dataset])
        write_json_atomic(
            stage.output_dir / "progress.json", {"done": list(results[next(iter(models))]["orig"])}
        )
    report = {
        "contract_sha256": stage.contract_sha256, "release_sha256": stage.release_sha256,
        "uncertainty": dict(uncertainty, bootstrap_unit="homology_group"),
        "rules": {"coding_bases": CODING_BASES, "window": WINDOW, "minimum_per_class": MINIMUM,
                  "reference_model": "logistic regression, one feature, intercept, no penalty, training partitions of the panel's build",
                  "threshold": "positive only above 0.5"},
        "status": "descriptive; outside every Holm family; never used for selection",
        "models": {m: {p: {"datasets": results[m][p], "summary": summary(results[m][p], scopes)} for p in PANELS}
                   for m in models},
    }  # fmt: skip
    write_json_atomic(stage.output_dir / "coding_reference_report.json", report)
    return report
