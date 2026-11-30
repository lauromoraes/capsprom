"""Modeling pilot R: RC-equivariant CapsProm arms at the G3 locks (configs/modeling_pilot_r_v1.yaml; R-338, R-340).

Five arms (R0 to R4) on the three pilot datasets, seeds 42 to 44, and the five inner folds of
training contract v2. A fold job is a G3 trial fit through the pilot Q machinery (`ReconFit`
over the contract-v2 materialized training file, which never opens a test file); the arm's
`adjust` swaps the model and, for the RC arms, rounds an odd `primary_channels` up and, for R3,
doubles `convolution_filters`. The plan, the queue, and the promotion rule are those of pilot Q
(`modeling_pilot_q.run_unit`, `modeling_pilot.decide`).

`rc_diagnostic` trains nothing: for R0 and R2 it scores each validation row of each completed
fold, from the fold's best checkpoint, as given and as its RC.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PINS, PilotQ, _load, lock_capsule, make_fit, unit_key
from .models.capsprom import CapsProm
from .models.capsprom_rc import CapsPromRC, CapsPromRCConfig
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit, config_key
from .state import write_json_atomic

ARMS = ("R0", "R1", "R2", "R3", "R4")
ARM_MODELS = {
    "R0": "capsprom_basic",
    "R1": "capsprom_basic_rcaug",
    "R2": "capsprom_rc",
    "R3": "capsprom_rc",
    "R4": "capsprom_rc_invariant",
}
DIAGNOSTIC_ARMS = ("R0", "R2")


def _count(module) -> int:
    return sum(p.numel() for p in module.parameters() if p.requires_grad)


def arm_capsule(capsule, arm: str):
    """The capsule config of an arm from the lock's."""

    if arm in ("R0", "R1"):
        return capsule
    capsule = dataclasses.replace(capsule, primary_channels=capsule.primary_channels + capsule.primary_channels % 2)
    if arm == "R3":
        capsule = dataclasses.replace(capsule, convolution_filters=2 * capsule.convolution_filters)
    return capsule


def arm_parameter_counts(lock: Mapping[str, Any]) -> dict[str, int]:
    capsule = lock_capsule(lock)
    counts = {arm: _count(CapsProm(capsule)) for arm in ("R0", "R1")}
    for arm, head in (("R2", "oriented"), ("R3", "oriented"), ("R4", "invariant")):
        fields = dataclasses.asdict(arm_capsule(capsule, arm))
        counts[arm] = _count(CapsPromRC(CapsPromRCConfig(**fields, head=head)))
    return counts


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot R contract, check its pins, its arms, and each lock and arm size it lists."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if config["design"]["arms"] != list(ARMS):
        raise ValueError(f"pilot R arms must be {ARMS}")
    for arm in ARMS:
        if config["arms"][arm]["model_name"] != ARM_MODELS[arm]:
            raise ValueError(f"arm {arm} must use {ARM_MODELS[arm]}")
    locks = {}
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        counts = arm_parameter_counts(lock["config"])
        if counts["R0"] != lock["parameters"] or counts != config["parameter_matching"]["counts"][dataset]:
            raise ValueError(f"arm sizes of {dataset} differ from the pilot contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def prepare_plan(pilot: PilotQ, files: Mapping[str, Mapping[str, str]], output_dir: Path) -> dict[str, Any]:
    """Pin the contract, the locks, and each dataset's materialized files in a new plan."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in ARMS for seed in pilot.config["design"]["seeds"]
    ]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def adjust_for(arm: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's."""

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != ARM_MODELS["R0"]:
            raise ValueError("every pilot R arm starts from the locked CapsProm")
        if arm == "R0":
            return config
        return dataclasses.replace(config, model_name=ARM_MODELS[arm], capsule=arm_capsule(config.capsule, arm))

    return adjust


def make_rc_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                **options: Any) -> ReconFit:  # fmt: skip
    """The pilot Q fit of a unit with the adjust of its pilot R arm."""

    fit = make_fit(pilot, root, plan, unit, output_dir, **options)
    return dataclasses.replace(fit, adjust=adjust_for(unit["arm"]))


def _fold_rows(fit: ReconFit, dataset: str, fold: int) -> tuple[list[str], list[int]]:
    """The validation rows of one inner fold, read as `ReconFit` reads them."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset

    files = fit.datasets[dataset]
    train_path, manifest_path = fit.root / files["train_path"], fit.root / files["fold_manifest"]
    if sha256_file(train_path) != files["train_sha256"] or sha256_file(manifest_path) != files["fold_manifest_sha256"]:
        raise ValueError(f"materialized files of {dataset} changed")
    data_config = DataConfig(
        train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
        max_test_samples=None, random_seed=fit.seed,
    )  # fmt: skip
    split = read_dataset(train_path, data_config, max_samples=None)
    assignments = _read_fold_assignments(manifest_path)
    rows = [(x, y) for x, y, row in zip(split.sequences, split.labels, split.row_ids) if assignments[row] == fold]
    return [x for x, _ in rows], [int(y) for _, y in rows]


def rc_diagnostic(pilot: PilotQ, root: Path, output_dir: Path, *, fit_factory: Callable[..., Any] = make_rc_fit,
                  device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed (dataset, arm, seed) unit of R0 and R2: mean |score(x) - score(RC(x))| and the
    mean signed difference by class, over the validation rows of the five folds."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .models.capsprom import binary_capsule_predictions
    from .models.capsprom_rc import reverse_complement_one_hot
    from .neural_training import build_neural_model, encode_one_hot
    from .recon_global import model_contract

    from .modeling_pilot_q import fit_config

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    report: dict[str, Any] = {}
    for unit in plan["units"]:
        if unit["arm"] not in DIAGNOSTIC_ARMS or any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        gaps, by_class = [], {0: [], 1: []}
        for fold in FOLDS:
            job_dir = fit.output_dir / "jobs" / config_key(config) / unit["dataset_id"] / f"fold-{fold}"
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training),
                                                             fit.seed, job_dir))  # fmt: skip
            model = build_neural_model(settings)
            model.load_state_dict(torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"])
            model.eval()
            sequences, labels = _fold_rows(fit, unit["dataset_id"], fold)
            features = encode_one_hot(sequences, 81)
            with torch.no_grad():
                forward, _ = binary_capsule_predictions(model(features).scores)
                reverse, _ = binary_capsule_predictions(model(reverse_complement_one_hot(features)).scores)
            for f, r, y in zip(forward.tolist(), reverse.tolist(), labels):
                gaps.append(abs(f - r))
                by_class[y].append(f - r)
        report[unit["key"]] = {
            "rows": len(gaps), "mean_absolute_gap": statistics.fmean(gaps),
            "mean_difference_negatives": statistics.fmean(by_class[0]) if by_class[0] else None,
            "mean_difference_positives": statistics.fmean(by_class[1]) if by_class[1] else None,
        }  # fmt: skip
    return report
