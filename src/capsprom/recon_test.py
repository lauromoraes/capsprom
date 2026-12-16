"""Score literature-trained final models on the `recon` test panels (negative-control reading).

A release of a model contract's test gate may carry `scope.recon_test`. Then the same final
models that scored the `orig-common-v1` test panels score, instead, the test partition of each
dataset's `recon-genomic-v3` build: the same positives (checked, R-856) against one
`genomic_gc_matched` control per positive, never a source negative. The stage is the one the
model's own test loader built and checked; only its panels, its output folder and the rule (ii)
sensitivity (defined for the `orig-common-v1` identity only) change. Descriptive; nothing read
here feeds a lock, epoch, threshold, feature, or model choice.
"""

from __future__ import annotations

import csv
import dataclasses
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.common_training import materialized_dataset_id
from .data.loading import sha256_file
from .g3_test import COLUMNS
from .recon_global import read_recon_records

TEST_DIR = "test_recon"


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_panels(root: Path, spec: Mapping[str, Any], datasets: tuple[str, ...], out: Path) -> dict[str, tuple[Path, str]]:
    """One recon test panel per materialized dataset, from its hash-checked records.csv."""

    orig, recon = (root / spec[k] for k in ("orig_training_contract", "recon_training_contract"))
    for path, key in ((orig, "orig_training_contract_sha256"), (recon, "recon_training_contract_sha256")):
        if sha256_file(path) != spec[key]:
            raise ValueError(f"{path.name} differs from the release")
    orig, recon = _load(orig), _load(recon)
    pins = {e["dataset_id"]: e for e in recon["data"]["established"]["datasets"]}
    by_materialized = {materialized_dataset_id(orig, e): e["dataset_id"] for e in orig["data"]["established"]["datasets"]}
    records_pins = spec.get("records_sha256", {})  # builds whose manifest stays on another host (R-198)
    panels = {}
    for dataset in datasets:
        pin = pins[by_materialized[dataset]]
        rows = [r for r in read_recon_records(root / spec["builds_root"] / pin["identity"], pin["build_manifest_sha256"],
                                              records_pins.get(pin["identity"])) if r.partition == "test"]  # fmt: skip
        path = out / f"{dataset}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            writer.writerows((r.record_id, r.sequence, r.label, r.group, r.negative_family) for r in rows)
        panels[dataset] = (path, sha256_file(path))
    return panels


def apply(stage: Any, root: Path, release_path: Path | None) -> Any:
    """The stage unchanged, or retargeted to the recon panels when the release says so."""

    spec = _load(release_path)["scope"].get("recon_test") if release_path is not None else None
    if spec is None:
        return stage
    out = dataclasses.replace(stage, test_dir=TEST_DIR)
    panels = write_panels(root, spec, stage.datasets, out.output_dir / "panels")
    changes: dict[str, Any] = {"panels": panels, "rule_ii_removed": frozenset(), "rule_ii_expected": {}}
    if hasattr(stage, "experiment"):
        changes["experiment"] = f"{stage.experiment}-recon"
    return dataclasses.replace(out, **changes)


def _rows(path: Path) -> dict[str, tuple[int, float, int]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["record_id"]: (int(r["label"]), float(r["y_score"]), int(r["y_pred"])) for r in csv.DictReader(handle)}


def _prior_shift_threshold(fitted: float, panel: float) -> float:
    """The 0.5 threshold of a score fitted at prior `fitted`, moved to a panel of prior `panel`."""

    odds = (fitted * (1.0 - panel)) / (panel * (1.0 - fitted))
    return odds / (1.0 + odds)


def panel_pair(orig: Path, recon: Path, match_prevalence: bool = False,
               recalibrate_threshold: bool = False) -> dict[str, float]:  # fmt: skip
    """MCC and AUROC of one model on both panels, the orig panel cut to the recon positives.

    With `match_prevalence`, the orig negatives carry the weight that puts the orig panel at the
    recon panel's class ratio, so the MCC drop is not read across a change in prevalence; MCC
    depends on prevalence, AUROC does not, so AUROC is left unweighted and is unchanged.

    With `recalibrate_threshold`, each panel is scored at the prior-shift threshold instead of the
    stored 0.5 labels: the models were fitted at the orig panel's class ratio, so on a panel of a
    different ratio their 0.5 is misplaced. The shift uses the two panels' class ratios only, never
    a score, so nothing is selected from the test. AUROC is threshold-free and is unchanged.
    """

    from sklearn.metrics import matthews_corrcoef, roc_auc_score

    o, r = _rows(orig), _rows(recon)
    positives = {k for k, (y, _, _) in r.items() if y == 1}
    missing = positives - {k for k, (y, _, _) in o.items() if y == 1}
    if missing:
        raise ValueError(f"{len(missing)} recon positives are not orig positives in {orig.name}")
    shared = [v for k, v in o.items() if v[0] == 0 or k in positives]
    out = {}
    recon_rows = list(r.values())
    recon_pos = sum(v[0] for v in recon_rows)
    recon_neg = len(recon_rows) - recon_pos
    fitted = sum(v[0] for v in o.values()) / len(o)  # the ratio the models were fitted at
    for name, rows in (("orig", shared), ("recon", recon_rows)):
        y = [v[0] for v in rows]
        weight = None
        if match_prevalence and name == "orig" and recon_pos:
            negatives = len(y) - sum(y)
            if negatives:
                scale = sum(y) * (recon_neg / recon_pos) / negatives
                weight = [1.0 if label == 1 else scale for label in y]
        predicted = [v[2] for v in rows]
        panel = sum(y) / len(y)
        if recalibrate_threshold and 0.0 < fitted < 1.0 and 0.0 < panel < 1.0:
            cut = _prior_shift_threshold(fitted, panel)
            out[f"{name}_threshold"] = cut
            predicted = [int(v[1] > cut) for v in rows]
        out[f"{name}_mcc"] = float(matthews_corrcoef(y, predicted, sample_weight=weight))
        out[f"{name}_auroc"] = float(roc_auc_score(y, [v[1] for v in rows]))
    return out


def readout(models: Mapping[str, Mapping[str, Mapping[int, tuple[Path, Path]]]], clusters: Mapping[str, str],
            scopes: Mapping[str, str], uncertainty: Mapping[str, Any],
            match_prevalence: bool = False, recalibrate_threshold: bool = False) -> dict[str, Any]:  # fmt: skip
    """Per model: the orig - recon drop per dataset (median over seeds), per cluster, and over clusters.

    `models[model][dataset][seed]` gives the (orig, recon) prediction files of one fitted model.
    """

    from .statistical_comparison import (PairedSeedMcc, aggregate_dependency_clusters, aggregate_paired_seed_mcc,
                                         cluster_median_bootstrap_interval)  # fmt: skip

    report: dict[str, Any] = {"selection_use": "forbidden", "p_values": "none (descriptive reading)",
                              "prevalence_matched": match_prevalence,
                              "threshold_recalibrated": recalibrate_threshold, "models": {}}  # fmt: skip
    for model, datasets in models.items():
        per_dataset = {d: {s: panel_pair(*files, match_prevalence=match_prevalence,
                                         recalibrate_threshold=recalibrate_threshold)
                           for s, files in seeds.items()} for d, seeds in datasets.items()}  # fmt: skip
        entry: dict[str, Any] = {"datasets": per_dataset}
        for metric in ("mcc", "auroc"):
            for scope in ("primary", "sensitivity"):
                records = [PairedSeedMcc(d, clusters[d], s, v[f"orig_{metric}"], v[f"recon_{metric}"])
                           for d, seeds in per_dataset.items() if scopes[d] == scope for s, v in seeds.items()]  # fmt: skip
                if not records:
                    continue
                effects = []
                for d in sorted({r.dataset_id for r in records}):
                    mine = [r for r in records if r.dataset_id == d]
                    effects += aggregate_paired_seed_mcc(mine, sorted(r.seed for r in mine))
                cluster_effects = aggregate_dependency_clusters(effects)
                values = [c.median_effect for c in cluster_effects]
                entry[f"{scope}_{metric}_drop"] = {
                    "clusters": len(values), "datasets": len(effects),
                    "dataset_drops": {e.dataset_id: e.median_effect for e in effects},
                    "drops_positive": sum(v > 0 for v in values), "ties": sum(v == 0 for v in values),
                    "drops_negative": sum(v < 0 for v in values),
                    **cluster_median_bootstrap_interval(cluster_effects, confidence=float(uncertainty["confidence"]),
                                                        resamples=int(uncertainty["resamples"]), seed=int(uncertainty["seed"])),
                }  # fmt: skip
        report["models"][model] = entry
    return report
