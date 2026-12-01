"""Readout of the E16 targeted residual stem screening (configs/cnn_global_recon_residual_screening_v1.yaml).

The E16 twin of `scripts/analyze_e15_residual_screening.py`, with the readout fixed in the
contract before any E16 score existed (R-423):

1. The members are the rule A lean set of the E16 stage-1 screening
   (`scripts/analyze_e16_screening_rule_a.py`); the contract's configurations block must list
   exactly those members, each with B = 0, 1, 2 (`configurations` below writes that block).
2. The B = 0 controls are compared with their E16 stage-1 scores (the pinned plan).
3. For B in {1, 2}, the paired differences against B = 0 on fold 0 are weighted by the
   dataset's cluster weight divided by the number of members. B joins the frozen E16 space
   if the weighted median is at least -0.01. Each value is judged on its own.

The proposed frozen space is the rule A space with the starting-trial extension, with
`stem_residual_blocks` added only if a value joins. With `--mlflow`, the best epoch and the
wall time per fit come from the returned MLflow store. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from capsprom.recon_global import config_key, load_study
from capsprom.search_spaces import CnnSearchSpace
from scripts.analyze_e15_residual_screening import fit_costs, readout, variant
from scripts.analyze_e16_screening_rule_a import analyze as rule_a_readout
from scripts.analyze_g3_screening_v3_stride import mcc_table

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/cnn_global_recon_residual_screening_v1.yaml")
VALUES = (0, 1, 2)


def configurations(lean: list[str], stage_1: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The configurations block of the contract: each lean member with B = 0, 1, 2."""

    points = {c["id"]: c for c in stage_1}
    return [
        {**points[member], "id": variant(member, blocks), "stem_residual_blocks": blocks}
        for member in lean
        for blocks in VALUES
    ]


def analyze(
    plan: Mapping[str, Any],
    stage_1_plan: Mapping[str, Any],
    stage_1_bytes: bytes,
    root: Path,
    contract_path: Path = CONTRACT,
    mlflow_db: Path | None = None,
) -> dict[str, Any]:
    study = load_study(root / contract_path, root)
    inherits = study.contract["inherits"]
    if "configurations" not in study.contract or "e16_stage_1_plan_sha256" not in inherits:
        raise ValueError("the contract is not completed from the E16 rule A readout yet")
    if hashlib.sha256(stage_1_bytes).hexdigest() != inherits["e16_stage_1_plan_sha256"]:
        raise ValueError("the stage-1 plan is not the one the contract pins")
    rule_a = rule_a_readout(stage_1_plan, root)
    lean = rule_a["rule_a"]["lean_set"]
    stage_1_configs = load_study(root / inherits["e16_study"], root).screening_configurations(root)
    listed = study.screening_configurations(root)
    if listed != configurations(lean, stage_1_configs):
        raise ValueError("the contract's configurations are not the rule A lean set with B = 0, 1, 2")
    identity = config_key({"configurations": listed, "identities": list(study.identities), "fold": 0})
    if plan["identity"] != identity:
        raise ValueError("the plan does not belong to this screening")
    space = CnnSearchSpace(stem_residual_blocks=VALUES)
    parameters = {
        member: {c["stem_residual_blocks"]: space.parameter_count(c) for c in listed if c["id"].partition("-res")[0] == member}
        for member in lean
    }  # fmt: skip
    result = readout(mcc_table(plan), mcc_table(stage_1_plan), lean, list(VALUES), study.weights, parameters)
    fields = dict(rule_a["proposed_frozen_space"])
    if result["frozen_residual_values"] != [0]:
        fields["stem_residual_blocks"] = result["frozen_residual_values"]
    report = {
        "contract_sha256": study.sha256,
        "plan_identity": identity,
        "rule_a_lean_set": lean,
        "parameters": parameters,
        **result,
        "proposed_frozen_space": fields,
    }
    if mlflow_db is not None:
        ids = {json.dumps({k: v for k, v in c.items() if k != "id"}, sort_keys=True): c["id"] for c in listed}
        report["fit_costs"] = fit_costs(mlflow_db, ids)
    return report


def main(argv: list[str] | None = None) -> dict[str, Any]:
    snapshot = ROOT / "outputs/remote_snapshots/cnn_global_recon_residual_screening_v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=snapshot / "screening/plan.json")
    parser.add_argument(
        "--stage-1-plan",
        type=Path,
        default=ROOT / "outputs/remote_snapshots/cnn_global_recon_study_v2/screening/plan.json",
    )
    parser.add_argument("--mlflow", type=Path, default=None, help="returned mlflow.db, for epochs and wall time")
    args = parser.parse_args(argv)
    stage_1_bytes = args.stage_1_plan.read_bytes()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = analyze(plan, json.loads(stage_1_bytes), stage_1_bytes, ROOT, mlflow_db=args.mlflow)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
