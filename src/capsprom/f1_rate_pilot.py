"""F1 learning-rate pilot: the late start of Tuned CapsProm under F1 at 1, 2 and 4 times each
lock's learning rate (configs/capsprom_f1_rate_pilot_v1.yaml; R-509, R-510).

A fold job is a G3 trial fit through the pilot Q machinery, as in the stem normalization pilot
(`capsprom.stem_norm_pilot`): `ReconFit` over the contract-v2 materialized training file, which
never opens a test file. The arm's `adjust` sets vote_scaling inverse_sqrt (F1, R-485) and
multiplies the lock's learning rate.

`readout` applies the decision rule fixed in the contract. A fold starts late when its
validation MCC first reaches `late_mcc` after epoch `late_epoch`, or never; it collapses when its
best validation MCC is below `collapse_mcc`. It reads only `plan_state.json` and each job's
`state.json`; it trains nothing and reads no test file.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PINS, PilotQ, _load, fit_config, lock_capsule, make_fit
from .models.capsprom import CapsProm
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit, config_key
from .stem_norm_pilot import mcnemar_one_sided

FACTORS = {"F1-x1": 1.0, "F1-x2": 2.0, "F1-x4": 4.0}
ARMS = tuple(FACTORS)
ANCHOR = "F1-x1"


def arm_capsule(capsule):
    return dataclasses.replace(capsule, stem_normalization="none", vote_scaling="inverse_sqrt")


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the contract, check its pins, its arms, and that F1 keeps each lock's size."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in (*PINS, "stem_choice_readout"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if tuple(config["design"]["arms"]) != ARMS:
        raise ValueError(f"F1 rate pilot arms must be {ARMS}")
    locks = {}
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        if sum(p.numel() for p in CapsProm(arm_capsule(lock_capsule(lock["config"]))).parameters()) != lock["parameters"]:
            raise ValueError(f"F1 changes the parameter count of {dataset}")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def adjust_for(arm: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's."""

    factor = FACTORS[arm]

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every F1 rate pilot arm starts from the locked CapsProm")
        return dataclasses.replace(config, capsule=arm_capsule(config.capsule), learning_rate=config.learning_rate * factor)

    return adjust


def make_arm_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                 **options: Any) -> ReconFit:  # fmt: skip
    return make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"]), **options)


def _history(output_dir: Path, dataset: Mapping[str, Any], unit: Mapping[str, Any], fold: int) -> list[float]:
    key = config_key(fit_config(dataset["lock"], unit["arm"], int(unit["seed"])))
    path = output_dir / "units" / unit["key"] / "jobs" / key / unit["dataset_id"] / f"fold-{fold}" / "state.json"
    return [float(row["validation_mcc"]) for row in json.loads(path.read_text(encoding="utf-8"))["history"]]


def start_epoch(curve: list[float], threshold: float) -> int | None:
    """First epoch whose validation MCC reaches the threshold; None if none does."""

    return next((epoch for epoch, value in enumerate(curve, 1) if value >= threshold), None)


def readout(plan: Mapping[str, Any], rule: Mapping[str, Any], late_datasets: set[str],
            curves: Callable[[Mapping[str, Any], Mapping[str, Any], int], list[float]]) -> dict[str, Any]:
    """The decision rule of the contract over a completed plan. `late_datasets` are the datasets of role
    late; `curves(dataset, unit, fold)` gives a fold's
    per-epoch validation MCC."""

    if any(job["status"] != "completed" for unit in plan["units"] for job in unit["jobs"].values()):
        raise ValueError("the readout needs every fold job completed")
    late_epoch, late_mcc = int(rule["late_epoch"]), float(rule["late_mcc"])
    collapse, delta, alpha = float(rule["collapse_mcc"]), float(rule["mcc_drop_tolerance"]), float(rule["alpha"])
    datasets = {d["dataset_id"]: d for d in plan["datasets"]}
    late_sets = set(late_datasets)
    best: dict[tuple, float] = {}
    late: dict[tuple, bool] = {}
    best_epoch: dict[tuple, int] = {}
    for unit in plan["units"]:
        for fold in FOLDS:
            cell = (unit["arm"], unit["dataset_id"], int(unit["seed"]), fold)
            job = unit["jobs"][f"fold{fold}"]
            best[cell], best_epoch[cell] = float(job["best_validation_mcc"]), int(job["best_epoch"])
            first = start_epoch(curves(datasets[unit["dataset_id"]], unit, fold), late_mcc)
            late[cell] = first is None or first > late_epoch
    pairs = sorted({c[1:] for c in best})

    def per_dataset(arm: str, flags: Mapping[tuple, bool]) -> dict[str, int]:
        return {d: sum(flags[(arm, *p)] for p in pairs if p[0] == d) for d in datasets}

    collapsed = {c: v < collapse for c, v in best.items()}
    arms: dict[str, Any] = {}
    for arm in ARMS:
        median_epoch = {d: statistics.median(best_epoch[(arm, *p)] for p in pairs if p[0] == d) for d in datasets}
        arms[arm] = {"late_starts": per_dataset(arm, late), "collapses": per_dataset(arm, collapsed),
                     "median_best_epoch": median_epoch}  # fmt: skip
    candidates = {}
    for arm in ARMS[1:]:
        scope = [p for p in pairs if p[0] in late_sets]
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
            "mcc_not_lower_by_more_than_delta": all(v is None or v >= -delta for v in drops.values()),
        }
        candidates[arm] = {"late_removed": removed, "late_added": added, "p_one_sided": p_value,
                           "median_mcc_difference": drops, "checks": checks, "passes": all(checks.values())}  # fmt: skip
    passing = [arm for arm in ARMS[1:] if candidates[arm]["passes"]]
    proposed = min(passing, key=FACTORS.__getitem__) if passing else ANCHOR
    decision = f"propose {proposed}" if passing else "the lock rate stays"
    return {"arms": arms, "candidates": candidates, "proposed": proposed, "decision": decision,
            "test_used_for_selection": False}  # fmt: skip


def file_curves(output_dir: Path) -> Callable[[Mapping[str, Any], Mapping[str, Any], int], list[float]]:
    return lambda dataset, unit, fold: _history(output_dir, dataset, unit, fold)
