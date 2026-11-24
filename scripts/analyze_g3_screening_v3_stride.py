"""Readout of the G3 stride screening v3 (configs/capsprom_g3_screening_v3.yaml, R-275).

Applies the readout fixed in that config before any v3 score existed: the stride-1 controls
are compared with their screening v1 or v2 scores, then for stride s in {2, 3} the median of
the 108 paired differences MCC(base, s) - MCC(base, 1) decides whether s joins the frozen G3
space (median >= -0.01). The other reported numbers are descriptive only. Nothing here reads
a test partition.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "outputs/remote_snapshots"
DELTA = 0.01


def mcc_table(plan: dict) -> dict[tuple[str, str], float]:
    """(point, dataset) -> fold-0 best MCC; any job that did not complete is an error here."""
    failed = [(j["point_id"], j["dataset_id"]) for j in plan["jobs"] if j["status"] != "completed"]
    if failed:
        raise ValueError(f"jobs without a score: {failed}")
    return {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in plan["jobs"]}


def source(dataset_id: str) -> str:
    return "ipro_mp" if dataset_id.startswith("ipro") else "cdbprom_cnnprom"


def sign_test(differences: list[float]) -> float:
    """Two-sided exact sign test p-value; zero differences are dropped."""
    positive = sum(d > 0 for d in differences)
    n = sum(d != 0 for d in differences)
    tail = sum(math.comb(n, k) for k in range(min(positive, n - positive) + 1)) / 2**n
    return min(1.0, 2 * tail)


def readout(v3: dict, earlier: dict, bases: list[str], strides: list[int]) -> dict:
    datasets = sorted({d for _, d in v3})
    control_diffs = {(b, d): v3[(b, d)] - earlier[(b, d)] for b in bases for d in datasets}
    result = {
        "controls": {
            "pairs": len(control_diffs),
            "identical": sum(x == 0 for x in control_diffs.values()),
            "max_abs_difference": max(abs(x) for x in control_diffs.values()),
        },
        "strides": {},
    }
    for s in strides:
        if s == 1:
            continue
        pairs = {(b, d): v3[(f"{b}-stride{s}", d)] - v3[(b, d)] for b in bases for d in datasets}
        values = list(pairs.values())
        median = statistics.median(values)
        result["strides"][s] = {
            "pairs": len(values),
            "median_difference": median,
            "joins": median >= -DELTA,
            "reported_not_used_to_choose": {
                "per_base_median": {b: statistics.median(v for (pb, _), v in pairs.items() if pb == b) for b in bases},
                "per_source_median": {
                    src: statistics.median(v for (_, d), v in pairs.items() if source(d) == src)
                    for src in ("cdbprom_cnnprom", "ipro_mp")
                },
                "positive": sum(v > 0 for v in values),
                "zero": sum(v == 0 for v in values),
                "sign_test_p": sign_test(values),
            },
        }
    result["frozen_stride_values"] = [1] + [s for s, r in result["strides"].items() if r["joins"]]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, default=SNAPSHOTS)
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "configs/capsprom_g3_screening_v3.yaml").read_text(encoding="utf-8"))
    plans = {v: json.loads((args.snapshots / f"capsprom_g3_screening_v{v}/plan_state.json").read_text(encoding="utf-8"))
             for v in (1, 2, 3)}  # fmt: skip
    earlier = mcc_table(plans[1]) | mcc_table(plans[2])
    v3 = mcc_table(plans[3])
    sample = config["sample"]
    result = readout(v3, earlier, sample["base_configurations"], sample["values"])
    result["plan_config_sha256"] = plans[3]["config_sha256"]
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
