"""Readout of the residual stem feasibility pilot (configs/capsprom_global_recon_residual_pilot_v1.yaml).

Descriptive only (R-449): it selects nothing and does not change the readout rule of the E15
residual screening. It reports, per configuration and dataset, the fold-0 MCC, and with
`--mlflow` the best epoch and wall time; the B = 0 scores against E15 stage 1 (cross-host,
so a difference is reported, not an error); the differences against B = 0 and of the
learning-rate arms against B = 2; and the flags the contract names for the owner.
Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Mapping

from capsprom.recon_global import config_key, load_study

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_global_recon_residual_pilot_v1.yaml")
DELTA = 0.01


def fit_epochs(mlflow_db: Path, ids_by_config: Mapping[str, str]) -> dict[tuple[str, str], dict[str, float]]:
    """(configuration, dataset) -> best epoch and wall seconds, from finished MLflow runs."""

    with sqlite3.connect(f"file:{mlflow_db}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "SELECT c.value, i.value, r.end_time - r.start_time, m.value FROM runs r "
            "JOIN params c ON c.run_uuid = r.run_uuid AND c.key = 'config' "
            "JOIN params i ON i.run_uuid = r.run_uuid AND i.key = 'identity' "
            "JOIN metrics m ON m.run_uuid = r.run_uuid AND m.key = 'best_epoch' "
            "WHERE r.status = 'FINISHED'"
        ).fetchall()
    return {
        (ids_by_config[json.dumps(json.loads(config), sort_keys=True)], identity): {"best_epoch": epoch, "wall_seconds": ms / 1000}
        for config, identity, ms, epoch in rows
    }  # fmt: skip


def analyze(
    plan: Mapping[str, Any],
    stage_1_plan: Mapping[str, Any],
    stage_1_bytes: bytes,
    root: Path,
    mlflow_db: Path | None = None,
) -> dict[str, Any]:
    study = load_study(root / CONTRACT, root)
    if hashlib.sha256(stage_1_bytes).hexdigest() != study.contract["inherits"]["stage_1_plan_sha256"]:
        raise ValueError("the stage-1 plan is not the one the contract pins")
    configurations = study.screening_configurations(root)
    identity = config_key({"configurations": configurations, "identities": list(study.identities), "fold": 0})
    if plan["identity"] != identity:
        raise ValueError("the plan does not belong to this pilot")
    mcc = {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in plan["jobs"] if j["status"] == "completed"}
    failed = sorted((j["point_id"], j["dataset_id"]) for j in plan["jobs"] if j["status"] != "completed")
    stage_1 = {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in stage_1_plan["jobs"]}
    datasets, bases = list(study.identities), study.contract["stage_1_screening"]["base_configurations"]

    def diff(a: str, b: str, d: str) -> float | None:
        return mcc[(a, d)] - mcc[(b, d)] if (a, d) in mcc and (b, d) in mcc else None

    epochs: dict[tuple[str, str], dict[str, float]] = {}
    if mlflow_db is not None:
        ids = {json.dumps({k: v for k, v in c.items() if k != "id"}, sort_keys=True): c["id"] for c in configurations}
        epochs = fit_epochs(mlflow_db, ids)
    flags = [f"failed: {p} on {d}" for p, d in failed]
    for b in bases:
        for arm in (f"{b}-res2", f"{b}-res2-lr0.5", f"{b}-res2-lr2"):
            for d in datasets:
                if mcc.get((arm, d)) == 0 or epochs.get((arm, d), {}).get("best_epoch") == 1:
                    flags.append(f"no learning: {arm} on {d}")
        for rate in ("lr0.5", "lr2"):
            gains = [diff(f"{b}-res2-{rate}", f"{b}-res2", d) for d in datasets]
            if all(g is not None and g > DELTA for g in gains):
                flags.append(f"learning-rate hint: {b}-res2-{rate} above {b}-res2 by more than {DELTA} on every dataset")
    return {
        "contract_sha256": study.sha256,
        "plan_identity": identity,
        "datasets": datasets,
        "table": [
            {"configuration": c["id"], "dataset": d, "mcc": mcc.get((c["id"], d)), **epochs.get((c["id"], d), {})}
            for c in configurations
            for d in datasets
        ],
        "b0_against_stage_1": {f"{b} {d}": diff_value for b in bases for d in datasets
                               if (diff_value := (mcc[(b, d)] - stage_1[(b, d)]) if (b, d) in mcc else None) is not None},
        "against_b0": {f"{b}-res{n} {d}": diff(f"{b}-res{n}", b, d) for b in bases for n in (1, 2) for d in datasets},
        "learning_rate_arms_against_res2": {
            f"{b}-res2-{r} {d}": diff(f"{b}-res2-{r}", f"{b}-res2", d) for b in bases for r in ("lr0.5", "lr2") for d in datasets
        },
        "flags_for_the_owner": flags,
    }  # fmt: skip


def main(argv: list[str] | None = None) -> dict[str, Any]:
    snapshot = ROOT / "outputs/remote_snapshots/capsprom_global_recon_residual_pilot_v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=snapshot / "screening/plan.json")
    parser.add_argument(
        "--stage-1-plan", type=Path, default=ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json"
    )
    parser.add_argument("--mlflow", type=Path, default=None, help="returned mlflow.db, for epochs and wall time")
    args = parser.parse_args(argv)
    stage_1_bytes = args.stage_1_plan.read_bytes()
    report = analyze(json.loads(args.plan.read_text(encoding="utf-8")), json.loads(stage_1_bytes), stage_1_bytes, ROOT, args.mlflow)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
