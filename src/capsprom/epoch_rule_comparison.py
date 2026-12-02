"""Median against max epoch rule (contract configs/epoch_rule_comparison_v1.yaml, R-471).

Rule A selects the lower median of the five fold best epochs. The candidate selects their
maximum. Both are compared leave one fold out on the stored inner validation curves: for
each inner fold f, each rule picks its epoch from the best epochs of the other four folds
of the same seed (lower median of four = the second smallest), and fold f's validation MCC
is read at both epochs. The paired difference MCC(max) - MCC(median) is summarized per unit
and dataset by its median over the 50 folds (10 seeds x 5 folds), and the protocol by the
median over every unit and dataset. The max becomes the primary rule only if that gain is
at least delta; otherwise the median stays. No test file is read.

A fold whose curve stopped (best epoch + patience) before the max epoch of the other four
is rerun without early stopping through the epoch-floor training paths
(`capsprom.epoch_floor`), whose loader, measurement plan, and equivalence check are reused.
"""

from __future__ import annotations

import statistics
from typing import Any, Iterable, Mapping, Sequence

from .epoch_floor import Sensitivity, Unit
from .state import write_json_atomic

MEDIAN = "lower_median_fold_best_epoch"
MAX = "max_fold_best_epoch"


def rule_epochs(best_epochs: Sequence[int]) -> tuple[int, int]:
    """(lower median, max) of fold best epochs; the lower median of five is rule A (R-098)."""

    ordered = sorted(int(epoch) for epoch in best_epochs)
    return ordered[(len(ordered) - 1) // 2], ordered[-1]


def compare_unit(unit: Unit, curves: Mapping[str, Any], extended: Iterable[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """Leave-one-fold-out rows of one unit; folds whose curve is too short are listed."""

    full = {(d, c["seed"], c["fold"]): c["validation_mcc"] for part in extended for d, items in part.items() for c in items}
    datasets: dict[str, Any] = {}
    missing = []
    for dataset in unit.datasets:
        items = curves["curves"][dataset]
        rows = []
        for curve in items:
            others = [o["best_epoch"] for o in items if o["seed"] == curve["seed"] and o["fold"] != curve["fold"]]
            if len(others) != 4:
                raise ValueError(f"{dataset} seed {curve['seed']} does not have five inner folds")
            median_epoch, max_epoch = rule_epochs(others)
            mcc = full.get((dataset, curve["seed"], curve["fold"]), curve["validation_mcc"])
            if len(mcc) < max_epoch:
                missing.append({"dataset": dataset, "seed": curve["seed"], "fold": curve["fold"], "max_epoch": max_epoch})
                continue
            a, b = float(mcc[median_epoch - 1]), float(mcc[max_epoch - 1])
            rows.append({"seed": curve["seed"], "fold": curve["fold"], "median_epoch": median_epoch, "max_epoch": max_epoch,
                         "mcc_median": a, "mcc_max": b, "difference": b - a})  # fmt: skip
        complete = len(rows) == len(items)
        datasets[dataset] = {"folds": rows, "median_difference": statistics.median(r["difference"] for r in rows) if complete else None}
    return {"unit": unit.name, "datasets": datasets, "needs_extension": missing}


def decide(records: Sequence[Mapping[str, Any]], delta: float) -> dict[str, Any]:
    """One rule for the protocol: the max only if the median of the dataset medians gains >= delta."""

    cells = [(r["unit"], d, item["median_difference"]) for r in records for d, item in r["datasets"].items()]
    if not cells or any(value is None for _, _, value in cells) or any(r["needs_extension"] for r in records):
        raise ValueError("a unit still has folds that need extension")
    gain = statistics.median(value for _, _, value in cells)
    primary = MAX if gain >= delta - 1e-12 else MEDIAN  # equal to delta within 1e-12 reaches it (R-226)
    per_unit = {r["unit"]: statistics.median(item["median_difference"] for item in r["datasets"].values()) for r in records}
    return {"cells": len(cells), "gain": gain, "delta": delta, "per_unit_gain": per_unit, "primary": primary,
            "sensitivity": MEDIAN if primary == MAX else MAX, "test_used_for_selection": False}  # fmt: skip


def create_plan(comparison: Sensitivity, unit_name: str, root, provisional: Mapping[str, Any]) -> dict[str, Any]:
    """A measurement plan of `capsprom.epoch_floor` with one rerun per listed fold."""

    import json

    path = comparison.output_root(root, unit_name) / "plan_state.json"
    if path.exists():
        plan = json.loads(path.read_text(encoding="utf-8"))
        if plan["sensitivity_contract_sha256"] != comparison.sha256:
            raise ValueError("the plan state belongs to another comparison contract")
        return plan
    if provisional["unit"] != unit_name or provisional["rule_sha256"] != comparison.rule_sha256:
        raise ValueError("the provisional record belongs to another unit or rule")
    jobs = [{"stage": "measure", "dataset": f["dataset"], "seed": f["seed"], "fold": f["fold"], "status": "pending",
             "attempts": 0, "error": None} for f in provisional["needs_extension"]]  # fmt: skip
    plan = {"schema_version": 1, "unit": unit_name, "sensitivity_contract_sha256": comparison.sha256,
            "provisional_record": provisional["needs_extension"], "test_partitions_read": False, "jobs": jobs}  # fmt: skip
    write_json_atomic(path, plan)
    return plan
