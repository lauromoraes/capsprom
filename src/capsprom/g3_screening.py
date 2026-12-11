"""Exploratory screening of the G3 CapsProm search space (logs R-151 to R-153).

Each job trains one listed configuration on inner folds 1 to 4 of one dataset and scores
it on fold 0. Only materialized training files are read; test files are never opened.
The plan is resumable: it is rewritten atomically after each job, and completed or
failed jobs are not rerun.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import yaml

from .canonical_neural import (
    _canonical_training_config,
    _exclusive_file_lock,
    _get_or_create_experiment,
    _get_or_create_mlflow_run,
    _read_fold_assignments,
)
from .config import DataConfig
from .data.common_training import materialized_dataset_id
from .data.loading import read_dataset, sha256_file
from .neural_training import run_training_with_validation
from .state import write_json_atomic
from .tracking import log_history, log_run_environment

ARCHITECTURE_AXES = (
    "convolution_filters",
    "convolution_kernel",
    "primary_channels",
    "primary_dim",
    "primary_kernel",
    "primary_stride",
    "routing_iterations",
    "routing_gradient_mode",
)


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def resolved_config(config_path: Path, root: Path) -> dict[str, Any]:
    """Load a screening config and resolve `sample.same_as: screening_v1` (R-246).

    Screening v2 declares its sample identical to screening v1 instead of restating the
    fixed axes. They are read from the pinned v1 config after its hash is checked; the
    v2 file itself is never rewritten.
    """

    config = _load(config_path)
    sample = config["sample"]
    if "fixed_axes" not in sample and sample.get("same_as") == "screening_v1":
        inherits = config["inherits"]
        v1_path = root / inherits["screening_v1"]
        if sha256_file(v1_path) != inherits["screening_v1_sha256"]:
            raise ValueError("screening v1 hash differs from the pin of the inheriting config")
        sample["fixed_axes"] = _load(v1_path)["sample"]["fixed_axes"]
    return config


def job_key(point_id: str, dataset_id: str) -> str:
    return f"{point_id}--{dataset_id}"


def point_contract(config: Mapping[str, Any], point: Mapping[str, Any]) -> dict[str, Any]:
    """Build the contract-shaped mapping that `_canonical_training_config` reads."""

    training = config["training"]
    sample = config["sample"]
    return {
        "model": {
            "name": "capsprom_basic",
            "input": {"sequence_length": 81, "channels": 4},
            "architecture": {
                **{axis: point[axis] for axis in ARCHITECTURE_AXES},
                "output_capsules": sample["fixed_axes"]["output_capsules"],
                "output_dim": sample["fixed_axes"]["output_dim"],
                "routing_mode": sample["fixed_axes"]["routing_mode"],
                "decoder_mode": sample["fixed_axes"]["decoder_mode"],
            },
        },
        "training": {
            "runner_contract_version": training["runner_contract_version"],
            "device": training["device"],
            "batch_size": point["batch_size"],
            "learning_rate": point["learning_rate"],
            "learning_rate_schedule": training["learning_rate_schedule"],
            "maximum_epochs": training["maximum_epochs"],
            "patience": training["patience"],
            "reconstruction_weight": sample["fixed_axes"]["reconstruction_weight"],
        },
    }


def screened_entries(
    config: Mapping[str, Any], contract: Mapping[str, Any]
) -> list[Mapping[str, Any]]:
    """Return the contract entries this screening covers, in contract order.

    Without `data.datasets_pinned` the screening covers every dataset of the contract
    (screening v1). With it, only the named datasets, and each pin must carry the
    contract's records hash.
    """

    entries = list(contract["data"]["established"]["datasets"])
    pinned = config["data"].get("datasets_pinned")
    if pinned is None:
        return entries
    by_id = {entry["dataset_id"]: entry for entry in entries}
    for item in pinned:
        entry = by_id.get(item["dataset_id"])
        if entry is None:
            raise ValueError(f"{item['dataset_id']} is not in the training contract")
        if entry["records_sha256"] != item["records_sha256"]:
            raise ValueError(f"records hash of {item['dataset_id']} differs from the training contract")
    names = {item["dataset_id"] for item in pinned}
    return [entry for entry in entries if entry["dataset_id"] in names]


def prepare_screening_plan(config_path: Path, root: Path, output_dir: Path) -> dict[str, Any]:
    """Pin the config, training contract, and materialized training files in a plan."""

    config = _load(config_path)
    contract_path = root / config["inherits"]["training_contract"]
    if sha256_file(contract_path) != config["inherits"]["training_contract_sha256"]:
        raise ValueError("training contract hash differs from the screening config")
    contract = _load(contract_path)
    materialized_root = root / contract["data"]["proposed"]["materialized_root"]
    datasets = []
    for entry in screened_entries(config, contract):
        dataset_id = materialized_dataset_id(contract, entry)
        folder = materialized_root / dataset_id
        train = sorted(folder.glob(f"{dataset_id}-p-*-train.csv"))
        if len(train) != 1:
            raise ValueError(f"expected one materialized training file in {folder}")
        folds = folder / f"{dataset_id}.folds.csv"
        datasets.append(
            {
                "dataset_id": dataset_id,
                "train_path": train[0].relative_to(root).as_posix(),
                "train_sha256": sha256_file(train[0]),
                "fold_manifest": folds.relative_to(root).as_posix(),
                "fold_manifest_sha256": sha256_file(folds),
            }
        )
    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a screening plan is never rebuilt")
    plan = {
        "config_sha256": sha256_file(config_path),
        "training_contract_sha256": config["inherits"]["training_contract_sha256"],
        "datasets": datasets,
        "jobs": [
            {"point_id": point["id"], "dataset_id": item["dataset_id"], "status": "pending"}
            for point in config["configurations"]
            for item in datasets
        ],
        "completed_jobs": 0,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def check_screening_release(release_path: Path, config_sha256: str) -> str:
    """Return the release hash if it opens this screening and nothing else."""

    release = _load(release_path)
    if release["scope"].get("screening_config_sha256") != config_sha256:
        raise ValueError("screening release targets a different screening config")
    gates = release["execution_gates"]
    if gates.get("screening_enabled") is not True:
        raise ValueError("screening release does not open the screening gate")
    if any(open_ for name, open_ in gates.items() if name != "screening_enabled"):
        raise ValueError("screening release opens another gate")
    return sha256_file(release_path)


def _update_job(plan_path: Path, key: str, updates: Mapping[str, Any]) -> dict[str, Any]:
    with _exclusive_file_lock(plan_path.with_suffix(".lock")):
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        job = next(item for item in plan["jobs"] if job_key(item["point_id"], item["dataset_id"]) == key)
        job.update(updates)
        plan["completed_jobs"] = sum(item["status"] == "completed" for item in plan["jobs"])
        write_json_atomic(plan_path, plan)
        return dict(job)


def run_screening_job(
    config_path: Path,
    root: Path,
    output_dir: Path,
    point_id: str,
    dataset_id: str,
    *,
    release_path: Path | None = None,
) -> dict[str, Any]:
    """Train one configuration on folds 1 to 4 of one dataset and score it on fold 0."""

    import mlflow
    from mlflow import MlflowClient

    config = resolved_config(config_path, root)
    config_sha256 = sha256_file(config_path)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != config_sha256:
        raise ValueError("screening plan and config hashes differ")
    release_sha256 = None
    if config["execution_gates"].get("screening_enabled") is not True:
        if release_path is None:
            raise ValueError("screening is blocked by the screening config")
        release_sha256 = check_screening_release(release_path, config_sha256)
    key = job_key(point_id, dataset_id)
    job = next(item for item in plan["jobs"] if job_key(item["point_id"], item["dataset_id"]) == key)
    if job["status"] in {"completed", "failed"}:
        return dict(job)
    point = next(item for item in config["configurations"] if item["id"] == point_id)
    dataset = next(item for item in plan["datasets"] if item["dataset_id"] == dataset_id)
    train_path = root / dataset["train_path"]
    manifest_path = root / dataset["fold_manifest"]
    if sha256_file(train_path) != dataset["train_sha256"]:
        raise ValueError("materialized training file hash changed")
    if sha256_file(manifest_path) != dataset["fold_manifest_sha256"]:
        raise ValueError("fold manifest hash changed")

    with _exclusive_file_lock(output_dir / ".locks" / f"{key}.lock", blocking=False):
        tracking = config["execution"]
        mlflow.set_tracking_uri(str(tracking["tracking_uri"]))
        client = MlflowClient()
        experiment_id = _get_or_create_experiment(client, str(tracking["experiment_name"]), None)
        with _exclusive_file_lock(output_dir / ".locks" / "mlflow-identity.lock"):
            parent = _get_or_create_mlflow_run(
                client,
                experiment_id,
                run_name=f"{tracking['experiment_name']}-parent",
                identity_tag="capsprom.screening_config_sha256",
                identity_value=config_sha256,
                extra_tags={"capsprom.run_role": "parent"},
            )
            run_id = _get_or_create_mlflow_run(
                client,
                experiment_id,
                run_name=key,
                identity_tag="capsprom.job_key",
                identity_value=key,
                extra_tags={"capsprom.run_role": "screening", "mlflow.parentRunId": parent},
            )
        log_run_environment(client, run_id, str(config["training"]["device"]))
        _update_job(plan_path, key, {"status": "running", "run_id": run_id})

        data_config = DataConfig(
            train_csv=train_path,
            test_csv=train_path,
            sequence_column="sequence",
            label_column="label",
            sequence_length=81,
            alphabet=("A", "C", "G", "T"),
            max_train_samples=None,
            max_test_samples=None,
            random_seed=42,
        )
        split = read_dataset(train_path, data_config, max_samples=None)
        assignments = _read_fold_assignments(manifest_path)
        validation_fold = int(config["data"]["validation_fold"])
        training_folds = {int(fold) for fold in config["data"]["training_folds"]}
        if set(assignments.values()) != training_folds | {validation_fold}:
            raise ValueError("fold manifest does not match the screening folds")
        held_out = [assignments[row_id] == validation_fold for row_id in split.row_ids]
        train_x = [x for x, out in zip(split.sequences, held_out) if not out]
        train_y = [y for y, out in zip(split.labels, held_out) if not out]
        valid_x = [x for x, out in zip(split.sequences, held_out) if out]
        valid_y = [y for y, out in zip(split.labels, held_out) if out]
        job_dir = output_dir / "jobs" / point_id / dataset_id
        training_config = _canonical_training_config(
            point_contract(config, point), int(config["training"]["seed"]), job_dir
        )
        try:
            result = run_training_with_validation(
                train_x,
                train_y,
                valid_x,
                valid_y,
                training_config,
                dataset["fold_manifest_sha256"],
                validation_fold,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            client.set_tag(run_id, "capsprom.failure", error)
            client.set_terminated(run_id, status="FAILED")
            return _update_job(plan_path, key, {"status": "failed", "error": error})
        params = {
            "point_id": point_id,
            "dataset_id": dataset_id,
            "config_sha256": config_sha256,
            "train_sha256": dataset["train_sha256"],
            "fold_manifest_sha256": dataset["fold_manifest_sha256"],
            **{axis: point[axis] for axis in (*ARCHITECTURE_AXES, "learning_rate", "batch_size")},
            **({"release_sha256": release_sha256} if release_sha256 else {}),
        }
        for name, value in params.items():
            client.log_param(run_id, name, value)
        client.log_metric(run_id, "best_validation_mcc", result.best_validation_mcc)
        client.log_metric(run_id, "best_epoch", float(result.best_epoch))
        client.log_metric(run_id, "epochs_completed", float(result.epochs_completed))
        log_history(client, run_id, training_config.state_path)
        client.set_terminated(run_id, status="FINISHED")
        return _update_job(
            plan_path,
            key,
            {
                "status": "completed",
                "best_validation_mcc": result.best_validation_mcc,
                "best_epoch": result.best_epoch,
                "epochs_completed": result.epochs_completed,
                "error": None,
            },
        )


def run_screening_queue(
    config_path: Path,
    root: Path,
    output_dir: Path,
    *,
    release_path: Path | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Run pending jobs in plan order, configuration by configuration."""

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    pending = [item for item in plan["jobs"] if item["status"] in {"pending", "running"}]
    results = []
    for item in pending[:limit]:
        results.append(
            run_screening_job(
                config_path,
                root,
                output_dir,
                item["point_id"],
                item["dataset_id"],
                release_path=release_path,
            )
        )
    return results
