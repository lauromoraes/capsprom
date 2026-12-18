"""Descriptive calibration reading of the returned test predictions (raw scores, no calibrator).

Scores each strategy A prediction file with the Brier score, the binary log-loss and the
expected calibration error of evaluation protocol v6 (ten equal-frequency bins), keeps the ten
bins of every seed, and takes the median over seeds per dataset and then over datasets, primary
and sensitivity datasets apart. It tests nothing and selects nothing.

Usage: read_test_calibration.py PREDICTIONS REFERENCE OUTPUT, run from the repository root.
PREDICTIONS holds one folder per model key of MODELS, each with <dataset>/<file>.csv;
REFERENCE is outputs/descriptive_test_metrics_v1.json, whose MCC of the primary datasets this
script must reproduce.
"""

import csv
import json
import re
import statistics
import sys
from pathlib import Path

import numpy as np
import yaml
from sklearn.metrics import brier_score_loss, log_loss, matthews_corrcoef

from capsprom.confirmatory_contrasts import dataset_clusters
from capsprom.evaluation import expected_calibration_error

BINS = 10
MODELS = {  # reference name: (folder, file pattern with the seed as group 1)
    "CapsProm": ("capsprom", r"seed-(\d+)-A\.csv"),
    "Matched CNN": ("matched_cnn", r"seed-(\d+)-A\.csv"),
    "CNNProm": ("cnnprom", r"seed-(\d+)-A\.csv"),
    "LR": ("classical", r"logistic_regression-seed-(\d+)\.csv"),
    "XGB": ("classical", r"xgboost-seed-(\d+)\.csv"),
}
METRICS = ("brier_score", "log_loss", "expected_calibration_error")


def score_file(path: Path) -> dict:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    labels = np.array([int(r["label"]) for r in rows])
    scores = np.array([float(r["y_score"]) for r in rows])
    ece = expected_calibration_error(labels, scores, BINS)
    # the same split as expected_calibration_error, so a diagram drawn from the bins matches the ECE
    bins = [{"n": len(i), "mean_score": float(scores[i].mean()), "positive_fraction": float(labels[i].mean())}
            for i in np.array_split(np.argsort(scores, kind="stable"), min(BINS, len(scores)))]
    rebuilt = sum(b["n"] / len(scores) * abs(b["positive_fraction"] - b["mean_score"]) for b in bins)
    assert abs(rebuilt - ece) < 1e-12, path
    return {
        "brier_score": float(brier_score_loss(labels, scores)),
        "log_loss": float(log_loss(labels, scores, labels=[0, 1])),
        "expected_calibration_error": float(ece),
        "mcc": float(matthews_corrcoef(labels, [int(r["y_pred"]) for r in rows])),
        "records": len(rows),
        "scores_at_0_or_1": int(((scores == 0.0) | (scores == 1.0)).sum()),
        "bins": bins,
    }


def main(predictions: Path, reference_path: Path, output: Path) -> None:
    contrasts = yaml.safe_load(Path("configs/confirmatory_contrasts_v2.yaml").read_text(encoding="utf-8"))
    _, primary = dataset_clusters(contrasts, Path.cwd())
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    result = {
        "inference": "descriptive; no p-value, outside every Holm family",
        "selection_use": "forbidden",
        "condition": "raw scores; no calibrator was fitted, so sigmoid and isotonic are not executed",
        "strategy": "A",
        "bins": f"{BINS} equal-frequency bins per seed (numpy.array_split over the sorted scores, as the ECE)",
        "log_loss_note": "sklearn.metrics.log_loss clips a score of exactly 0 or 1 to the float64 epsilon",
        "aggregation": "median over seeds per dataset, then median over datasets; primary and sensitivity apart",
        "models": {},
    }
    worst, differing = 0.0, []
    for name, (folder, pattern) in MODELS.items():
        datasets = {}
        for directory in sorted(p for p in (predictions / folder).iterdir() if p.is_dir()):
            seeds = {}
            for path in sorted(directory.iterdir()):
                match = re.fullmatch(pattern, path.name)
                if match:
                    seeds[int(match.group(1))] = score_file(path)
            if not seeds:
                raise ValueError(f"{name}: no strategy A file in {directory}")
            medians = {m: statistics.median(s[m] for s in seeds.values()) for m in (*METRICS, "mcc")}
            known = reference[name].get(directory.name)  # the reference holds the primary datasets only
            if known is not None:
                worst = max(worst, abs(medians["mcc"] - known["MCC"]))
                if abs(medians["mcc"] - known["MCC"]) > 1e-9:
                    differing.append((name, directory.name, round(medians["mcc"] - known["MCC"], 6)))
                if len(seeds) != known["n_seeds"]:
                    raise ValueError(f"{name} {directory.name}: seed count differs from the reference")
            datasets[directory.name] = {"scope": "primary" if directory.name in primary else "sensitivity",
                                        "seed_median": medians, "seeds": seeds}
        if sorted(reference[name]) != sorted(primary) or not set(primary) <= set(datasets):
            raise ValueError(f"{name}: the primary datasets differ from the reference or lack predictions")
        summary = {}
        for scope in ("primary", "sensitivity"):
            chosen = [d["seed_median"] for d in datasets.values() if d["scope"] == scope]
            summary[scope] = {"datasets": len(chosen)} | {
                m: {"median": statistics.median(c[m] for c in chosen), "min": min(c[m] for c in chosen),
                    "max": max(c[m] for c in chosen)} for m in METRICS}
        result["models"][name] = {"summary": summary, "datasets": datasets}
    # the reading must sit on the predictions and aggregation of the earlier descriptive table
    if differing:
        raise ValueError(f"seed-median MCC differs from the reference in {len(differing)} cases: {differing}")
    result["largest_mcc_difference_from_reference"] = worst
    output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    for name, model in result["models"].items():
        print(name, {m: round(model["summary"]["primary"][m]["median"], 4) for m in METRICS})


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:4]))
