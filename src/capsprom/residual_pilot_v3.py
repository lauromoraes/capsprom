"""bn_branch rate pilot (residual pilot v3): bn_branch at B = 1 and 2 at the E15 rate with F1
and F3, paired with reused anchors (configs/capsprom_global_recon_residual_pilot_v3.yaml; R-811).

It reuses the residual pilot v2 code: the shared loop (`weight_decay_pilot.run_arms`), the job
folders, the block adjust, and the capsule diagnostics. `run` first retrains one stored fit of
the dropout pilot `none` arm from scratch (the equivalence check) and stops unless it matches;
then the two new arms. `read` applies the decision rule against b0 at twice the rate (residual
pilot v2), with the anchors read from the returned snapshots. The training contract and
materialization record come from the pinned v2 contract, which pins them by hash.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from . import residual_pilot_v2 as v2
from .data.loading import sha256_file
from .dropout_pilot import curve_facts
from .neural_training import NeuralTrainingConfig
from .weight_decay_pilot import COLLAPSE_MCC, load_plans, plan_path, readout, run_arms

FLOOR = 0.05  # patience_floor_mcc (F3, R-756)
ARMS = {"bn_branch-b1-e15": 1, "bn_branch-b2-e15": 2}  # stem_residual_blocks of bn_branch
ANCHORS = {  # contract name: (source, arm in its source)
    "b0-2x": ("precedent", "b0"),
    "b0-e15": ("dropout_pilot", "none"),
    "bn_branch-b1-2x": ("precedent", "bn_branch-b1"),
    "bn_branch-b2-2x": ("precedent", "bn_branch-b2"),
}
COMPARATOR, MARGIN = "b0-2x", -0.01
PINS = ("proposal", "precedent", "dropout_pilot")
# The equivalence check: dropout pilot, arm none, seed 42, s47, P. putida (fewest epochs, 18).
CHECK_SEED, CHECK_BASE = 42, "s47"
CHECK_DATASET = "ipro-mp-15-pseudomonas-putida-kt2440.recon-genomic-v3"
CHECK_BEST_EPOCH, CHECK_BEST_MCC, CHECK_TOLERANCE = 3, 0.3445211754706066, 1e-12
# Where the returned anchors live, relative to the repository root.
ANCHOR_ROOTS = {
    "precedent": Path("outputs/remote_snapshots/capsprom_global_recon_residual_pilot_v2/outputs/"
                      "capsprom_global_recon_residual_pilot_v2"),
    "dropout_pilot": Path("outputs/remote_snapshots/capsprom_dropout_pilot_v1"),
}  # fmt: skip


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """Load the contract, check its pins and arms, and take the training contract from v2."""

    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in PINS:  # the readouts live under outputs/ and are not on the host
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    arms = {name: arm["stem_residual_blocks"] for name, arm in pilot["arms"].items()}
    if arms != ARMS or any(
        (arm["stem_residual_variant"], arm["patience_floor_mcc"]) != ("bn_branch", FLOOR)
        for arm in pilot["arms"].values()
    ):
        raise ValueError(f"residual pilot v3 arms must be bn_branch at {ARMS} with F3 at {FLOOR}")
    if set(pilot["anchors"]) < set(ANCHORS):
        raise ValueError(f"residual pilot v3 anchors must include {sorted(ANCHORS)}")
    for base in pilot["base_configurations"]:
        if base.get("vote_scaling") != "inverse_sqrt" or base.get("stem_residual_blocks") != 0:
            raise ValueError("every base configuration carries F1 and no block")
    precedent = v2.load_pilot(root / inputs["precedent"], root)  # checks the training contract pins
    pilot["_sha256"] = sha256_file(path)
    pilot["_training"] = precedent["_training"]
    return pilot


def adjust_for(
    blocks: int, floor: float | None
) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    block = v2.adjust_for(blocks, "bn_branch" if blocks else "post_add")
    return lambda config: dataclasses.replace(block(config), patience_floor_mcc=floor)


def check_pilot(pilot: Mapping[str, Any]) -> dict[str, Any]:
    """The contract narrowed to the equivalence-check fit, in its own output folder."""

    return {
        **pilot,
        "design": {**pilot["design"], "seeds": [CHECK_SEED],
                   "datasets": [d for d in pilot["design"]["datasets"] if d["dataset_id"] == CHECK_DATASET]},
        "base_configurations": [b for b in pilot["base_configurations"] if b["id"] == CHECK_BASE],
        "execution": {**pilot["execution"], "output_root": f"{pilot['execution']['output_root']}/equivalence"},
    }  # fmt: skip


def equivalence_result(output_root: Path, pilot: Mapping[str, Any]) -> dict[str, Any] | None:
    """The check fit against the stored dropout pilot state, or None while it has not ended."""

    plan = plan_path(output_root / "equivalence", CHECK_SEED, "none")
    if not plan.exists():
        return None
    job = json.loads(plan.read_text(encoding="utf-8"))["jobs"][0]
    if job["status"] not in {"completed", "failed"}:
        return None
    base = next(b for b in pilot["base_configurations"] if b["id"] == CHECK_BASE)
    state = {}
    if job["status"] == "completed":
        folder = v2.job_dir(output_root / "equivalence", CHECK_SEED, "none", base, CHECK_DATASET)
        state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    epoch, mcc = state.get("best_epoch"), state.get("best_validation_mcc")
    return {
        "best_epoch": epoch,
        "best_validation_mcc": mcc,
        "expected": [CHECK_BEST_EPOCH, CHECK_BEST_MCC],
        "passes": epoch == CHECK_BEST_EPOCH
        and mcc is not None
        and abs(mcc - CHECK_BEST_MCC) <= CHECK_TOLERANCE,
    }


def run(
    path: Path,
    root: Path,
    *,
    release_path: Path | None,
    device: str = "cuda",
    max_fits: int | None = None,
    run_arms: Callable[..., Path] = run_arms,
    output_root: Path | None = None,
) -> dict[str, Any]:
    """The equivalence check, then, only if it passes, the two new arms (max_fits counts these)."""

    pilot = load_pilot(path, root)
    if output_root is not None:  # an absolute path wins over root / output_root
        pilot["execution"]["output_root"] = str(output_root)
    output_root = root / pilot["execution"]["output_root"]
    if equivalence_result(output_root, pilot) is None:
        run_arms(
            check_pilot(pilot),
            root,
            {"none": adjust_for(0, None)},
            release_path=release_path,
            device=device,
        )
    check = equivalence_result(output_root, pilot)
    if check is None or not check["passes"]:
        return {"output_root": str(output_root), "stage": "equivalence", "equivalence": check}
    adjusts = {arm: adjust_for(blocks, FLOOR) for arm, blocks in ARMS.items()}
    run_arms(pilot, root, adjusts, release_path=release_path, device=device, max_fits=max_fits)
    return {"output_root": str(output_root), "stage": "arms", "equivalence": check}


def _states(output_root: Path, plan: Mapping[str, Any], seed: int, arm: str,
            bases: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:  # fmt: skip
    return [
        json.loads((v2.job_dir(output_root, seed, arm, bases[j["point_id"]], j["dataset_id"]) / "state.json")
                   .read_text(encoding="utf-8"))
        for j in plan["jobs"] if j["status"] == "completed"
    ]  # fmt: skip


def f3_acted(history: list[Mapping[str, Any]]) -> bool:
    """True if the best validation MCC was still below FLOOR after the patience window (15 epochs)."""

    best = float("-inf")
    for entry in history:
        best = max(best, float(entry["validation_mcc"]))
        if int(entry["epoch"]) > 15 and best < FLOOR:
            return True
    return False


def decide(
    plans: Mapping[tuple[int, str], Mapping[str, Any]], equivalence: Mapping[str, Any] | None
) -> dict[str, Any]:
    """The contract's decision rule over the plans keyed by (seed, name), anchors included."""

    anchors_low = [
        (seed, name, job["point_id"], job["dataset_id"], job["best_validation_mcc"])
        for (seed, name), plan in plans.items() if name in ANCHORS
        for job in plan["jobs"]
        if job["status"] != "completed" or job["best_validation_mcc"] < COLLAPSE_MCC
    ]  # fmt: skip
    if equivalence is None or not equivalence["passes"] or anchors_low:  # rule 4
        return {
            "decision": "owner_told_no_rule_applied",
            "equivalence": equivalence,
            "anchors_low": anchors_low,
        }
    paired = readout(plans, arms=tuple(ARMS), control=COMPARATOR)
    one, two = paired["arms"]["bn_branch-b1-e15"], paired["arms"]["bn_branch-b2-e15"]
    median = two["median_difference"]
    eligible = (
        one["eligible"] and two["eligible"] and median is not None and median >= MARGIN
    )  # rule 2
    return {
        "decision": "owner_decides_bn_branch_eligible"
        if eligible
        else "b0_stays_residual_axis_closes",  # rule 3
        "eligible": eligible,
        "median_b2": median,
        "median_b1": one["median_difference"],  # descriptive only
        "collapses": one["collapses"] + two["collapses"],
        "failed_fits": one["failed_fits"] + two["failed_fits"],
        "noise_floor": paired["noise_floor"],  # the v2 b0 floor (0.0118), from the same plans
        "paired": paired,
        "equivalence": equivalence,
    }


def describe(plans: Mapping[tuple[int, str], Mapping[str, Any]]) -> dict[str, Any]:
    """Descriptive contrasts, never part of the rule: the block at one rate, the rate on the block."""

    return {
        "against_b0_e15": readout(plans, arms=tuple(ARMS), control="b0-e15"),
        **{f"rate_effect_b{b}": readout(plans, arms=(f"bn_branch-b{b}-e15",), control=f"bn_branch-b{b}-2x")
           for b in (1, 2)},
    }  # fmt: skip


def read(path: Path, root: Path, output_root: Path | None = None,
         anchor_roots: Mapping[str, Path] | None = None) -> dict[str, Any]:  # fmt: skip
    """Apply the decision rule to the returned plans and anchors; trains nothing, reads no test file."""

    pilot = load_pilot(path, root)
    output_root = output_root or root / pilot["execution"]["output_root"]
    anchor_roots = anchor_roots or {k: root / v for k, v in ANCHOR_ROOTS.items()}
    seeds = [int(s) for s in pilot["design"]["seeds"]]
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    bases_2x = {b["id"]: b for b in yaml.safe_load(
        (root / pilot["inputs"]["precedent"]).read_text(encoding="utf-8"))["base_configurations"]}  # fmt: skip
    plans = dict(load_plans(output_root, seeds, tuple(ARMS)))
    roots = {name: output_root for name in ARMS}
    for name, (source, arm) in ANCHORS.items():
        for seed in seeds:
            plans[(seed, name)] = json.loads(
                plan_path(anchor_roots[source], seed, arm).read_text(encoding="utf-8")
            )
        roots[name] = anchor_roots[source]
    curves: dict[str, Any] = {}
    for name in roots:
        source_arm = ANCHORS[name][1] if name in ANCHORS else name
        source_bases = bases_2x if ANCHORS.get(name, ("",))[0] == "precedent" else bases
        states = [
            s
            for seed in seeds
            for s in _states(roots[name], plans[(seed, name)], seed, source_arm, source_bases)
        ]
        curves[name] = {
            "late_starts": sum(curve_facts(s["history"])["late_start"] for s in states),
            "f3_acted": sum(f3_acted(s["history"]) for s in states),
            "best_epochs": sorted(int(s["best_epoch"]) for s in states),
            "fits": len(states),
        }
    result = decide(plans, equivalence_result(output_root, pilot))
    if "paired" in result:
        result["descriptive"] = describe(plans)
    result["curves"] = curves
    result["contract_sha256"] = pilot["_sha256"]
    return result


def diagnose(path: Path, root: Path, output_root: Path | None = None) -> dict[str, Any]:
    """Capsule diagnostics of every completed new fit's best checkpoint, on CPU; trains nothing."""

    from .canonical_neural import _canonical_training_config
    from .recon_global import RUNNER_CONTRACT_VERSION, materialized_files, model_contract

    pilot = load_pilot(path, root)
    output_root = output_root or root / pilot["execution"]["output_root"]
    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    bases = {base["id"]: base for base in pilot["base_configurations"]}
    rows = {
        d["dataset_id"]: v2.validation_rows(
            root, materialized_files(pilot["_training"], root, d["dataset_id"])
        )
        for d in pilot["design"]["datasets"]
    }
    report: dict[str, Any] = {}
    for seed in pilot["design"]["seeds"]:
        for arm, blocks in ARMS.items():
            plan = plan_path(output_root, seed, arm)
            if not plan.exists():
                continue
            for job in json.loads(plan.read_text(encoding="utf-8"))["jobs"]:
                if job["status"] != "completed":
                    continue
                config = bases[job["point_id"]]
                folder = v2.job_dir(output_root, int(seed), arm, config, job["dataset_id"])
                settings = adjust_for(blocks, FLOOR)(_canonical_training_config(
                    model_contract("capsprom", config, training), int(seed), folder))  # fmt: skip
                report[f"{seed}/{arm}/{job['point_id']}/{job['dataset_id']}"] = (
                    v2.diagnose_checkpoint(settings, rows[job["dataset_id"]])
                )
    return {"contract_sha256": pilot["_sha256"], "fits": report}
