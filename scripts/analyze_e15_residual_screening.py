"""Readout of the E15 targeted residual stem screening (configs/capsprom_global_recon_residual_screening_v1.yaml).

Applies the readout fixed in that contract before any of its scores existed (R-419, R-420):

1. The 60 B = 0 controls are compared with their E15 stage-1 scores (the pinned plan).
2. For B in {1, 2}, the 60 paired differences d = MCC(base, B) - MCC(base, B = 0) on fold 0
   are weighted by the dataset's E15 cluster weight divided by the number of bases. B joins
   the frozen E15 space if the weighted median is at least -0.01. Each value is judged on
   its own.

The proposed frozen space is the approved v2 space (configs/capsprom_global_recon_study_v2.yaml)
with `stem_residual_blocks` set by this readout; if no value joins, the space is v2's
unchanged. The other numbers are reported only. With `--mlflow`, the best epoch and the
wall time per fit come from the returned MLflow store. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import statistics
from pathlib import Path
from typing import Any, Mapping

from capsprom.recon_global import config_key, load_study
from scripts.analyze_e15_stride_screening import DELTA, weighted_median
from scripts.analyze_g3_screening_v3_stride import mcc_table, sign_test

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_global_recon_residual_screening_v1.yaml")


def variant(base: str, blocks: int) -> str:
    return base if blocks == 0 else f"{base}-res{blocks}"


def readout(
    screen: Mapping[tuple[str, str], float],
    stage_1: Mapping[tuple[str, str], float],
    bases: list[str],
    values: list[int],
    weights: Mapping[str, float],
    parameters: Mapping[str, Mapping[int, int]],
) -> dict[str, Any]:
    datasets = list(weights)
    controls = {(b, d): screen[(b, d)] - stage_1[(b, d)] for b in bases for d in datasets}
    result: dict[str, Any] = {
        "controls": {
            "pairs": len(controls),
            "identical": sum(x == 0 for x in controls.values()),
            "max_abs_difference": max(abs(x) for x in controls.values()),
            "contrasts_use": "the control scores of this screening (within one run)",
        },
        "blocks": {},
    }
    for blocks in values:
        if blocks == 0:
            continue
        pairs = {(b, d): screen[(variant(b, blocks), d)] - screen[(b, d)] for b in bases for d in datasets}
        median = weighted_median([(v, weights[d] / len(bases)) for (_, d), v in pairs.items()])
        differences = list(pairs.values())
        result["blocks"][blocks] = {
            "pairs": len(differences),
            "weighted_median_difference": median,
            "joins": median >= -DELTA,
            "reported_not_used_to_choose": {
                "unweighted_median": statistics.median(differences),
                "trial_score_change_per_base": {
                    b: sum(weights[d] * pairs[(b, d)] for d in datasets) for b in bases
                },
                "positive": sum(v > 0 for v in differences),
                "zero": sum(v == 0 for v in differences),
                "sign_test_p": sign_test(differences),
                "parameter_ratio_per_base": {b: parameters[b][blocks] / parameters[b][0] for b in bases},
            },
        }
    result["frozen_residual_values"] = [0] + [b for b, r in result["blocks"].items() if r["joins"]]
    return result


def fit_costs(mlflow_db: Path, ids_by_config: Mapping[str, str]) -> dict[str, dict[str, float]]:
    """Median best epoch and median wall seconds per configuration, from finished MLflow runs."""

    with sqlite3.connect(f"file:{mlflow_db}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "SELECT p.value, r.end_time - r.start_time, m.value FROM runs r "
            "JOIN params p ON p.run_uuid = r.run_uuid AND p.key = 'config' "
            "JOIN metrics m ON m.run_uuid = r.run_uuid AND m.key = 'best_epoch' "
            "WHERE r.status = 'FINISHED'"
        ).fetchall()
    epochs: dict[str, list[float]] = {}
    seconds: dict[str, list[float]] = {}
    for config, milliseconds, epoch in rows:
        point = ids_by_config[json.dumps(json.loads(config), sort_keys=True)]
        epochs.setdefault(point, []).append(epoch)
        seconds.setdefault(point, []).append(milliseconds / 1000)
    return {
        point: {"median_best_epoch": statistics.median(epochs[point]), "median_wall_seconds": statistics.median(seconds[point]), "fits": len(epochs[point])}
        for point in epochs
    }  # fmt: skip


def analyze(
    plan: Mapping[str, Any],
    stage_1_plan: Mapping[str, Any],
    stage_1_bytes: bytes,
    root: Path,
    mlflow_db: Path | None = None,
) -> dict[str, Any]:
    study = load_study(root / CONTRACT, root)
    contract = study.contract
    inherits = contract["inherits"]
    if hashlib.sha256(stage_1_bytes).hexdigest() != inherits["stage_1_plan_sha256"]:
        raise ValueError("the stage-1 plan is not the one the contract pins")
    configurations = study.screening_configurations(root)
    identity = config_key({"configurations": configurations, "identities": list(study.identities), "fold": 0})
    if plan["identity"] != identity:
        raise ValueError("the plan does not belong to this screening")
    stage = contract["stage_1_screening"]
    result = readout(mcc_table(plan), mcc_table(stage_1_plan), stage["base_configurations"], stage["values"],
                     study.weights, stage["trainable_parameters"])  # fmt: skip
    e15 = load_study(root / inherits["e15_study"], root)
    if e15.sha256 != inherits["e15_study_sha256"]:
        raise ValueError("the E15 study contract is not the one the contract pins")
    space = dict(e15.contract["stage_2_search"]["frozen_space"])
    if result["frozen_residual_values"] != [0]:
        space["stem_residual_blocks"] = result["frozen_residual_values"]
    report = {
        "contract_sha256": study.sha256,
        "plan_identity": identity,
        **result,
        "proposed_frozen_space": space,
        "e15_v3_needed": result["frozen_residual_values"] != [0],
    }
    if mlflow_db is not None:
        ids = {json.dumps({k: v for k, v in c.items() if k != "id"}, sort_keys=True): c["id"] for c in configurations}
        report["fit_costs"] = fit_costs(mlflow_db, ids)
    return report


def main(argv: list[str] | None = None) -> dict[str, Any]:
    snapshot = ROOT / "outputs/remote_snapshots/capsprom_global_recon_residual_screening_v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=snapshot / "screening/plan.json")
    parser.add_argument(
        "--stage-1-plan",
        type=Path,
        default=ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json",
    )
    parser.add_argument("--mlflow", type=Path, default=None, help="returned mlflow.db, for epochs and wall time")
    args = parser.parse_args(argv)
    stage_1_bytes = args.stage_1_plan.read_bytes()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = analyze(plan, json.loads(stage_1_bytes), stage_1_bytes, ROOT, args.mlflow)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
