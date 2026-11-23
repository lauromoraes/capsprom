"""Descriptive summary of a G3 screening plan (range finding only; R-250, F-216).

Per configuration: the median over datasets of the fold-0 best validation MCC. Quartiles of
those medians use `statistics.quantiles` (exclusive method). Numeric axes are compared with
the per-configuration median by Spearman rank correlation; the routing gradient mode by its
group medians. Nothing here selects a configuration or is reported as performance.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from scipy.stats import spearmanr

from capsprom.g3_screening import ARCHITECTURE_AXES, resolved_config

ROOT = Path(__file__).resolve().parents[1]


def summarize(plan: dict, config: dict) -> dict:
    points = {point["id"]: point for point in config["configurations"]}
    done = [job for job in plan["jobs"] if job["status"] == "completed"]
    by_point, by_dataset = defaultdict(list), defaultdict(list)
    for job in done:
        by_point[job["point_id"]].append(job["best_validation_mcc"])
        by_dataset[job["dataset_id"]].append(job["best_validation_mcc"])
    point_median = {point: statistics.median(values) for point, values in by_point.items()}
    dataset_median = {dataset: statistics.median(values) for dataset, values in by_dataset.items()}
    top = max(point_median.values())
    ids = sorted(point_median)
    axes = {}
    for axis in (*ARCHITECTURE_AXES, "learning_rate", "batch_size"):
        values = [points[point][axis] for point in ids]
        if isinstance(values[0], str):
            groups = defaultdict(list)
            for point, value in zip(ids, values):
                groups[value].append(point_median[point])
            axes[axis] = {value: round(statistics.median(group), 3) for value, group in sorted(groups.items())}
        else:
            axes[axis] = round(float(spearmanr(values, [point_median[p] for p in ids]).statistic), 2)
    return {
        "jobs": len(plan["jobs"]),
        "completed": len(done),
        "failed": sum(job["status"] == "failed" for job in plan["jobs"]),
        "best_mcc_zero": sum(job["best_validation_mcc"] == 0 for job in done),
        "best_at_maximum_epoch": sum(job["best_epoch"] == 50 for job in done),
        "fits_per_configuration": {p: len(v) for p, v in sorted(by_point.items()) if len(v) != len(by_dataset)},
        "configuration_median": {"min": [min(point_median, key=point_median.get), round(min(point_median.values()), 3)],
                                 "max": [max(point_median, key=point_median.get), round(top, 3)],
                                 "quartiles": [round(q, 3) for q in statistics.quantiles(point_median.values(), n=4)],
                                 "within_0.01_of_top": sorted(p for p, m in point_median.items() if top - m <= 0.01)},
        "dataset_median": {"min": [min(dataset_median, key=dataset_median.get), round(min(dataset_median.values()), 3)],
                           "max": [max(dataset_median, key=dataset_median.get), round(max(dataset_median.values()), 3)]},
        "lowest_single_fits": sorted([round(min(v), 3), d] for d, v in by_dataset.items())[:3],
        "axes": axes,
        "medians": {point: round(value, 4) for point, value in sorted(point_median.items())},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/capsprom_g3_screening_v2.yaml"))
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    print(json.dumps(summarize(plan, resolved_config(ROOT / args.config, ROOT)), indent=1))


if __name__ == "__main__":
    main()
