"""Residual block pilot (residual pilot v2): the five residual stem block variants at B = 1 and 2
against B = 0 (configs/capsprom_global_recon_residual_pilot_v2.yaml; R-575, R-604).

The design is that of the training protocol pilots (recon pilot trio, fold 0, seeds 42 to 44,
s20 and s47 with F1), so it reuses their loop (`weight_decay_pilot.run_arms`): one resumable
plan per (seed, arm). Two stages (`execution.stage_order`): the control b0 first, for every
seed; if any b0 fit collapses or fails, the run stops before any residual arm starts. Then
the ten residual arms. `diagnose` reads the capsule side of every best checkpoint with
`capsule_diagnostics.measure`. `decide` applies the decision rule (rules 1 to 6).
"""

from __future__ import annotations

import dataclasses
import json
import random
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .dropout_pilot import curve_facts
from .models.residual import STEM_RESIDUAL_VARIANTS
from .neural_training import NeuralTrainingConfig
from .weight_decay_pilot import COLLAPSE_MCC, plan_path, run_arms

CONTROL = "b0"
ARMS = {CONTROL: (0, "post_add")} | {
    f"{variant}-b{blocks}": (blocks, variant) for variant in STEM_RESIDUAL_VARIANTS for blocks in (1, 2)
}
PINS = ("proposal", "precedent", "dropout_pilot", "e15_study", "training_contract",
        "materialization_record", "stem_choice")  # fmt: skip
DIAGNOSTIC_ROWS, DIAGNOSTIC_SEED, FOLD = 256, 0, 0


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract and check its pins, its arms, F1, and the training contract's epoch rule."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in PINS:  # the dropout pilot readout lives under outputs/ and is not on the host
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = {
        name: (arm["stem_residual_blocks"], arm["stem_residual_variant"])
        for name, arm in pilot["arms"].items()
        if isinstance(arm, dict) and "stem_residual_blocks" in arm
    }
    if arms != ARMS:
        raise ValueError(f"residual pilot v2 arms must be {ARMS}")
    training = yaml.safe_load((root / inputs["training_contract"]).read_text(encoding="utf-8"))
    rule = training["training"]["established"]
    if (rule["maximum_epochs"], rule["patience"]) != (50, 15):
        raise ValueError("the training contract no longer has the current epoch rule")
    for base in pilot["base_configurations"]:
        if base.get("vote_scaling") != "inverse_sqrt" or base.get("stem_residual_blocks") != 0:
            raise ValueError("every base configuration carries F1 and no block")
    pilot["_sha256"] = sha256_file(path)
    pilot["_training"] = training
    return pilot


def adjust_for(blocks: int, variant: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every residual pilot v2 arm trains CapsProm")
        capsule = dataclasses.replace(
            config.capsule, vote_scaling="inverse_sqrt", stem_residual_blocks=blocks,
            stem_residual_variant=variant,
        )  # fmt: skip
        return dataclasses.replace(config, capsule=capsule)

    return adjust


def job_dir(output_root: Path, seed: int, arm: str, config: Mapping[str, Any], dataset_id: str) -> Path:
    from .recon_global import config_key

    key = config_key({k: v for k, v in config.items() if k != "id"})  # run_recon_screening drops the id
    return output_root / f"seed-{seed}" / arm / "jobs" / key / dataset_id / f"fold-{FOLD}"


def control_check(output_root: Path, seeds: list[int], bases: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The b0 stage: it passes when every b0 fit has completed, none collapsed and none failed."""

    jobs = []
    for seed in seeds:
        path = plan_path(output_root, seed, CONTROL)
        if path.exists():
            jobs += [{**job, "seed": seed} for job in json.loads(path.read_text(encoding="utf-8"))["jobs"]]
    completed = [job for job in jobs if job["status"] == "completed"]
    collapsed = [job for job in completed if job["best_validation_mcc"] < COLLAPSE_MCC]
    failed = [job for job in jobs if job["status"] == "failed"]
    late = 0
    for job in completed:
        state = job_dir(output_root, job["seed"], CONTROL, bases[job["point_id"]], job["dataset_id"]) / "state.json"
        late += curve_facts(json.loads(state.read_text(encoding="utf-8"))["history"])["late_start"]
    return {
        "fits": len(jobs),
        "ended": len(completed) + len(failed),
        "collapsed": [[j["seed"], j["point_id"], j["dataset_id"], j["best_validation_mcc"]] for j in collapsed],
        "failed": [[j["seed"], j["point_id"], j["dataset_id"]] for j in failed],
        "late_starts": late,
        "passes": bool(jobs) and len(completed) == len(jobs) and not collapsed,
    }


def run(
    path: Path,
    root: Path,
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
    run_arms: Callable[..., Path] = run_arms,
) -> dict[str, Any]:
    """b0 for every seed, then, only if it passes, the ten residual arms."""

    pilot = load_pilot(path, root)
    seeds = [int(s) for s in pilot["design"]["seeds"]]
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    before = control_check(root / pilot["execution"]["output_root"], seeds, bases)["ended"]
    output_root = run_arms(pilot, root, {CONTROL: adjust_for(*ARMS[CONTROL])},
                           release_path=release_path, device=device, max_fits=max_fits)  # fmt: skip
    check = control_check(output_root, seeds, bases)
    if not check["passes"]:
        return {"output_root": str(output_root), "stage": "control", "control": check}
    left = None if max_fits is None else max_fits - (check["ended"] - before)
    residual = {arm: adjust_for(*value) for arm, value in ARMS.items() if arm != CONTROL}
    if left is None or left > 0:
        run_arms(pilot, root, residual, release_path=release_path, device=device, max_fits=left)
    return {"output_root": str(output_root), "stage": "residual", "control": check}


def validation_rows(root: Path, files: Mapping[str, str], seed: int = DIAGNOSTIC_SEED) -> list[str]:
    """DIAGNOSTIC_ROWS fold-0 validation sequences of one identity, sampled with a fixed seed."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset

    train_path = root / files["train_path"]
    if sha256_file(train_path) != files["train_sha256"]:
        raise ValueError(f"materialized training file changed: {train_path}")
    config = DataConfig(
        train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
        max_test_samples=None, random_seed=seed,
    )  # fmt: skip
    split = read_dataset(train_path, config, max_samples=None)
    folds = _read_fold_assignments(root / files["fold_manifest"])
    valid = [x for x, row_id in zip(split.sequences, split.row_ids) if folds[row_id] == FOLD]
    random.Random(seed).shuffle(valid)
    return valid[:DIAGNOSTIC_ROWS]


def diagnose_checkpoint(settings: NeuralTrainingConfig, sequences: list[str]) -> dict[str, Any]:
    """Rebuild one fit's model from its settings, load its best checkpoint, and measure it."""

    import torch

    from .capsule_diagnostics import measure
    from .neural_training import build_neural_model, encode_one_hot

    model = build_neural_model(settings)
    state = torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"]
    model.load_state_dict(state)
    return measure(model, encode_one_hot(sequences, 81))


def diagnose(path: Path, root: Path, output_root: Path | None = None) -> dict[str, Any]:
    """Capsule diagnostics of every completed fit's best checkpoint, on CPU; trains nothing."""

    from .canonical_neural import _canonical_training_config
    from .recon_global import RUNNER_CONTRACT_VERSION, materialized_files, model_contract

    pilot = load_pilot(path, root)
    output_root = output_root or root / pilot["execution"]["output_root"]
    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    rows = {
        d["dataset_id"]: validation_rows(root, materialized_files(pilot["_training"], root, d["dataset_id"]))
        for d in pilot["design"]["datasets"]
    }
    report: dict[str, Any] = {}
    for seed in pilot["design"]["seeds"]:
        for arm, (blocks, variant) in ARMS.items():
            plan = plan_path(output_root, seed, arm)
            if not plan.exists():
                continue
            for job in json.loads(plan.read_text(encoding="utf-8"))["jobs"]:
                if job["status"] != "completed":
                    continue
                config = bases[job["point_id"]]
                folder = job_dir(output_root, int(seed), arm, config, job["dataset_id"])
                settings = adjust_for(blocks, variant)(_canonical_training_config(
                    model_contract("capsprom", config, training), int(seed), folder))  # fmt: skip
                report[f"{seed}/{arm}/{job['point_id']}/{job['dataset_id']}"] = diagnose_checkpoint(
                    settings, rows[job["dataset_id"]]
                )
    return {"contract_sha256": pilot["_sha256"], "fits": report}


NEW_VARIANTS = ("identity_start", "bottleneck", "dilated", "bn_branch")
DEFAULT, MARGIN = "identity_start", -0.01


def decide(plans: Mapping[tuple[int, str], Mapping[str, Any]]) -> dict[str, Any]:
    """The contract's decision rule (rules 1 to 6) over the plans keyed by (seed, arm)."""

    from .weight_decay_pilot import readout

    controls = [
        (seed, job["point_id"], job["dataset_id"], job["best_validation_mcc"])
        for (seed, arm), plan in plans.items() if arm == CONTROL
        for job in plan["jobs"]
        if job["status"] == "completed" and job["best_validation_mcc"] < COLLAPSE_MCC
    ]  # fmt: skip
    if controls:  # rule 5
        return {"decision": "owner_told_control_collapse", "control_collapses": controls}
    paired = readout(plans, arms=tuple(ARMS), control=CONTROL)  # raises if a control fit failed
    variants: dict[str, Any] = {}
    for variant in NEW_VARIANTS + ("post_add",):
        one, two = paired["arms"][f"{variant}-b1"], paired["arms"][f"{variant}-b2"]
        clean = one["eligible"] and two["eligible"]  # no fit failed or collapsed, at B = 1 or 2
        median = two["median_difference"]
        variants[variant] = {
            "median_b2": median,
            "median_b1": one["median_difference"],  # descriptive only
            "collapses": one["collapses"] + two["collapses"],
            "failed_fits": one["failed_fits"] + two["failed_fits"],
            "eligible": clean and median is not None and median >= MARGIN,  # rule 1
        }
    floor = paired["noise_floor"]
    eligible = {v: variants[v]["median_b2"] for v in NEW_VARIANTS if variants[v]["eligible"]}
    result: dict[str, Any] = {"noise_floor": floor, "variants": variants, "paired": paired}
    if not eligible:  # rule 4
        return {**result, "decision": "owner_told_no_new_variant_eligible", "chosen": None}
    if DEFAULT not in eligible:  # rule 6
        named = max(eligible, key=eligible.__getitem__)
        return {**result, "decision": "owner_decides_identity_start_not_eligible", "named": named, "chosen": None}
    beat = {v: m for v, m in eligible.items() if v != DEFAULT and m - eligible[DEFAULT] > floor}  # rule 3
    if not beat:  # rule 2
        return {**result, "decision": "identity_start", "chosen": DEFAULT}
    chosen = max(beat, key=beat.__getitem__)
    return {**result, "decision": chosen, "chosen": chosen, "combination_note": len(beat) > 1,
            "beating_identity_start": sorted(beat)}  # fmt: skip


def read(path: Path, root: Path, output_root: Path | None = None) -> dict[str, Any]:
    """Apply the decision rule to the returned plans; trains nothing, reads no test file."""

    from .weight_decay_pilot import load_plans

    pilot = load_pilot(path, root)
    output_root = output_root or root / pilot["execution"]["output_root"]
    seeds = [int(s) for s in pilot["design"]["seeds"]]
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    result = decide(load_plans(output_root, seeds, tuple(ARMS)))
    result["control"] = control_check(output_root, seeds, bases)
    result["contract_sha256"] = pilot["_sha256"]
    return result
