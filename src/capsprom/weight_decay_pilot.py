"""Weight decay pilot (AdamW): Adam against AdamW at three decay values
(configs/capsprom_weight_decay_pilot_v1.yaml; R-477, R-488, R-489), and its successor, the
strong weight decay pilot (configs/capsprom_weight_decay_pilot_v2.yaml; R-516, R-518), which
changes only the three values and the host. The arms are read from the contract and must be
one of the approved lists.

s20 and s47 at B = 0 with F1 in every arm, on fold 0 of the recon pilot trio, seeds 42 to 44.
A fit is a `ReconFit` (it checks the materialized files and never opens a test file); the arm's
`adjust` sets F1 and the decay. One resumable plan per (seed, arm), each holding the six
(base, dataset) fits, so a stop loses at most the running fit.

`readout` applies the decision rule fixed in the contract and reads only those plans.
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
from .recon_global import (
    RUNNER_CONTRACT_VERSION,
    ReconFit,
    check_release,
    materialized_files,
    run_recon_screening,
)

ARMS = {"adam": 0.0, "adamw-1e-4": 1e-4, "adamw-1e-3": 1e-3, "adamw-1e-2": 1e-2}
STRONG_ARMS = {"adam": 0.0, "adamw-3e-2": 0.03, "adamw-1e-1": 0.1, "adamw-3e-1": 0.3}
PILOT_ARMS = (ARMS, STRONG_ARMS)  # the arm lists a contract may name (v1, v2)
CONTROL = "adam"
COLLAPSE_MCC = 0.05
PINS = ("precedent", "e15_study", "training_contract", "materialization_record", "stem_choice")
GATE = "training_enabled"


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract and check its pins, its arms, and its epoch rule."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in PINS:  # the stem readout lives under outputs/ and is not on the host
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = {name: arm["weight_decay"] for name, arm in pilot["arms"].items() if isinstance(arm, dict)}
    if arms not in PILOT_ARMS:
        raise ValueError(f"weight decay pilot arms must be one of {PILOT_ARMS}")
    training = yaml.safe_load((root / inputs["training_contract"]).read_text(encoding="utf-8"))
    rule = training["training"]["established"]
    if (rule["maximum_epochs"], rule["patience"]) != (50, 15):
        raise ValueError("the training contract no longer has the current epoch rule")
    if any(base.get("vote_scaling") != "inverse_sqrt" for base in pilot["base_configurations"]):
        raise ValueError("every base configuration carries F1")
    pilot["_sha256"] = sha256_file(path)
    pilot["_training"] = training
    pilot["_arms"] = arms
    return pilot


def adjust_for(weight_decay: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every weight decay pilot arm trains CapsProm")
        capsule = dataclasses.replace(config.capsule, vote_scaling="inverse_sqrt")
        return dataclasses.replace(config, capsule=capsule, weight_decay=weight_decay)

    return adjust


def plan_path(output_root: Path, seed: int, arm: str) -> Path:
    return output_root / f"seed-{seed}" / arm / "plan.json"


def run(
    path: Path,
    root: Path,
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
) -> Path:
    """Train every pending fit, seed by seed and arm by arm; return the output root."""

    pilot = load_pilot(path, root)
    adjusts = {arm: adjust_for(decay) for arm, decay in pilot["_arms"].items()}
    return run_arms(pilot, root, adjusts, release_path=release_path, device=device, max_fits=max_fits)


def run_arms(
    pilot: Mapping[str, Any],
    root: Path,
    adjusts: Mapping[str, Callable[[NeuralTrainingConfig], NeuralTrainingConfig]],
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
) -> Path:
    """The shared loop of the training protocol pilots: gate, then one plan per (seed, arm)."""

    if pilot["execution_gates"].get("owner_design_approval") is not True:
        raise ValueError(f"the {pilot['contract']['name']} contract is not approved by the owner")
    release = None
    if pilot["execution_gates"].get(GATE) is not True:
        if release_path is None:
            raise ValueError(f"{GATE} is closed in the contract and no release was given")
        release = check_release(release_path, "contract_sha256", pilot["_sha256"], GATE)
    output_root = root / pilot["execution"]["output_root"]
    identities = [d["dataset_id"] for d in pilot["design"]["datasets"]]
    files = {i: materialized_files(pilot["_training"], root, i) for i in identities}
    tags = {
        "capsprom.contract_sha256": pilot["_sha256"],
        **({"capsprom.release_sha256": release} if release else {}),
    }
    bases = pilot["base_configurations"]
    left = max_fits
    for seed in pilot["design"]["seeds"]:
        for arm, adjust in adjusts.items():
            if left is not None and left <= 0:
                return output_root
            fit = ReconFit(
                model="capsprom",
                root=root,
                output_dir=output_root / f"seed-{seed}" / arm,
                datasets=files,
                training={
                    "runner_contract_version": RUNNER_CONTRACT_VERSION,
                    "device": device,
                    "maximum_epochs": 50,
                    "patience": 15,
                },
                seed=int(seed),
                tracking_uri=f"sqlite:///{(output_root / 'mlflow.db').as_posix()}",
                experiment_name=pilot["contract"]["name"],
                tags={**tags, "capsprom.arm": arm},
                adjust=adjust,
            )
            target = plan_path(output_root, seed, arm)
            before = _done(target)
            run_recon_screening(bases, identities, fit, target, max_fits=left)
            if left is not None:
                left -= _done(target) - before
    return output_root


def _done(path: Path) -> int:
    if not path.exists():
        return 0
    jobs = json.loads(path.read_text(encoding="utf-8"))["jobs"]
    return sum(job["status"] in {"completed", "failed"} for job in jobs)


def readout(
    plans: Mapping[tuple[int, str], Mapping[str, Any]],
    arms: tuple[str, ...] = tuple(ARMS),
    control: str = CONTROL,
) -> dict[str, Any]:
    """The contract's decision rule over the plans keyed by (seed, arm): the candidate arms
    against `control`, paired by seed; the floor is the control's seed noise."""

    seeds = sorted({seed for seed, _ in plans})
    scores: dict[tuple[str, str, str], dict[int, float | None]] = {}
    for (seed, arm), plan in plans.items():
        for job in plan["jobs"]:
            value = job["best_validation_mcc"] if job["status"] == "completed" else None
            scores.setdefault((arm, job["point_id"], job["dataset_id"]), {})[seed] = value
    cells = sorted({(base, dataset) for _, base, dataset in scores})
    if any(len(scores.get((arm, *cell), {})) != len(seeds) for arm in arms for cell in cells):
        raise ValueError("the readout needs every arm, cell, and seed")
    reference = {cell: scores[(control, *cell)] for cell in cells}
    if any(v is None for runs in reference.values() for v in runs.values()):
        raise ValueError("a control fit failed; the owner decides before any readout")
    noise_floor = statistics.median(statistics.stdev(runs.values()) for runs in reference.values())
    results: dict[str, Any] = {}
    for arm in arms:
        if arm == control:
            continue
        runs = {cell: scores[(arm, *cell)] for cell in cells}
        values = [v for r in runs.values() for v in r.values()]
        failed = sum(v is None for v in values)
        collapses = sum(v is not None and v < COLLAPSE_MCC for v in values)
        differences = {
            f"{base}/{dataset}": (
                None
                if failed
                else statistics.mean(runs[(base, dataset)][s] - reference[(base, dataset)][s] for s in seeds)
            )
            for base, dataset in cells
        }
        median = None if failed else statistics.median(differences.values())
        results[arm] = {
            "failed_fits": failed,
            "collapses": collapses,
            "eligible": failed == 0 and collapses == 0,
            "seed_mean_differences": differences,
            "median_difference": median,
        }
    eligible = {a: r["median_difference"] for a, r in results.items() if r["eligible"]}
    best = max(eligible, key=eligible.__getitem__) if eligible else None
    proposed = best if best is not None and eligible[best] > noise_floor else None
    return {
        "seeds": seeds,
        "cells": [f"{b}/{d}" for b, d in cells],
        "noise_floor": noise_floor,
        "arms": results,
        "best_eligible": best,
        "proposed": proposed or control,
        "decision": (
            f"propose {proposed} for the protocol (owner decides)"
            if proposed
            else f"{control} stays"
        ),
    }


def load_plans(
    output_root: Path, seeds: list[int], arms: tuple[str, ...] = tuple(ARMS)
) -> dict[tuple[int, str], dict[str, Any]]:
    return {
        (seed, arm): json.loads(plan_path(output_root, seed, arm).read_text(encoding="utf-8"))
        for seed in seeds
        for arm in arms
    }
