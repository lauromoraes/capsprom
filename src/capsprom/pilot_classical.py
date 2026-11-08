"""Group-aware classical references of the CNNProm E. coli pilot.

Every fit reads training rows and the inherited fold column only. Test files
are never opened here; `pilot_inference` scores them behind its own gate.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping

import yaml

from .canonical_neural import (
    _check_inherited_folds,
    _exclusive_file_lock,
    _get_or_create_experiment,
    _get_or_create_mlflow_run,
    _mapping,
    _parent_tags,
    _read_fold_assignments,
)
from .config import DataConfig
from .data.loading import DatasetSplit, read_dataset, sha256_file
from .evaluation import calculate_metrics
from .features import build_feature_set, feature_spec_from_mapping
from .models.classical import build_model
from .runner import encode_sequences_batched, write_predictions
from .state import write_json_atomic
from .tracking import log_run_environment

_STAGES = {"inner_fold": "inner_folds_enabled", "final_fit": "final_fits_enabled"}


def open_gate(
    raw: Mapping[str, Any], contract_sha256: str, gate: str, release_path: Path | None
) -> str | None:
    """Pass only if the contract or a release for this exact contract opens this gate alone."""

    if _mapping(raw, "execution_gates").get(gate) is True:
        return None
    if release_path is None:
        raise ValueError(f"{gate} is closed by the versioned contract")
    release = yaml.safe_load(release_path.read_text(encoding="utf-8"))
    if _mapping(release, "scope").get("execution_contract_sha256") != contract_sha256:
        raise ValueError("release targets a different execution contract")
    gates = _mapping(release, "execution_gates")
    if gates.get(gate) is not True:
        raise ValueError(f"release does not open {gate}")
    if any(is_open for name, is_open in gates.items() if name != gate):
        raise ValueError(f"release opens a gate outside {gate}")
    return sha256_file(release_path)


def prepare_classical_plan(config_path: Path, output_dir: Path) -> dict[str, Any]:
    """Write the training-only plan; only training files and fold manifests are read."""

    config_path = config_path.resolve()
    output_dir = output_dir.resolve()
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    protocol_sha256 = sha256_file(config_path)
    state_path = output_dir / "plan_state.json"
    if state_path.exists():
        existing = json.loads(state_path.read_text(encoding="utf-8"))
        if existing["protocol_sha256"] != protocol_sha256:
            raise ValueError("classical contract changed after plan creation; use a new output path")
        return existing
    root = config_path.parent.parent
    protocol = _mapping(raw, "protocol")
    conditions: dict[str, dict[str, str]] = {}
    jobs: list[dict[str, Any]] = []
    for condition, spec in _mapping(protocol, "conditions").items():
        dataset_root = root / spec["dataset_root"]
        matches = sorted(dataset_root.glob(f"{spec['dataset_id']}-p-*-n-*-train.csv"))
        if len(matches) != 1:
            raise ValueError(f"{condition} must resolve to exactly one training file")
        manifest = dataset_root / f"{spec['dataset_id']}.folds.csv"
        split = _read_training(matches[0])
        _check_inherited_folds(manifest, split.row_ids, split.labels, int(protocol["folds"]))
        conditions[condition] = {
            "dataset_id": spec["dataset_id"],
            "train_path": matches[0].relative_to(root).as_posix(),
            "train_sha256": sha256_file(matches[0]),
            "fold_manifest": manifest.relative_to(root).as_posix(),
            "fold_manifest_sha256": sha256_file(manifest),
        }
        for model, model_spec in _mapping(raw, "models").items():
            for seed in model_spec["seeds"]:
                for stage in _STAGES:
                    jobs.append(
                        {
                            "condition": condition,
                            "model": model,
                            "seed": int(seed),
                            "stage": stage,
                            "status": "pending",
                        }
                    )
    state = {
        "protocol_path": config_path.relative_to(root).as_posix(),
        "protocol_sha256": protocol_sha256,
        "external_test_accessed": False,
        "conditions": conditions,
        "jobs": jobs,
    }
    write_json_atomic(state_path, state)
    return state


def run_classical_stage(
    config_path: Path, output_dir: Path, stage: str, *, release_path: Path | None = None
) -> dict[str, int]:
    """Run every unfinished job of one stage; completed jobs resume as no-ops."""

    config_path = config_path.resolve()
    output_dir = output_dir.resolve()
    with _exclusive_file_lock(output_dir / ".locks" / "plan.lock"):
        plan_path = output_dir / "plan_state.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if plan["protocol_sha256"] != sha256_file(config_path):
            raise ValueError("classical plan and contract hashes differ")
        release_sha256 = open_gate(raw, plan["protocol_sha256"], _STAGES[stage], release_path)
        for job in plan["jobs"]:
            if job["stage"] != stage or job["status"] == "completed":
                continue
            try:
                job.update(_run_job(config_path, output_dir, raw, plan, job, release_sha256))
                job["status"] = "completed"
                job.pop("error", None)
            except Exception as exc:
                job.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                write_json_atomic(plan_path, plan)
                raise
            write_json_atomic(plan_path, plan)
    return {
        status: sum(1 for job in plan["jobs"] if job["stage"] == stage and job["status"] == status)
        for status in ("completed", "failed", "pending")
    }


def _run_job(
    config_path: Path,
    output_dir: Path,
    raw: Mapping[str, Any],
    plan: Mapping[str, Any],
    job: Mapping[str, Any],
    release_sha256: str | None,
) -> dict[str, Any]:
    import joblib
    import numpy as np
    from sklearn.metrics import matthews_corrcoef

    root = config_path.parent.parent
    condition = plan["conditions"][job["condition"]]
    train_path = root / condition["train_path"]
    manifest_path = root / condition["fold_manifest"]
    if sha256_file(train_path) != condition["train_sha256"]:
        raise ValueError("training file hash changed")
    if sha256_file(manifest_path) != condition["fold_manifest_sha256"]:
        raise ValueError("fold manifest hash changed")
    split = _read_training(train_path)
    labels = np.asarray(split.labels)
    features = encode_features(raw, job["model"], split.sequences)
    job_dir = output_dir / "jobs" / job["condition"] / job["model"] / f"seed-{job['seed']}"
    job_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {}
    metrics: dict[str, float] = {}
    artifacts = [manifest_path]
    if job["stage"] == "inner_fold":
        folds = _read_fold_assignments(manifest_path)
        fold_of = np.asarray([folds[row_id] for row_id in split.row_ids])
        scores = np.empty(len(labels))
        for fold in sorted(set(fold_of.tolist())):
            held_out = fold_of == fold
            model = _estimator(raw, job["model"], job["seed"])
            model.fit(features[~held_out], labels[~held_out])
            scores[held_out] = model.predict_proba(features[held_out])[:, 1]
            metrics[f"inner_validation_mcc_fold_{fold}"] = float(
                matthews_corrcoef(labels[held_out], scores[held_out] >= 0.5)
            )
        predictions = (scores >= 0.5).astype(int)
        path = job_dir / "out_of_fold_predictions.csv"
        write_predictions(path, split.row_ids, split.labels, scores.tolist(), predictions.tolist())
        metrics.update(
            calculate_metrics(raw["metrics"], split.labels, predictions.tolist(), scores.tolist())
        )
        metrics["single_class_prediction"] = float(len(set(predictions.tolist())) == 1)
        result["inner_metrics"] = metrics
        artifacts.append(path)
    else:
        model = _estimator(raw, job["model"], job["seed"])
        model.fit(features, labels)
        path = job_dir / "model.joblib"
        joblib.dump(model, path)
        result["model_sha256"] = sha256_file(path)
        artifacts.append(path)
    result["run_id"] = _log_run(raw, plan, job, condition, metrics, artifacts, release_sha256)
    return result


def _read_training(path: Path) -> DatasetSplit:
    return read_dataset(
        path,
        DataConfig(
            train_csv=path,
            test_csv=path,
            sequence_column="sequence",
            label_column="label",
            sequence_length=81,
            alphabet=("A", "C", "G", "T"),
            max_train_samples=None,
            max_test_samples=None,
            random_seed=42,
        ),
        max_samples=None,
    )


def encode_features(raw: Mapping[str, Any], model: str, sequences: list[str]) -> Any:
    spec = feature_spec_from_mapping(raw["models"][model]["features"])
    return encode_sequences_batched(sequences, build_feature_set(spec))


def _estimator(raw: Mapping[str, Any], model: str, seed: int) -> Any:
    spec = raw["models"][model]
    estimator, _, _ = build_model(
        SimpleNamespace(
            model=SimpleNamespace(name=spec["estimator"], hyperparameters=dict(spec["hyperparameters"])),
            data=SimpleNamespace(random_seed=seed),
        )
    )
    return estimator


def _log_run(
    raw: Mapping[str, Any],
    plan: Mapping[str, Any],
    job: Mapping[str, Any],
    condition: Mapping[str, str],
    metrics: Mapping[str, float],
    artifacts: list[Path],
    release_sha256: str | None,
) -> str:
    import mlflow
    from mlflow import MlflowClient

    tracking = _mapping(raw, "tracking")
    mlflow.set_tracking_uri(str(tracking["tracking_uri"]))
    client = MlflowClient()
    experiment_id = _get_or_create_experiment(
        client, str(tracking["experiment_name"]), tracking.get("artifact_location")
    )
    parent = _get_or_create_mlflow_run(
        client,
        experiment_id,
        run_name=f"{raw['protocol']['name']}-parent",
        identity_tag="capsprom.protocol_sha256",
        identity_value=plan["protocol_sha256"],
        extra_tags={"capsprom.run_role": "parent", **_parent_tags(raw)},
    )
    key = f"{job['condition']}--{job['model']}--seed-{job['seed']}--{job['stage']}"
    run_id = _get_or_create_mlflow_run(
        client,
        experiment_id,
        run_name=key,
        identity_tag="capsprom.job_key",
        identity_value=key,
        extra_tags={"capsprom.run_role": job["stage"], "mlflow.parentRunId": parent},
    )
    log_run_environment(client, run_id, "cpu")
    for name, value in {
        "condition": job["condition"],
        "model": job["model"],
        "seed": job["seed"],
        "protocol_sha256": plan["protocol_sha256"],
        "train_sha256": condition["train_sha256"],
        "fold_manifest_sha256": condition["fold_manifest_sha256"],
        "release_sha256": release_sha256,
    }.items():
        client.log_param(run_id, name, value)
    for name, value in metrics.items():
        client.log_metric(run_id, name, value)
    for path in artifacts:
        client.log_artifact(run_id, str(path), "provenance")
    client.set_terminated(run_id, status="FINISHED")
    return run_id


def read_panel(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
