"""Dropout pilot: no dropout against channel dropout (Dropout2d) on the stem output at 0.1, 0.2,
and 0.3 (configs/capsprom_dropout_pilot_v1.yaml; R-522, R-525).

The design is that of the weight decay pilots (same trio, fold, seeds, bases, and F1), so it
reuses their loop and decision rule; only the arms differ. Every arm keeps Adam with no decay.
The readout adds two descriptions from each fit's validation curve (`state.json` history): the
MCC drop 15 epochs after the best epoch (R-498) and the late starts (R-509).
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .neural_training import NeuralTrainingConfig
from .weight_decay_pilot import PINS, load_plans, readout, run_arms

ARMS = {"none": 0.0, "stem-0.1": 0.1, "stem-0.2": 0.2, "stem-0.3": 0.3}
CONTROL = "none"
LATE_MCC, LATE_EPOCH, AFTER_BEST = 0.2, 5, 15


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract and check its pins, its arms, and the training contract's epoch rule."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in (*PINS, "weight_decay_pilot"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = {name: arm["stem_dropout"] for name, arm in pilot["arms"].items() if isinstance(arm, dict)}
    if arms != ARMS:
        raise ValueError(f"dropout pilot arms must be {ARMS}")
    training = yaml.safe_load((root / inputs["training_contract"]).read_text(encoding="utf-8"))
    rule = training["training"]["established"]
    if (rule["maximum_epochs"], rule["patience"]) != (50, 15):
        raise ValueError("the training contract no longer has the current epoch rule")
    if any(base.get("vote_scaling") != "inverse_sqrt" for base in pilot["base_configurations"]):
        raise ValueError("every base configuration carries F1")
    pilot["_sha256"] = sha256_file(path)
    pilot["_training"] = training
    return pilot


def adjust_for(rate: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every dropout pilot arm trains CapsProm")
        capsule = dataclasses.replace(config.capsule, vote_scaling="inverse_sqrt", stem_dropout=rate)
        return dataclasses.replace(config, capsule=capsule)

    return adjust


def run(
    path: Path,
    root: Path,
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
) -> Path:
    pilot = load_pilot(path, root)
    adjusts = {arm: adjust_for(rate) for arm, rate in ARMS.items()}
    return run_arms(pilot, root, adjusts, release_path=release_path, device=device, max_fits=max_fits)


def curve_facts(history: list[Mapping[str, Any]]) -> dict[str, Any]:
    """The late start and the drop AFTER_BEST epochs after the best epoch of one validation curve."""

    mcc = {int(h["epoch"]): float(h["validation_mcc"]) for h in history}
    best = max(mcc, key=lambda e: (mcc[e], -e))  # the earliest epoch wins a tie
    start = next((e for e in sorted(mcc) if mcc[e] >= LATE_MCC), None)
    later = mcc.get(best + AFTER_BEST)
    return {
        "late_start": start is None or start > LATE_EPOCH,
        "drop_after_best": None if later is None else later - mcc[best],
    }


def describe_curves(output_root: Path, seeds: list[int]) -> dict[str, Any]:
    """Per arm and dataset (both bases pooled): late starts and the median drop after the best."""

    facts: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for seed in seeds:
        for arm in ARMS:
            for state in sorted((output_root / f"seed-{seed}" / arm / "jobs").glob("**/state.json")):
                history = json.loads(state.read_text(encoding="utf-8"))["history"]
                facts.setdefault((arm, state.parents[1].name), []).append(curve_facts(history))
    out: dict[str, Any] = {}
    for (arm, dataset), rows in sorted(facts.items()):
        drops = [r["drop_after_best"] for r in rows if r["drop_after_best"] is not None]
        out[f"{arm}/{dataset}"] = {
            "fits": len(rows),
            "late_starts": sum(r["late_start"] for r in rows),
            "median_drop_after_best": statistics.median(drops) if drops else None,
            "fits_with_drop": len(drops),
        }
    return out


def read(output_root: Path, seeds: list[int]) -> dict[str, Any]:
    result = readout(load_plans(output_root, seeds, tuple(ARMS)), arms=tuple(ARMS), control=CONTROL)
    result["curves"] = describe_curves(output_root, seeds)
    return result
