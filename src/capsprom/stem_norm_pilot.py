"""Stem normalization pilot: N0 and F1 against fold collapse at the G3 locks
(configs/capsprom_stem_norm_pilot_v1.yaml; R-436, R-443, R-444, R-463).

Eight arms: R0 (the lock), N0 (fixed-scale stem `BatchNorm`), F1 (vote sum over sqrt(N)), and
N0F1, each at the lock learning rate and at twice it (suffix `-lr2`, the stress setting). Four
datasets, ten seeds, the five inner folds of training contract v2. A fold job is a G3 trial fit
through the pilot Q machinery (`ReconFit` over the contract-v2 materialized training file, which
never opens a test file); the arm's `adjust` sets the capsule fields and the learning rate.

`readout` applies the decision rule fixed in the contract before the run. A fold collapses when
its best validation MCC is below 0.05 (R-436). It reads only `plan_state.json` and each job's
`state.json` (per-epoch validation MCC); it trains nothing and reads no test file.
"""

from __future__ import annotations

import dataclasses
import json
import math
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PINS, PilotQ, _load, fit_config, lock_capsule, make_fit
from .models.capsprom import CapsProm
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit, config_key

FIXES = {"R0": ("none", "none"), "N0": ("batch_fixed", "none"), "F1": ("none", "inverse_sqrt"),
         "N0F1": ("batch_fixed", "inverse_sqrt")}  # fmt: skip
ARMS = (*FIXES, *(f"{arm}-lr2" for arm in FIXES))
CANDIDATES = ("N0", "F1", "N0F1")
COLLAPSE_MCC = 0.05


def arm_fix(arm: str) -> tuple[str, float]:
    """The fix of an arm and its learning-rate factor."""

    fix, _, stress = arm.partition("-")
    if fix not in FIXES or stress not in ("", "lr2"):
        raise ValueError(f"unknown stem normalization pilot arm {arm}")
    return fix, 2.0 if stress else 1.0


def arm_capsule(capsule, arm: str):
    stem, votes = FIXES[arm_fix(arm)[0]]
    return dataclasses.replace(capsule, stem_normalization=stem, vote_scaling=votes)


def _count(module) -> int:
    return sum(p.numel() for p in module.parameters() if p.requires_grad)


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the contract, check its pins, its arms, and that every arm keeps the lock's size."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if tuple(config["design"]["arms"]) != ARMS:
        raise ValueError(f"stem normalization pilot arms must be {ARMS}")
    locks = {}
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        capsule = lock_capsule(lock["config"])
        if {_count(CapsProm(arm_capsule(capsule, arm))) for arm in FIXES} != {lock["parameters"]}:
            raise ValueError(f"an arm of {dataset} changes the lock's parameter count")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def adjust_for(arm: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's."""

    factor = arm_fix(arm)[1]

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every stem normalization pilot arm starts from the locked CapsProm")
        return dataclasses.replace(config, capsule=arm_capsule(config.capsule, arm),
                                   learning_rate=config.learning_rate * factor)  # fmt: skip

    return adjust


def make_arm_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                 **options: Any) -> ReconFit:  # fmt: skip
    fit = make_fit(pilot, root, plan, unit, output_dir, **options)
    return dataclasses.replace(fit, adjust=adjust_for(unit["arm"]))


def mcnemar_one_sided(better: int, worse: int) -> float:
    """Exact one-sided McNemar p: P(Binomial(better + worse, 1/2) >= better)."""

    n = better + worse
    return sum(math.comb(n, k) for k in range(better, n + 1)) / 2**n if n else 1.0


def _trailing_zeros(curve: list[float]) -> int:
    """Epochs at MCC 0 at the end of a fit: how long it sat at the constant predictor when it stopped (F3)."""

    count = 0
    for value in reversed(curve):
        if value != 0.0:
            break
        count += 1
    return count


def _history(output_dir: Path, dataset: Mapping[str, Any], unit: Mapping[str, Any], fold: int) -> list[float]:
    key = config_key(fit_config(dataset["lock"], unit["arm"], int(unit["seed"])))
    path = output_dir / "units" / unit["key"] / "jobs" / key / unit["dataset_id"] / f"fold-{fold}" / "state.json"
    if not path.is_file():
        return []
    return [float(row["validation_mcc"]) for row in json.loads(path.read_text(encoding="utf-8"))["history"]]


def readout(plan: Mapping[str, Any], rule: Mapping[str, Any], output_dir: Path | None = None) -> dict[str, Any]:
    """The decision rule of the contract over a completed plan."""

    if any(job["status"] != "completed" for unit in plan["units"] for job in unit["jobs"].values()):
        raise ValueError("the readout needs every fold job completed")
    threshold, delta = float(rule["collapse_mcc"]), float(rule["mcc_drop_tolerance"])
    mcc: dict[tuple[str, str, int, int], float] = {}
    histories: dict[str, list[dict[str, Any]]] = {}
    datasets = {d["dataset_id"]: d for d in plan["datasets"]}
    for unit in plan["units"]:
        for fold in FOLDS:
            value = float(unit["jobs"][f"fold{fold}"]["best_validation_mcc"])
            mcc[unit["arm"], unit["dataset_id"], int(unit["seed"]), fold] = value
            if value < threshold and output_dir is not None:
                curve = _history(output_dir, datasets[unit["dataset_id"]], unit, fold)
                histories.setdefault(unit["arm"], []).append({
                    "dataset_id": unit["dataset_id"], "seed": unit["seed"], "fold": fold, "epochs": len(curve),
                    "ever_above_threshold": any(v >= threshold for v in curve),
                    "trailing_epochs_at_zero": _trailing_zeros(curve),
                })  # fmt: skip
    pairs = sorted({k[1:] for k in mcc})

    def collapsed(arm: str) -> set[tuple[str, int, int]]:
        return {p for p in pairs if mcc[(arm, *p)] < threshold}

    def mcnemar(arm: str, reference: str) -> dict[str, Any]:
        a, r = collapsed(arm), collapsed(reference)
        better, worse = len(r - a), len(a - r)
        return {"removed": better, "added": worse, "p_one_sided": mcnemar_one_sided(better, worse)}

    def mcc_drops(arm: str) -> dict[str, float | None]:
        out = {}
        for dataset in datasets:
            diffs = [mcc[(arm, *p)] - mcc[("R0", *p)] for p in pairs if p[0] == dataset
                     and mcc[(arm, *p)] >= threshold and mcc[("R0", *p)] >= threshold]  # fmt: skip
            out[dataset] = statistics.median(diffs) if diffs else None
        return out

    counts = {arm: {d: sum(1 for p in collapsed(arm) if p[0] == d) for d in datasets} for arm in ARMS}
    totals = {arm: sum(c.values()) for arm, c in counts.items()}
    alpha = float(rule["alpha"])
    arms: dict[str, Any] = {}
    for arm in CANDIDATES:
        stress = mcnemar(f"{arm}-lr2", "R0-lr2")
        drops = mcc_drops(arm)
        checks = {
            "fewer_collapses_at_twice_the_rate": stress["p_one_sided"] < alpha,
            "not_more_collapses_at_the_lock_rate": totals[arm] <= totals["R0"],
            "mcc_not_lower_by_more_than_delta": all(v is None or v >= -delta for v in drops.values()),
        }
        arms[arm] = {"against_R0_at_twice_the_rate": stress, "median_mcc_difference_at_the_lock_rate": drops,
                     "checks": checks, "passes": all(checks.values())}  # fmt: skip
    for arm in ("F1", "N0F1"):
        arms[arm]["against_N0_at_twice_the_rate"] = mcnemar(f"{arm}-lr2", "N0-lr2")
    if totals["R0-lr2"] < int(rule["minimum_r0_stress_collapses"]):
        decision, adopted = "inconclusive", None
    else:
        better = [a for a in ("F1", "N0F1") if arms[a]["passes"]
                  and (not arms["N0"]["passes"] or arms[a]["against_N0_at_twice_the_rate"]["p_one_sided"] < alpha)]
        if better:
            adopted = min(better, key=lambda a: (totals[f"{a}-lr2"], a != "F1"))
        else:
            adopted = "N0" if arms["N0"]["passes"] else None
        decision = f"adopt {adopted}" if adopted else "drop N0 and F1"
    return {"collapse_counts": counts, "collapse_totals": totals, "candidates": arms,
            "decision": decision, "adopted_arm": adopted, "collapsed_histories": histories}  # fmt: skip
