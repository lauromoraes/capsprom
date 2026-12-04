"""Capsule symmetry-breaking pilot (SB0 to SB2): the late start of Tuned CapsProm under F1 at twice
each lock's learning rate, with the class capsules started asymmetric
(configs/capsprom_symmetry_pilot_v1.yaml; R-576, R-578).

A fold job is a G3 trial fit through the pilot Q machinery, as in the F1 rate pilot: `ReconFit` over
the contract-v2 materialized training file, which never opens a test file. Every arm first takes
the training of the G3 refit contract (`g3_final.training_adjust`: F1 and twice the lock rate),
then its own change: SB1 a larger Xavier gain on the vote transforms, SB2 a learned per-class bias.

`readout` applies the decision rule fixed in the contract. It reads only `plan_state.json` and
each job's `state.json`; it trains nothing and reads no test file.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .f1_rate_pilot import file_curves, start_epoch
from .final_fit_pilot import FOLDS
from .g3_final import training_adjust
from .modeling_pilot_q import LOCK_KEYS, PINS, PilotQ, _load, lock_capsule, make_fit
from .models.capsprom import CapsProm
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit
from .stem_norm_pilot import mcnemar_one_sided

ARM_CHANGES: dict[str, dict[str, Any]] = {
    "SB0": {},
    "SB1": {"vote_init_gain": 2.0},
    "SB2": {"class_bias": "learned"},
}
ARMS = tuple(ARM_CHANGES)
ANCHOR = "SB0"
PREFERENCE = ("SB1", "SB2")  # SB1 adds no parameter (contract decision_rule.propose)

__all__ = ["ARMS", "adjust_for", "file_curves", "load_pilot", "make_arm_fit", "readout", "rule_a_epoch"]


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the contract, check its pins, its arms, and each arm's size against its lock."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in (*PINS, "refit_contract"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if tuple(config["design"]["arms"]) != ARMS:
        raise ValueError(f"symmetry pilot arms must be {ARMS}")
    locks = {}
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        capsule = lock_capsule(lock["config"])
        for arm, change in ARM_CHANGES.items():
            extra = capsule.output_capsules * capsule.output_dim if arm == "SB2" else 0
            count = sum(p.numel() for p in CapsProm(dataclasses.replace(capsule, **change)).parameters())
            if count != lock["parameters"] + extra:
                raise ValueError(f"arm {arm} changes the parameter count of {dataset} beyond its bias")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def adjust_for(arm: str, refit_contract: Mapping[str, Any]) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The refit training (F1, twice the lock rate), then the arm's change to the capsule config."""

    change = ARM_CHANGES[arm]
    refit = training_adjust(refit_contract)
    if refit is None:
        raise ValueError("the symmetry pilot needs the refit contract's training change")

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        config = refit(config)
        return dataclasses.replace(config, capsule=dataclasses.replace(config.capsule, **change))

    return adjust


def make_arm_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                 **options: Any) -> ReconFit:  # fmt: skip
    refit_contract = _load(root / pilot.config["inputs"]["refit_contract"])
    return make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"], refit_contract), **options)


def rule_a_epoch(best_epochs: list[int]) -> int:
    """Rule A: the lower median of the five fold-best epochs."""

    return statistics.median_low(best_epochs)


def readout(plan: Mapping[str, Any], rule: Mapping[str, Any], late_datasets: set[str],
            curves: Callable[[Mapping[str, Any], Mapping[str, Any], int], list[float]]) -> dict[str, Any]:
    """The decision rule of the contract over a completed plan; `curves(dataset, unit, fold)` gives a
    fold's per-epoch validation MCC."""

    if any(job["status"] != "completed" for unit in plan["units"] for job in unit["jobs"].values()):
        raise ValueError("the readout needs every fold job completed")
    late_epoch, late_mcc = int(rule["late_epoch"]), float(rule["late_mcc"])
    collapse, delta, alpha = float(rule["collapse_mcc"]), float(rule["mcc_drop_tolerance"]), float(rule["alpha"])
    datasets = {d["dataset_id"]: d for d in plan["datasets"]}
    best: dict[tuple, float] = {}
    late: dict[tuple, bool] = {}
    start: dict[tuple, int | None] = {}
    unstarted: dict[tuple, bool] = {}
    best_epoch: dict[tuple, int] = {}
    for unit in plan["units"]:
        folds = {}
        for fold in FOLDS:
            cell = (unit["arm"], unit["dataset_id"], int(unit["seed"]), fold)
            job = unit["jobs"][f"fold{fold}"]
            best[cell], best_epoch[cell] = float(job["best_validation_mcc"]), int(job["best_epoch"])
            folds[cell] = curves(datasets[unit["dataset_id"]], unit, fold)
            start[cell] = start_epoch(folds[cell], late_mcc)
            late[cell] = start[cell] is None or start[cell] > late_epoch
        selected = rule_a_epoch([best_epoch[c] for c in folds])
        for cell, curve in folds.items():
            unstarted[cell] = curve[min(selected, len(curve)) - 1] < late_mcc
    pairs = sorted({c[1:] for c in best})
    collapsed = {c: v < collapse for c, v in best.items()}

    def per_dataset(arm: str, flags: Mapping[tuple, bool]) -> dict[str, int]:
        return {d: sum(flags[(arm, *p)] for p in pairs if p[0] == d) for d in datasets}

    def median_over(arm: str, values: Mapping[tuple, float | int | None], d: str) -> float | None:
        known = [values[(arm, *p)] for p in pairs if p[0] == d and values[(arm, *p)] is not None]
        return statistics.median(known) if known else None

    arms = {arm: {"late_starts": per_dataset(arm, late), "collapses": per_dataset(arm, collapsed),
                  "unstarted_at_selection": per_dataset(arm, unstarted),
                  "median_start_epoch": {d: median_over(arm, start, d) for d in datasets},
                  "median_best_epoch": {d: median_over(arm, best_epoch, d) for d in datasets}}
            for arm in ARMS}  # fmt: skip
    candidates = {}
    for arm in ARMS[1:]:
        scope = [p for p in pairs if p[0] in late_datasets]
        removed = sum(late[(ANCHOR, *p)] and not late[(arm, *p)] for p in scope)
        added = sum(late[(arm, *p)] and not late[(ANCHOR, *p)] for p in scope)
        drops = {}
        for d in datasets:
            diffs = [best[(arm, *p)] - best[(ANCHOR, *p)] for p in pairs
                     if p[0] == d and not collapsed[(arm, *p)] and not collapsed[(ANCHOR, *p)]]  # fmt: skip
            drops[d] = statistics.median(diffs) if diffs else None
        p_value = mcnemar_one_sided(removed, added)
        checks = {
            "fewer_late_starts": p_value < alpha,
            "no_more_collapses": sum(arms[arm]["collapses"].values()) <= sum(arms[ANCHOR]["collapses"].values()),
            "no_unstarted_at_selection": not any(arms[arm]["unstarted_at_selection"].values()),
            "mcc_not_lower_by_more_than_delta": all(v is None or v >= -delta for v in drops.values()),
        }
        candidates[arm] = {"late_removed": removed, "late_added": added, "p_one_sided": p_value,
                           "median_mcc_difference": drops, "checks": checks, "passes": all(checks.values())}  # fmt: skip
    proposed = next((arm for arm in PREFERENCE if candidates[arm]["passes"]), ANCHOR)
    decision = f"propose {proposed}" if proposed != ANCHOR else "the refit training (SB0) stays"
    return {"arms": arms, "candidates": candidates, "proposed": proposed, "decision": decision,
            "test_used_for_selection": False}  # fmt: skip
