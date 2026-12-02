"""Modeling pilot Q: Efficient-CapsNet arms at the G3 locks (configs/modeling_pilot_q_v1.yaml; R-332, R-333).

Six arms (Q0 to Q4, Q3m) on the three pilot datasets, seeds 42 to 44, and the five inner folds of
training contract v2. Every fold job is a G3 trial fit (`ReconFit` over the contract-v2
materialized training file, which never opens a test file) with the dataset's locked
configuration and the given seed; `ReconFit.adjust` then swaps the model of the arm and, for Q3m,
widens the primary channels. The plan is rewritten atomically after each job; completed jobs are
never rerun, and an interrupted fit resumes from its own state file. The promotion rule is the one
of pilot P (`modeling_pilot.decide`).

Pilot S (configs/modeling_pilot_s_v1.yaml; R-397, R-398) runs its arms S1, S2, and S2L through the
same driver. It does not rerun Q0: `with_anchor` adds the Q0 units of the pinned pilot Q v2 plan
before `decide`, after checking that they carry the same datasets, locks, seeds, and folds.
Pilot S v2 (configs/modeling_pilot_s_v2.yaml; R-401, R-402) runs S1g and S2g the same way, and
pilot S v3 (configs/modeling_pilot_s_v3.yaml; R-411, R-412) runs S2c.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS, check_pilot_release
from .models.capsprom import CapsPromConfig
from .models.capsprom_efficient import efficient_parameter_count, lock_parameter_count, matched_primary_channels
from .neural_training import NeuralTrainingConfig
from .recon_global import RUNNER_CONTRACT_VERSION, ReconFit, config_key, materialized_files
from .state import write_json_atomic

ARMS = ("Q0", "Q1", "Q2", "Q3", "Q4", "Q3m")
ARM_MODELS = {
    "Q0": "capsprom_basic",
    "Q1": "capsprom_effcaps_routing",
    "Q2": "capsprom_effcaps_primary",
    "Q3": "capsprom_effcaps",
    "Q4": "capsprom_effcaps_faithful",
    "Q3m": "capsprom_effcaps",
    "S1": "capsprom_effcaps_mean",
    "S2": "capsprom_effcaps_pool",
    "S2L": "capsprom_effcaps_routing_pool",
    "S1g": "capsprom_effcaps_mean_gain",
    "S2g": "capsprom_effcaps_pool_gain",
    "S2c": "capsprom_effcaps_pool_cos",
}
PILOT_ARMS = (ARMS, ("S1", "S2", "S2L"), ("S1g", "S2g"), ("S2c",))  # the arm lists a contract may name
PINS = ("g3_study_contract", "g3_lock_record", "training_contract", "precedent")
LOCK_KEYS = ("convolution_filters", "convolution_kernel", "primary_channels", "primary_dim", "primary_kernel",
             "primary_stride", "routing_iterations", "routing_gradient_mode", "learning_rate", "batch_size")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class PilotQ:
    path: Path
    sha256: str
    config: Mapping[str, Any]
    locks: Mapping[str, Mapping[str, Any]]  # dataset -> locked configuration
    output_root: Path

    @property
    def arms(self) -> tuple[str, ...]:
        return tuple(self.config["design"]["arms"])

    @property
    def tolerance(self) -> float:
        return float(self.config["parameter_matching"]["tolerance"])

    def gate(self, release_path: Path | None) -> str | None:
        if self.config["execution_gates"].get("training_enabled") is True:
            return None
        if release_path is None:
            raise ValueError("pilot Q training is blocked by the pilot config and no release was given")
        return check_pilot_release(release_path, self.sha256)


def lock_capsule(lock: Mapping[str, Any]) -> CapsPromConfig:
    keys = LOCK_KEYS[:-2]
    return CapsPromConfig(**{key: lock[key] for key in keys}, decoder_mode="disabled")


def arm_parameter_counts(lock: Mapping[str, Any], tolerance: float, arms: tuple[str, ...] = ARMS) -> dict[str, int]:
    """Trainable parameters of the lock (Q0) and of every arm on one lock, and the Q3m primary channels."""

    capsule = lock_capsule(lock)
    counts = {"Q0": lock_parameter_count(capsule)}
    counts.update({arm: efficient_parameter_count(ARM_MODELS[arm], capsule) for arm in arms if arm not in ("Q0", "Q3m")})
    if "Q3m" not in arms:
        return counts
    channels = matched_primary_channels(capsule, tolerance)
    widened = dataclasses.replace(capsule, primary_channels=channels)
    counts.update(Q3m=efficient_parameter_count("capsprom_effcaps", widened), Q3m_primary_channels=channels)
    return counts


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot contract, check its pins, and check each lock and arm size it lists."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    arms = tuple(config["design"]["arms"])
    if arms not in PILOT_ARMS:
        raise ValueError(f"pilot arms must be one of {PILOT_ARMS}")
    for arm in arms:
        if config["arms"][arm]["model_name"] != ARM_MODELS[arm]:
            raise ValueError(f"arm {arm} must use {ARM_MODELS[arm]}")
    locks = {}
    tolerance = float(config["parameter_matching"]["tolerance"])
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        counts = arm_parameter_counts(lock["config"], tolerance, arms)
        if counts["Q0"] != lock["parameters"] or counts != config["parameter_matching"]["counts"][dataset]:
            raise ValueError(f"arm sizes of {dataset} differ from the pilot contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    output_root = root / "outputs" / config_path.stem
    return PilotQ(config_path, sha256_file(config_path), config, locks, output_root)


def materialized_inputs(pilot: PilotQ, root: Path) -> dict[str, dict[str, str]]:
    """The contract-v2 training file and fold manifest of each pilot dataset, checked against the
    materialization record of the G3 study (the files the locks were searched on)."""

    from .g3_local import load_local_study

    study = load_local_study(root / pilot.config["inputs"]["g3_study_contract"], root)
    record = json.loads((root / study.contract["inherits"]["materialization_record"]).read_text(encoding="utf-8"))
    files = {}
    for dataset in pilot.locks:
        found = materialized_files(study.training_contract, root, dataset)
        expected = record["datasets"][dataset]
        if (found["train_sha256"], found["fold_manifest_sha256"]) != (
            expected["train"]["sha256"], expected["fold_manifest"]["sha256"]
        ):
            raise ValueError(f"materialized files of {dataset} differ from the materialization record")
        files[dataset] = found
    return files


def unit_key(dataset_id: str, arm: str, seed: int) -> str:
    return f"{dataset_id}--{arm}--s{seed}"


def prepare_plan(pilot: PilotQ, files: Mapping[str, Mapping[str, str]], output_dir: Path) -> dict[str, Any]:
    """Pin the contract, the locks, and each dataset's materialized files in a new plan."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in pilot.arms for seed in pilot.config["design"]["seeds"]
    ]
    plan = {"config_sha256": pilot.sha256, "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def adjust_for(arm: str, tolerance: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's."""

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if arm == "Q0":
            if config.model_name != ARM_MODELS["Q0"]:
                raise ValueError("Q0 must be the locked CapsProm")
            return config
        capsule = config.capsule
        if arm == "Q3m":
            capsule = dataclasses.replace(capsule, primary_channels=matched_primary_channels(capsule, tolerance))
        return dataclasses.replace(config, model_name=ARM_MODELS[arm], capsule=capsule)

    return adjust


def fit_config(lock: Mapping[str, Any], arm: str, seed: int) -> dict[str, Any]:
    """The `ReconFit` config of one job; arm and seed make its job folder and MLflow run unique."""

    return {**lock, "pilot_arm": arm, "pilot_seed": seed}


def make_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path, *,
             release_sha256: str | None = None, device: str | None = None,
             adjust: Callable[[NeuralTrainingConfig], NeuralTrainingConfig] | None = None) -> ReconFit:
    dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    rules = _load(root / pilot.config["inputs"]["g3_study_contract"])["training"]
    tags = {
        "capsprom.pilot_config_sha256": pilot.sha256,
        "capsprom.g3_lock_record_sha256": pilot.config["inputs"]["g3_lock_record_sha256"],
        "capsprom.pilot_arm": unit["arm"],
        **({"capsprom.release_sha256": release_sha256} if release_sha256 else {}),
    }
    return ReconFit(
        model="capsprom",
        root=root,
        output_dir=output_dir / "units" / unit["key"],
        datasets={unit["dataset_id"]: dataset["files"]},
        training={
            "runner_contract_version": RUNNER_CONTRACT_VERSION,
            "device": device or str(pilot.config["design"]["host"]["device"]),
            "maximum_epochs": int(rules["maximum_epochs"]),
            "patience": int(rules["patience"]),
        },
        seed=int(unit["seed"]),
        tracking_uri=f"sqlite:///{(output_dir / 'mlflow.db').as_posix()}",
        experiment_name=str(pilot.config["contract"]["name"]),
        tags=tags,
        adjust=adjust or adjust_for(unit["arm"], pilot.tolerance),  # a pilot without parameter matching passes its own
    )


def run_unit(pilot: PilotQ, root: Path, output_dir: Path, key: str, *, release_path: Path | None = None,
             fit_factory: Callable[..., Any] = make_fit, device: str | None = None) -> dict[str, Any]:
    """Run the pending fold jobs of one (dataset, arm, seed) unit."""

    release_sha256 = pilot.gate(release_path)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    unit = next(item for item in plan["units"] if item["key"] == key)
    dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    if dataset["lock"] != dict(pilot.locks[unit["dataset_id"]]):
        raise ValueError("the plan's lock differs from the pilot contract")
    fit = fit_factory(pilot, root, plan, unit, output_dir, release_sha256=release_sha256, device=device)
    config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
    for fold in FOLDS:
        name = f"fold{fold}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        fit(config, unit["dataset_id"], fold)
        job_dir = fit.output_dir / "jobs" / config_key(config) / unit["dataset_id"] / f"fold-{fold}"
        result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
        unit["jobs"][name].update({
            "status": "completed", "best_epoch": result["best_epoch"],
            "best_validation_mcc": result["best_validation_mcc"], "epochs_completed": result["epochs_completed"],
            "mlflow_run_id": result.get("mlflow_run_id"),
        })  # fmt: skip
        write_json_atomic(plan_path, plan)
    return unit


def run_queue(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None = None,
              limit: int | None = None, fit_factory: Callable[..., Any] = make_fit,
              device: str | None = None) -> list[str]:
    """Run pending units dataset by dataset, in plan order."""

    pilot.gate(release_path)
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    pending = [u["key"] for u in plan["units"] if any(job["status"] != "completed" for job in u["jobs"].values())]
    for key in pending[:limit]:
        run_unit(pilot, root, output_dir, key, release_path=release_path, fit_factory=fit_factory, device=device)
    return pending[:limit]


def with_anchor(plan: Mapping[str, Any], pilot: PilotQ, root: Path) -> dict[str, Any]:
    """The plan with the Q0 units of the anchor plan the contract pins (pilot S); unchanged without one."""

    anchor = pilot.config.get("anchor")
    if anchor is None:
        return dict(plan)
    path = root / anchor["plan_state"]
    if sha256_file(path) != anchor["plan_state_sha256"]:
        raise ValueError("anchor plan hash differs from the pilot contract")
    source = json.loads(path.read_text(encoding="utf-8"))
    def same(p: Mapping[str, Any]) -> list[tuple[Any, ...]]:
        return [(d["dataset_id"], d["lock"], d["files"]) for d in p["datasets"]]

    if same(source) != same(plan):
        raise ValueError("anchor plan datasets, locks, or training files differ from the pilot plan")
    seeds = set(pilot.config["design"]["seeds"])
    units = [u for u in source["units"] if u["arm"] == anchor["arm"] and u["seed"] in seeds]
    if len(units) != len(plan["datasets"]) * len(seeds) or any(
        set(u["jobs"]) != {f"fold{k}" for k in FOLDS} or any(j["status"] != "completed" for j in u["jobs"].values())
        for u in units
    ):
        raise ValueError("anchor plan lacks a completed unit for some dataset and seed")
    return {**plan, "units": [*units, *plan["units"]]}
