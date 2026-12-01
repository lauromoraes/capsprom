"""Rule A of M-17 on the G3 screening (specs/modeling_methodology.md, Part 3).

Reads the plans of screening v1 (13 datasets) and v2 (23 datasets), which ran the same 64
configurations, and proposes the frozen G3 space for owner approval. The score of a
configuration is the median over all datasets of its fold-0 best inner MCC; a configuration
that failed on any dataset has no score. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from capsprom.g3_screening import resolved_config
from capsprom.search_spaces import CapsPromSearchSpace

ROOT = Path(__file__).resolve().parents[1]
DELTA = 0.01
LEAN_MINIMUM = 8
SIZE_AXES = ("convolution_filters", "primary_channels", "primary_dim", "primary_kernel", "primary_stride")
OTHER_AXES = ("convolution_kernel", "routing_iterations", "routing_gradient_mode", "learning_rate", "batch_size")


def scores(plans: list[dict]) -> dict[str, float]:
    """Median over datasets of the fold-0 best MCC; configurations with any failure are left out."""
    by_point: dict[str, list[float]] = {}
    failed: set[str] = set()
    for plan in plans:
        for job in plan["jobs"]:
            if job["status"] != "completed":
                failed.add(job["point_id"])
            else:
                by_point.setdefault(job["point_id"], []).append(job["best_validation_mcc"])
    counts = {len(values) for point, values in by_point.items() if point not in failed}
    if len(counts) > 1:
        raise ValueError("configurations have different numbers of completed datasets")
    return {point: statistics.median(values) for point, values in by_point.items() if point not in failed}


def axis_range(points: list[dict], axis: str) -> list:
    values = sorted({point[axis] for point in points})
    if isinstance(values[0], str) or axis in {"primary_stride", "routing_iterations", "batch_size"}:
        return values
    return [values[0], values[-1]]


def lean_sets(score: dict[str, float], parameters: dict[str, int]) -> tuple[float, list[str], float, list[str]]:
    """Steps 2 and 3 of rule A: the best score, E (smallest first), E's median size, and E_lean."""
    best = max(score.values())
    equivalent = sorted((p for p in score if best - score[p] <= DELTA), key=lambda p: (parameters[p], p))
    median_size = statistics.median(parameters[p] for p in equivalent)
    lean = [p for p in equivalent if parameters[p] <= median_size]
    if len(lean) < LEAN_MINIMUM:
        lean = equivalent[:LEAN_MINIMUM]
    return best, equivalent, median_size, lean


def rule_a(points: dict[str, dict], score: dict[str, float], parameters: dict[str, int]) -> dict:
    best, equivalent, median_size, lean = lean_sets(score, parameters)
    space = {axis: axis_range([points[p] for p in lean], axis) for axis in SIZE_AXES}
    space |= {axis: axis_range([points[p] for p in equivalent], axis) for axis in OTHER_AXES}
    return {
        "best": [max(score, key=score.get), round(best, 4)],
        "equivalent_set": equivalent,
        "equivalent_median_parameters": median_size,
        "lean_set": lean,
        "frozen_space": space,
        "fixed_axes": sorted(axis for axis, values in space.items() if len(set(values)) == 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-v1", type=Path, default=ROOT / "outputs/remote_snapshots/capsprom_g3_screening_v1/plan_state.json")
    parser.add_argument("--plan-v2", type=Path, default=ROOT / "outputs/remote_snapshots/capsprom_g3_screening_v2/plan_state.json")
    args = parser.parse_args()
    v1 = resolved_config(ROOT / "configs/capsprom_g3_screening_v1.yaml", ROOT)
    v2 = resolved_config(ROOT / "configs/capsprom_g3_screening_v2.yaml", ROOT)
    if v1["configurations"] != v2["configurations"]:
        raise ValueError("screenings v1 and v2 do not share their configurations")
    plans = [json.loads(path.read_text(encoding="utf-8")) for path in (args.plan_v1, args.plan_v2)]
    points = {point["id"]: point for point in v1["configurations"]}
    space = CapsPromSearchSpace()
    parameters = {p: space.parameter_count(point) for p, point in points.items()}
    score = scores(plans)
    result = rule_a(points, score, parameters)
    result["datasets"] = sum(len(plan["datasets"]) for plan in plans)
    result["table"] = [
        {"id": p, "score": round(score[p], 4), "parameters": parameters[p],
         **{axis: points[p][axis] for axis in (*SIZE_AXES, *OTHER_AXES)}}
        for p in sorted(score, key=score.get, reverse=True)
    ]
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
