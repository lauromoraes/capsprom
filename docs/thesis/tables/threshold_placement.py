"""Threshold placement of the three neural models (chapter 9): descriptive, after the confirmatory contrasts.

For each primary dataset and run seed (strategy A), the test MCC at the protocol threshold
(score > 0.5) and the largest MCC over thresholds 0.01..0.99 chosen on the same test set, an
oracle ceiling that selects nothing. Every prediction file is checked against its returned test
report: its y_pred must reproduce the reported seed MCC. Run from the repository root; writes
outputs/threshold_placement_v1.json (not committed) and prints the summary.
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from sklearn.metrics import matthews_corrcoef

ROOT = Path(".")
sys.path.insert(0, str(ROOT / "src"))
from capsprom.confirmatory_contrasts import dataset_clusters  # noqa: E402

contract = yaml.safe_load((ROOT / "configs/confirmatory_contrasts_v2.yaml").read_text())
clusters, primary = dataset_clusters(contract, ROOT)
SNAP = ROOT / "outputs/remote_snapshots"
MODELS = {  # model: [(report input, predictions folder)], later entries override earlier ones per dataset
    "tuned CapsProm": [("g3_v3", "capsprom_g3_local_final_v3/test_return/outputs/capsprom_g3_local_final_v3/test")],
    "matched CNN": [("g2a", "capsprom_g2a_local_final_v1/test_predictions_return")],
    "CNNProm": [(f"g1_{k}", f"g1_local_v1/test_return/outputs/g1_local_v1/{k}/test")
                for k in ("usual", "table2_ecoli", "table2_bacillus")],
}
GRID = np.round(np.arange(0.01, 1.0, 0.01), 2)


def run_stats(path, reported):
    rows = np.genfromtxt(path, delimiter=",", names=True, dtype=None, encoding="utf-8", usecols=(3, 4, 5))
    y, s, pred = rows["label"].astype(int), rows["y_score"].astype(float), rows["y_pred"].astype(int)
    assert np.array_equal(pred, (s > 0.5).astype(int)), path  # the protocol rule
    m05 = matthews_corrcoef(y, pred)
    assert abs(m05 - reported) < 1e-9, (path, m05, reported)
    sweep = [matthews_corrcoef(y, (s > t).astype(int)) for t in GRID]
    i = int(np.argmax(sweep))
    return {"mcc_05": m05, "mcc_best": sweep[i], "t_best": float(GRID[i]), "collapsed": m05 == 0.0,
            "pos_score": float(np.median(s[y == 1])), "neg_score": float(np.median(s[y == 0]))}


per = {}
for model, sources in MODELS.items():
    per[model] = {}
    for key, folder in sources:
        report = json.loads((ROOT / contract["inputs"][key.replace("g1_", "g1_")]["path"]).read_text())
        for d in primary:
            if d not in report["datasets"]:
                continue
            seeds = report["datasets"][d]["strategies"]["A"]["seeds"]
            per[model][d] = {s: run_stats(SNAP / folder / "predictions" / d / f"seed-{s}-A.csv", v["mcc"])
                             for s, v in seeds.items()}
    assert sorted(per[model]) == sorted(primary), model


def dataset_median(model, field):
    return {d: float(np.median([r[field] for r in runs.values()])) for d, runs in per[model].items()}


summary = {}
for model in MODELS:
    m05, best, t = (dataset_median(model, f) for f in ("mcc_05", "mcc_best", "t_best"))
    summary[model] = {
        "median_mcc_05": float(np.median(list(m05.values()))),
        "median_mcc_best": float(np.median(list(best.values()))),
        "median_loss_at_05": float(np.median([best[d] - m05[d] for d in primary])),
        "median_distance_t_best": float(np.median([abs(t[d] - 0.5) for d in primary])),
        "median_pos_score": float(np.median(list(dataset_median(model, "pos_score").values()))),
        "median_neg_score": float(np.median(list(dataset_median(model, "neg_score").values()))),
        "collapsed_runs": sum(r["collapsed"] for runs in per[model].values() for r in runs.values()),
    }


def paired(field, other):
    a, b = per["tuned CapsProm"], per[other]
    de = {d: float(np.median([a[d][s][field] - b[d][s][field] for s in a[d]])) for d in primary}
    by = {}
    for d, v in de.items():
        by.setdefault(clusters[d], []).append(v)
    return float(np.median([np.median(v) for v in by.values()])), float(np.median(list(de.values())))


comparison = {}
for other in ("matched CNN", "CNNProm"):
    c05, d05 = paired("mcc_05", other)
    cb, db = paired("mcc_best", other)
    loss_a = {d: np.median([r["mcc_best"] - r["mcc_05"] for r in per["tuned CapsProm"][d].values()]) for d in primary}
    loss_b = {d: np.median([r["mcc_best"] - r["mcc_05"] for r in per[other][d].values()]) for d in primary}
    comparison[other] = {"cluster_effect_05": c05, "cluster_effect_best": cb, "dataset_effect_05": d05,
                         "dataset_effect_best": db,
                         "datasets_smaller_loss": int(sum(loss_a[d] < loss_b[d] for d in primary))}
# The protocol-threshold effects must equal the confirmatory contrasts.
assert round(comparison["CNNProm"]["cluster_effect_05"], 3) == 0.033
assert round(comparison["matched CNN"]["cluster_effect_05"], 3) == 0.017

out = {"selection_use": "forbidden; descriptive, the oracle threshold is chosen on the test set",
       "datasets": len(primary), "summary": summary, "comparison": comparison}
(ROOT / "outputs/threshold_placement_v1.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
