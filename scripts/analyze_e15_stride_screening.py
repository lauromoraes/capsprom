"""Readout of the E15 targeted stride screening (configs/capsprom_global_recon_stride_screening_v1.yaml).

Applies the readout fixed in that contract before any of its scores existed (R-386, R-387):

1. The 60 stride-1 controls are compared with their E15 stage-1 scores (the pinned plan).
2. For stride s in {2, 3}, the 60 paired differences d = MCC(base, s) - MCC(base, 1) on
   fold 0 are weighted by the dataset's E15 cluster weight divided by the number of bases.
   The weighted median is the smallest d at which the cumulative weight of the sorted
   differences reaches 0.5. Stride s joins the frozen E15 space if it is at least -0.01.

The proposed frozen E15 space is the rule A space of R-383 (`analyze_e15_screening_rule_a`
on the stage-1 plan) with `primary_strides` set by this readout. The other numbers are
reported only. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path
from typing import Any, Mapping

import yaml

from capsprom.recon_global import config_key, load_study
from capsprom.g3_local import AXIS_FIELD
from scripts.analyze_e15_screening_rule_a import REFERENCE, inside
from scripts.analyze_e15_screening_rule_a import analyze as rule_a_readout
from scripts.analyze_g3_screening_v3_stride import mcc_table, sign_test

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_global_recon_stride_screening_v1.yaml")
DELTA = 0.01


def reference_point(root: Path) -> dict[str, Any]:
    reference = yaml.safe_load((root / REFERENCE).read_text(encoding="utf-8"))
    flat = {**reference["model"]["architecture"], **reference["training"]}
    return {axis: flat[axis] for axis in AXIS_FIELD}


def weighted_median(values: list[tuple[float, float]]) -> float:
    """The smallest value at which the cumulative weight of the sorted (value, weight) pairs reaches half."""

    total = sum(weight for _, weight in values)
    cumulative = 0.0
    for value, weight in sorted(values):
        cumulative += weight
        if cumulative >= total / 2 - 1e-12:
            return value
    raise ValueError("no values")


def readout(
    screen: Mapping[tuple[str, str], float],
    stage_1: Mapping[tuple[str, str], float],
    bases: list[str],
    strides: list[int],
    weights: Mapping[str, float],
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
        "strides": {},
    }
    for s in strides:
        if s == 1:
            continue
        pairs = {(b, d): screen[(f"{b}-stride{s}", d)] - screen[(b, d)] for b in bases for d in datasets}
        median = weighted_median([(v, weights[d] / len(bases)) for (_, d), v in pairs.items()])
        values = list(pairs.values())
        result["strides"][s] = {
            "pairs": len(values),
            "weighted_median_difference": median,
            "joins": median >= -DELTA,
            "reported_not_used_to_choose": {
                "unweighted_median": statistics.median(values),
                "trial_score_change_per_base": {
                    b: sum(weights[d] * pairs[(b, d)] for d in datasets) for b in bases
                },
                "positive": sum(v > 0 for v in values),
                "zero": sum(v == 0 for v in values),
                "sign_test_p": sign_test(values),
            },
        }
    result["frozen_stride_values"] = [1] + [s for s, r in result["strides"].items() if r["joins"]]
    return result


def analyze(plan: Mapping[str, Any], stage_1_plan: Mapping[str, Any], stage_1_bytes: bytes, root: Path) -> dict[str, Any]:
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
                     study.weights)  # fmt: skip
    rule_a = rule_a_readout(stage_1_plan, root)
    space = dict(rule_a["proposed_frozen_space"]) | {"primary_strides": result["frozen_stride_values"]}
    return {
        "contract_sha256": study.sha256,
        "plan_identity": identity,
        "rule_a_lean_set": rule_a["rule_a"]["lean_set"],
        **result,
        "proposed_frozen_space": space,
        "reference_outside_on": inside(reference_point(root), space),
    }


def main(argv: list[str] | None = None) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plan",
        type=Path,
        default=ROOT / "outputs/remote_snapshots/capsprom_global_recon_stride_screening_v1/screening/plan.json",
    )
    parser.add_argument(
        "--stage-1-plan",
        type=Path,
        default=ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json",
    )
    args = parser.parse_args(argv)
    stage_1_bytes = args.stage_1_plan.read_bytes()
    report = analyze(json.loads(args.plan.read_text(encoding="utf-8")), json.loads(stage_1_bytes), stage_1_bytes, ROOT)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
