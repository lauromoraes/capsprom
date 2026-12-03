"""One-cycle pilot: the one-cycle schedule over all 50 epochs against a fixed rate over all 50
epochs, with the current protocol as the reference (configs/capsprom_onecycle_pilot_v1.yaml;
R-477, R-488, R-489).

The design is that of the weight decay pilot (same trio, fold, seeds, bases, and F1), so it
reuses its loop and readout; only the arms differ. Every arm keeps Adam with no decay.
`fixed-50` and `onecycle-50` run all 50 epochs through patience 50; `fixed-es` is the current
protocol (patience 15). The score is still the best fold-0 validation MCC over the epochs run.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .neural_training import NeuralTrainingConfig
from .weight_decay_pilot import PINS, load_plans, readout, run_arms

ARMS = {  # arm -> (learning_rate_schedule, patience)
    "fixed-50": ("fixed", 50),
    "onecycle-50": ("onecycle", 50),
    "fixed-es": ("fixed", 15),
}
CONTROL = "fixed-50"


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract and check its pins, its arms, and the training contract's epoch rule."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in (*PINS, "epoch_rule_comparison"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = [name for name, arm in pilot["arms"].items() if isinstance(arm, dict)]
    if arms != list(ARMS):
        raise ValueError(f"one-cycle pilot arms must be {list(ARMS)}")
    training = yaml.safe_load((root / inputs["training_contract"]).read_text(encoding="utf-8"))
    rule = training["training"]["established"]
    if (rule["maximum_epochs"], rule["patience"]) != (50, 15):
        raise ValueError("the training contract no longer has the current epoch rule")
    if any(base.get("vote_scaling") != "inverse_sqrt" for base in pilot["base_configurations"]):
        raise ValueError("every base configuration carries F1")
    pilot["_sha256"] = sha256_file(path)
    pilot["_training"] = training
    return pilot


def adjust_for(arm: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    schedule, patience = ARMS[arm]

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic" or config.maximum_epochs != 50:
            raise ValueError("every one-cycle pilot arm trains CapsProm for at most 50 epochs")
        capsule = dataclasses.replace(config.capsule, vote_scaling="inverse_sqrt")
        return dataclasses.replace(
            config, capsule=capsule, learning_rate_schedule=schedule, patience=patience
        )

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
    adjusts = {arm: adjust_for(arm) for arm in ARMS}
    return run_arms(pilot, root, adjusts, release_path=release_path, device=device, max_fits=max_fits)


def pilot_readout(plans: Mapping[tuple[int, str], Mapping[str, Any]]) -> dict[str, Any]:
    """The schedule effect decides (onecycle-50 against fixed-50); the epoch-rule effect
    (fixed-50 against fixed-es) is descriptive only and chooses no epoch rule."""

    schedule = readout(plans, arms=("fixed-50", "onecycle-50"), control=CONTROL)
    epoch_rule = readout(plans, arms=("fixed-es", "fixed-50"), control="fixed-es")
    return {
        **schedule,
        "decision": (
            "propose onecycle for the protocol (owner decides, with the epoch-rule comparison)"
            if schedule["proposed"] == "onecycle-50"
            else "the fixed rate stays"
        ),
        "epoch_rule_effect_descriptive": {
            "fixed-50_minus_fixed-es": epoch_rule["arms"]["fixed-50"],
            "noise_floor_of_fixed-es": epoch_rule["noise_floor"],
        },
    }


def read(output_root: Path, seeds: list[int]) -> dict[str, Any]:
    return pilot_readout(load_plans(output_root, seeds, tuple(ARMS)))
