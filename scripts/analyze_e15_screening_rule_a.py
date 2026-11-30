"""Rule A of M-17 on the E15 stage-1 screening on recon (R-261, R-368).

Rule A as written in specs/modeling_methodology.md (Part 3), with the one change the E15
study contract makes in stage_1_screening.analysis: the score of a configuration is the
cluster-weighted fold-0 trial score of the 30 primary recon datasets
(`recon_global.screening_scores`), not the median across datasets. A configuration that
failed on any dataset has no score. Steps 2 to 4 are those of the G3 analysis
(`scripts/analyze_g3_screening_rule_a.py`), reused unchanged.

The report adds, descriptively: the proposed space in the field form of
`CapsPromSearchSpace` (the form a successor contract writes as stage_2_search.frozen_space),
whether the reference configuration lies inside it (trial 0 of E15 only if it does), the
median score by value of each discrete axis, and each dataset's best fold-0 configuration.
`--allow-incomplete` reads a plan that is still running; such a report is provisional and
never proposes a space. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Mapping

import yaml

from capsprom.g3_local import AXIS_FIELD, CONTINUOUS
from capsprom.recon_global import config_key, load_study, screening_scores
from capsprom.search_spaces import CapsPromSearchSpace
from scripts.analyze_g3_screening_rule_a import OTHER_AXES, SIZE_AXES, rule_a

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("configs/capsprom_global_recon_study_v1.yaml")
REFERENCE = Path("configs/capsprom_basic_canonical_gpu_execution_v4.yaml")
DISCRETE = ("convolution_kernel", "primary_dim", "primary_kernel", "primary_stride",
            "routing_iterations", "routing_gradient_mode", "batch_size")  # fmt: skip


def frozen_space_fields(ranges: Mapping[str, list], base: CapsPromSearchSpace) -> dict[str, list]:
    """Rule A ranges in the field form of CapsPromSearchSpace, on the screening grids."""

    fields: dict[str, list] = {}
    for axis, name in AXIS_FIELD.items():
        values = ranges[axis]
        if axis in CONTINUOUS:
            fields[name] = [min(values), max(values)]
        elif axis in {"convolution_kernel", "primary_dim", "primary_kernel"}:
            low, high = min(values), max(values)
            fields[name] = [value for value in getattr(base, name) if low <= value <= high]
        else:
            fields[name] = sorted(values)
    return fields


def inside(point: Mapping[str, Any], fields: Mapping[str, list]) -> list[str]:
    """Axes on which `point` lies outside the space (empty when inside)."""

    outside = []
    for axis, name in AXIS_FIELD.items():
        allowed = fields[name]
        if axis in CONTINUOUS:
            if not allowed[0] <= point[axis] <= allowed[1]:
                outside.append(axis)
        elif point[axis] not in allowed:
            outside.append(axis)
    return outside


def by_axis(points: Mapping[str, dict], score: Mapping[str, float]) -> dict[str, dict]:
    table: dict[str, dict] = {}
    for axis in DISCRETE:
        groups: dict[Any, list[float]] = {}
        for point_id, value in score.items():
            groups.setdefault(points[point_id][axis], []).append(value)
        table[axis] = {str(k): {"configurations": len(v), "median_score": round(statistics.median(v), 4)}
                       for k, v in sorted(groups.items(), key=lambda item: str(item[0]))}  # fmt: skip
    return table


def analyze(
    plan: Mapping[str, Any], root: Path, *, allow_incomplete: bool = False
) -> dict[str, Any]:
    study = load_study(root / STUDY, root)
    configurations = study.screening_configurations(root)
    identity = config_key(
        {"configurations": configurations, "identities": list(study.identities), "fold": 0}
    )
    if plan["identity"] != identity:
        raise ValueError("the plan does not belong to this study's screening")
    statuses = [job["status"] for job in plan["jobs"]]
    complete = all(status in {"completed", "failed"} for status in statuses)
    if not complete and not allow_incomplete:
        raise ValueError(
            "the screening has pending jobs; use --allow-incomplete for a provisional report"
        )
    points = {item["id"]: {k: v for k, v in item.items() if k != "id"} for item in configurations}
    space = CapsPromSearchSpace()
    parameters = {p: space.parameter_count(point) for p, point in points.items()}
    weighted = screening_scores(plan, study.weights)
    score = {p: value for p, value in weighted.items() if value is not None}
    failed = sorted({job["point_id"] for job in plan["jobs"] if job["status"] == "failed"})
    report: dict[str, Any] = {
        "study_contract_sha256": study.sha256,
        "plan_identity": identity,
        "provisional": not complete,
        "jobs": {status: statuses.count(status) for status in sorted(set(statuses))},
        "scored_configurations": len(score),
        "failed_configurations": failed,
    }
    if not score:
        return report
    result = rule_a(points, score, parameters)
    fields = frozen_space_fields(result["frozen_space"], space)
    reference = yaml.safe_load((root / REFERENCE).read_text(encoding="utf-8"))
    flat = {**reference["model"]["architecture"], **reference["training"]}
    outside = inside({axis: flat[axis] for axis in AXIS_FIELD}, fields)
    best_per_dataset = {}
    for dataset in study.identities:
        jobs = [
            j for j in plan["jobs"] if j["dataset_id"] == dataset and j["status"] == "completed"
        ]
        if jobs:
            top = max(jobs, key=lambda j: (j["best_validation_mcc"], j["point_id"]))
            best_per_dataset[dataset] = {
                "configuration": top["point_id"],
                "mcc": round(top["best_validation_mcc"], 4),
            }
    report |= {
        "rule_a": result,
        "proposed_frozen_space": None if not complete else fields,
        "reference_outside_on": outside,
        "reference_is_trial_0": complete and not outside,
        "median_score_by_axis": by_axis(points, score),
        "best_per_dataset": best_per_dataset,
        "table": [
            {
                "id": p,
                "score": round(score[p], 4),
                "parameters": parameters[p],
                **{axis: points[p][axis] for axis in (*SIZE_AXES, *OTHER_AXES)},
            }
            for p in sorted(score, key=score.get, reverse=True)
        ],  # fmt: skip
    }
    return report


def main(argv: list[str] | None = None) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plan",
        type=Path,
        default=ROOT
        / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json",
    )
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = analyze(plan, ROOT, allow_incomplete=args.allow_incomplete)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
