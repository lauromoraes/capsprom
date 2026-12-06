"""Primary-scale pilot (configs/capsprom_primary_scale_pilot_v1.yaml; R-706, R-727, R-731).

A BatchNorm on the primary convolution output before the squash (`primary_normalization`),
without blocks and with three residual variants at B = 2, plus the F3 patience floor
(`patience_floor_mcc`, R-713) on identity_start-b2 without the lever. The design is that of the
residual pilot v2, so the loop, the b0-first stage, the job folders and the diagnostics are
reused from `residual_pilot_v2`. `decide` applies rules 1 to 5 and 7 of the contract.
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
from .residual_pilot_v2 import CONTROL, control_check, diagnose_checkpoint, job_dir, validation_rows
from .weight_decay_pilot import COLLAPSE_MCC, load_plans, plan_path, readout, run_arms

# arm: (stem_residual_blocks, stem_residual_variant, primary_normalization, patience_floor_mcc)
ARMS: dict[str, tuple[int, str, str, float | None]] = {
    CONTROL: (0, "post_add", "none", None),
    "b0-pn": (0, "post_add", "batch", None),
    "bn_branch-b2-pn": (2, "bn_branch", "batch", None),
    "identity_start-b2-pn": (2, "identity_start", "batch", None),
    "bottleneck-b2-pn": (2, "bottleneck", "batch", None),
    "identity_start-b2": (2, "identity_start", "none", None),
    "identity_start-b2-f3": (2, "identity_start", "none", 0.05),
}
LEVER, ANCHOR, TWIN = "b0-pn", "identity_start-b2", "identity_start-b2-f3"
RESIDUAL = ("bn_branch-b2-pn", "identity_start-b2-pn", "bottleneck-b2-pn")
PINS = ("proposal", "collapse_proposal", "precedent", "training_contract", "materialization_record")
MARGIN, F3_SHARE, F3_SHIFT = -0.01, 0.25, 0.01


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract and check its pins, its arms, F1, and the training contract's epoch rule."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in PINS:  # the v2 readout lives under outputs/ and is not on the host
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = {
        name: (arm["stem_residual_blocks"], arm.get("stem_residual_variant", "post_add"),
               arm["primary_normalization"], arm.get("patience_floor_mcc"))
        for name, arm in pilot["arms"].items()
    }  # fmt: skip
    if arms != ARMS:
        raise ValueError(f"primary-scale pilot arms must be {ARMS}")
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


def adjust_for(
    blocks: int, variant: str, normalization: str, floor: float | None
) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != "capsprom_basic":
            raise ValueError("every primary-scale pilot arm trains CapsProm")
        capsule = dataclasses.replace(
            config.capsule, vote_scaling="inverse_sqrt", stem_residual_blocks=blocks,
            stem_residual_variant=variant, primary_normalization=normalization,
        )  # fmt: skip
        return dataclasses.replace(config, capsule=capsule, patience_floor_mcc=floor)

    return adjust


def run(
    path: Path,
    root: Path,
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
    run_arms: Callable[..., Path] = run_arms,
) -> dict[str, Any]:
    """b0 for every seed, then, only if no b0 fit collapsed or failed, the six other arms."""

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
    others = {arm: adjust_for(*value) for arm, value in ARMS.items() if arm != CONTROL}
    if left is None or left > 0:
        run_arms(pilot, root, others, release_path=release_path, device=device, max_fits=left)
    return {"output_root": str(output_root), "stage": "arms", "control": check}


def _scores(plans: Mapping[tuple[int, str], Mapping[str, Any]], arm: str) -> dict[tuple[int, str, str], float | None]:
    return {
        (seed, job["point_id"], job["dataset_id"]): job["best_validation_mcc"] if job["status"] == "completed" else None
        for (seed, name), plan in plans.items() if name == arm
        for job in plan["jobs"]
    }  # fmt: skip


def f3_reading(plans: Mapping[tuple[int, str], Mapping[str, Any]]) -> dict[str, Any]:
    """Rule 7 on the anchor and its twin only, paired by (seed, base, dataset)."""

    anchor, twin = _scores(plans, ANCHOR), _scores(plans, TWIN)
    if set(anchor) != set(twin) or any(v is None for v in [*anchor.values(), *twin.values()]):
        return {"decision": "owner_told_f3_fits_missing_or_failed"}
    collapsed = sorted(k for k, v in anchor.items() if v < COLLAPSE_MCC)
    escaped = [k for k in collapsed if twin[k] >= COLLAPSE_MCC]
    kept = [k for k in anchor if k not in collapsed]
    shift = statistics.median(twin[k] - anchor[k] for k in kept) if kept else None
    result = {"anchor_collapses": len(collapsed), "escaped": len(escaped),
              "twin_collapses": sum(v < COLLAPSE_MCC for v in twin.values()),
              "median_shift_of_other_fits": shift}  # fmt: skip
    if not collapsed:
        return {**result, "decision": "f3_not_tested_owner_told"}
    if not escaped:
        return {**result, "decision": "f3_dropped"}
    if len(escaped) >= F3_SHARE * len(collapsed) and shift is not None and abs(shift) <= F3_SHIFT:
        return {**result, "decision": "f3_adopted_for_its_scope"}
    return {**result, "decision": "f3_neither_owner_decides"}


def decide(plans: Mapping[tuple[int, str], Mapping[str, Any]]) -> dict[str, Any]:
    """Rules 1 to 5 and 7 of the contract over the plans keyed by (seed, arm)."""

    controls = [(seed, point, dataset, mcc) for (seed, point, dataset), mcc in _scores(plans, CONTROL).items()
                if mcc is not None and mcc < COLLAPSE_MCC]  # fmt: skip
    if controls:  # stage order: the run stops at b0
        return {"decision": "owner_told_control_collapse", "control_collapses": sorted(controls)}
    paired = readout(plans, arms=tuple(ARMS), control=CONTROL)  # raises if a control fit failed
    arms = paired["arms"]

    def eligible(arm: str) -> bool:
        median = arms[arm]["median_difference"]
        return arms[arm]["eligible"] and median is not None and median >= MARGIN

    floor = paired["noise_floor"]
    result: dict[str, Any] = {"noise_floor": floor, "paired": paired, "f3": f3_reading(plans),
                              "lever_admissible": eligible(LEVER)}  # fmt: skip
    if not result["lever_admissible"]:  # rule 1
        return {**result, "decision": "owner_told_lever_not_admissible", "residual": "descriptive only"}
    lever = arms[LEVER]["median_difference"]
    residual = {arm: {"eligible": eligible(arm), "median": arms[arm]["median_difference"],
                      "collapses": arms[arm]["collapses"]} for arm in RESIDUAL}  # fmt: skip
    for arm in RESIDUAL:  # rule 3
        residual[arm]["gain"] = residual[arm]["eligible"] and residual[arm]["median"] - lever > floor
    result["residual"] = residual
    gains = {arm: r["median"] for arm, r in residual.items() if r["gain"]}
    if gains:
        return {**result, "decision": "owner_decides_gain_named", "named": max(gains, key=gains.__getitem__)}
    if any(r["eligible"] for r in residual.values()):  # rule 4
        return {**result, "decision": "owner_told_residual_axis_neutral"}
    return {**result, "decision": "owner_told_no_residual_arm_eligible"}  # rule 5


def read(path: Path, root: Path, output_root: Path | None = None) -> dict[str, Any]:
    """Apply the decision rule to the returned plans; trains nothing, reads no test file."""

    pilot = load_pilot(path, root)
    output_root = output_root or root / pilot["execution"]["output_root"]
    seeds = [int(s) for s in pilot["design"]["seeds"]]
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    result = decide(load_plans(output_root, seeds, tuple(ARMS)))
    result["control"] = control_check(output_root, seeds, bases)
    result["contract_sha256"] = pilot["_sha256"]
    return result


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
        for arm, value in ARMS.items():
            plan = plan_path(output_root, seed, arm)
            if not plan.exists():
                continue
            for job in json.loads(plan.read_text(encoding="utf-8"))["jobs"]:
                if job["status"] != "completed":
                    continue
                config = bases[job["point_id"]]
                folder = job_dir(output_root, int(seed), arm, config, job["dataset_id"])
                settings = adjust_for(*value)(_canonical_training_config(
                    model_contract("capsprom", config, training), int(seed), folder))  # fmt: skip
                report[f"{seed}/{arm}/{job['point_id']}/{job['dataset_id']}"] = diagnose_checkpoint(
                    settings, rows[job["dataset_id"]]
                )
    return {"contract_sha256": pilot["_sha256"], "fits": report}
