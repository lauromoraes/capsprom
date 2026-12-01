"""Rule A of M-17 on the E16 stage-1 CNN screening on recon (R-263, R-372, M-19c).

The score of a configuration is the cluster-weighted fold-0 trial score of the 30 primary
recon datasets, as for E15 (`recon_global.screening_scores`); a configuration that failed
on any dataset has no score. Steps 2 and 3 (the equivalent set E and the lean set E_lean)
are those of the G3 analysis (`scripts/analyze_g3_screening_rule_a.py`), unchanged.

Step 4 on the CNN space of the study contract (`space.size_axes`, `space.other_axes`):

- size axes from E_lean: `layers`, `filters`, `pool`, `stride`, `dense_units`;
- other axes from E: `kernel`, `learning_rate`, `batch_size`.

The per-layer axes (filters, kernel, pool, stride) are shared by both layers in
`CnnSearchSpace`, so a range pools the values of every layer of every member. Ranges are
read as in the G3 analysis: filters, dense units, and learning rate as [low, high];
kernel as the odd grid values between the lowest and highest used; layers, pool, stride,
and batch size as the set of values used (pool 0 means no pooling, so it is not ordered).

Then the starting-trial extension of the study contract (`starting_trials.frozen_space_rule`):
every field is widened to include every value of the four starting trials. The proposed
frozen space is the extended one, in the field form of `CnnSearchSpace` (the form a
successor contract writes as stage_2_search.frozen_space). The report also gives the rule-A
space before the extension, the axes the extension widened, a decode check of the proposed
space (the conditional mapping must give a valid configuration everywhere), the median
score by axis value, and each dataset's best fold-0 configuration. `--allow-incomplete`
reads a plan that is still running; such a report is provisional and never proposes a
space. Nothing here reads a test partition.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Iterable, Mapping

from scipy.stats import qmc

from capsprom.recon_global import config_key, load_study, screening_scores
from capsprom.search_spaces import CnnSearchSpace, check_round_trip
from scripts.analyze_g3_screening_rule_a import lean_sets

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("configs/cnn_global_recon_study_v2.yaml")
SIZE_AXES = ("layers", "filters", "pool", "stride", "dense_units")
OTHER_AXES = ("kernel", "learning_rate", "batch_size")
FIELD = {"layers": "layer_counts", "filters": "filters", "kernel": "kernels", "pool": "pools",
         "stride": "strides", "dense_units": "dense_units", "learning_rate": "learning_rate",
         "batch_size": "batch_sizes"}  # fmt: skip
RANGE = {"filters", "dense_units", "learning_rate"}
LAYER_INDEX = {"filters": 0, "kernel": 1, "pool": 2, "stride": 3}
DECODE_CHECK_POINTS = 4096
DECODE_CHECK_SEED = 2026120101


def values(config: Mapping[str, Any], axis: str) -> list:
    """Every value `config` takes on `axis` (one per layer for the per-layer axes)."""

    if axis == "layers":
        return [len(config["layers"])]
    if axis in LAYER_INDEX:
        return [layer[LAYER_INDEX[axis]] for layer in config["layers"]]
    return [config[axis]]


def field_values(configs: Iterable[Mapping[str, Any]], axis: str, base: CnnSearchSpace) -> list:
    """The `CnnSearchSpace` field value spanned by `configs` on `axis`."""

    used = sorted({value for config in configs for value in values(config, axis)})
    if axis in RANGE:
        return [used[0], used[-1]]
    if axis == "kernel":
        return [k for k in base.kernels if used[0] <= k <= used[-1]]
    return used


def frozen_space_fields(
    lean: list[Mapping[str, Any]], equivalent: list[Mapping[str, Any]], base: CnnSearchSpace
) -> dict[str, list]:
    fields = {FIELD[axis]: field_values(lean, axis, base) for axis in SIZE_AXES}
    fields |= {FIELD[axis]: field_values(equivalent, axis, base) for axis in OTHER_AXES}
    return fields


def extend(fields: Mapping[str, list], starting: list[Mapping[str, Any]], base: CnnSearchSpace) -> dict[str, list]:
    """Widen every field to include every value of the starting trials."""

    extended = {}
    for axis, name in FIELD.items():
        used = [value for config in starting for value in values(config, axis)]
        if axis in RANGE:
            extended[name] = [min(fields[name][0], *used), max(fields[name][1], *used)]
        elif axis == "kernel":
            low, high = min(fields[name][0], *used), max(fields[name][-1], *used)
            extended[name] = [k for k in base.kernels if low <= k <= high]
        else:
            extended[name] = sorted(set(fields[name]) | set(used))
    return extended


def outside(config: Mapping[str, Any], fields: Mapping[str, list]) -> list[str]:
    """Axes on which `config` lies outside the space (empty when inside)."""

    out = []
    for axis, name in FIELD.items():
        allowed = fields[name]
        for value in values(config, axis):
            if (allowed[0] <= value <= allowed[1]) if axis in RANGE else value in allowed:
                continue
            out.append(axis)
            break
    return out


def decode_check(space: CnnSearchSpace) -> int:
    """Points of a fixed Sobol sample on which the conditional mapping fails or leaves the space."""

    failures = 0
    points = qmc.Sobol(d=space.dimensions, scramble=True, seed=DECODE_CHECK_SEED).random(DECODE_CHECK_POINTS)
    fields = {name: list(getattr(space, name)) for name in FIELD.values()}
    for point in points:
        try:
            config = space.decode(list(point))
        except (ValueError, IndexError, ZeroDivisionError):
            failures += 1
            continue
        positions = space.sequence_length
        for _, kernel, pool, stride in config["layers"]:
            positions = space.after(positions, kernel, stride, pool)
        if positions < 1 or outside(config, fields):
            failures += 1
    return failures


def by_axis(points: Mapping[str, dict], score: Mapping[str, float]) -> dict[str, dict]:
    """Median score by axis value; a two-layer configuration counts once for each value it uses."""

    table: dict[str, dict] = {}
    for axis in ("layers", "kernel", "pool", "stride", "batch_size"):
        groups: dict[Any, list[float]] = {}
        for point_id, value in score.items():
            for used in set(values(points[point_id], axis)):
                groups.setdefault(used, []).append(value)
        table[axis] = {str(k): {"configurations": len(v), "median_score": round(statistics.median(v), 4)}
                       for k, v in sorted(groups.items())}  # fmt: skip
    return table


def analyze(plan: Mapping[str, Any], root: Path, *, allow_incomplete: bool = False) -> dict[str, Any]:
    study = load_study(root / STUDY, root)
    if study.model != "cnn":
        raise ValueError("this analysis reads the E16 CNN study only")
    configurations = study.screening_configurations(root)
    identity = config_key({"configurations": configurations, "identities": list(study.identities), "fold": 0})
    if plan["identity"] != identity:
        raise ValueError("the plan does not belong to this study's screening")
    statuses = [job["status"] for job in plan["jobs"]]
    complete = all(status in {"completed", "failed"} for status in statuses)
    if not complete and not allow_incomplete:
        raise ValueError("the screening has pending jobs; use --allow-incomplete for a provisional report")
    points = {item["id"]: {k: v for k, v in item.items() if k != "id"} for item in configurations}
    base = CnnSearchSpace()
    parameters = {p: base.parameter_count(point) for p, point in points.items()}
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
    best, equivalent, median_size, lean = lean_sets(score, parameters)
    rule_a_fields = frozen_space_fields([points[p] for p in lean], [points[p] for p in equivalent], base)
    starting = [dict(config) for config in study.search_settings().starting_configs]
    fields = extend(rule_a_fields, starting, base)
    space = CnnSearchSpace(**{name: tuple(value) for name, value in fields.items()})
    for config in [*starting, *(points[p] for p in lean)]:
        check_round_trip(space, config)  # every lean member and starting trial is reachable
    best_per_dataset = {}
    for dataset in study.identities:
        jobs = [j for j in plan["jobs"] if j["dataset_id"] == dataset and j["status"] == "completed"]
        if jobs:
            top = max(jobs, key=lambda j: (j["best_validation_mcc"], j["point_id"]))
            best_per_dataset[dataset] = {"configuration": top["point_id"], "mcc": round(top["best_validation_mcc"], 4)}
    report |= {
        "rule_a": {
            "best": [max(score, key=score.get), round(best, 4)],
            "equivalent_set": equivalent,
            "equivalent_median_parameters": median_size,
            "lean_set": lean,
            "space_before_extension": rule_a_fields,
        },
        "starting_trials_outside_rule_a": {
            item["id"]: outside(config, rule_a_fields)
            for item, config in zip(study.contract["starting_trials"]["trials"], starting)
        },
        "widened_by_extension": sorted(name for name in fields if fields[name] != rule_a_fields[name]),
        "fixed_fields": sorted(name for name, value in fields.items() if len(set(value)) == 1),
        "decode_check": {"points": DECODE_CHECK_POINTS, "seed": DECODE_CHECK_SEED, "failures": decode_check(space)},
        "proposed_frozen_space": None if not complete else fields,
        "median_score_by_axis": by_axis(points, score),
        "best_per_dataset": best_per_dataset,
        "table": [
            {"id": p, "score": round(score[p], 4), "parameters": parameters[p], **points[p]}
            for p in sorted(score, key=score.get, reverse=True)
        ],
    }
    return report


def main(argv: list[str] | None = None) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plan", type=Path, default=ROOT / "outputs/remote_snapshots/cnn_global_recon_study_v2/screening/plan.json"
    )
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = analyze(plan, ROOT, allow_incomplete=args.allow_incomplete)
    print(json.dumps(report, indent=1))
    return report


if __name__ == "__main__":
    main()
