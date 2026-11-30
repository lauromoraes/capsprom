"""CNNProm orig-pub replay (decision M-1, R-343; code R-348).

Replays the conditions of Umarov and Solovyev (2017) on the two prokaryotic Table 2 rows:
the released FASTA files as published, a stratified random 70/10/20 split per seed, the
checkpoint of best validation accuracy trained on the 70% only, and Sn, Sp, and CC on the
20% test split. Results are not comparable with the common protocol and feed no choice.

Three stages, each behind its own gate of `configs/cnnprom_orig_pub_replay_v1.yaml` or a
release that opens that gate alone (`recon_global.check_release`):

- `split` (split_materialization_enabled) writes one index manifest per dataset and seed;
- `train` (training_enabled) fits each (dataset, seed) on the train and validation rows,
  through `neural_training.run_training_with_validation`; test rows are never passed;
- `test` (test_evaluation_enabled) scores the test rows with the best checkpoint.

State lives in `<output_root>/plan.json`, written atomically after each job.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from .data.canonical_sources import parse_fasta
from .recon_global import _gate
from .state import write_json_atomic

PARTS = ("train", "validation", "test")
CONTRACT_KEY = "replay_contract_sha256"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class Replay:
    contract: Mapping[str, Any]
    sha256: str
    root: Path
    output_root: Path

    @property
    def datasets(self) -> tuple[str, ...]:
        return tuple(self.contract["datasets"])

    @property
    def seeds(self) -> tuple[int, ...]:
        return tuple(int(seed) for seed in self.contract["replication"]["seeds"])

    @property
    def plan_path(self) -> Path:
        return self.output_root / "plan.json"

    def gate(self, gate: str, release_path: Path | None) -> str | None:
        if self.contract["execution_gates"].get("owner_contract_approval") is not True:
            raise ValueError("the replay contract is not approved by the owner")
        return _gate(self.contract, gate, release_path, CONTRACT_KEY, self.sha256)

    def split_path(self, dataset: str, seed: int) -> Path:
        return self.output_root / "splits" / dataset / f"seed-{seed}.json"

    def job_dir(self, dataset: str, seed: int) -> Path:
        return self.output_root / "jobs" / dataset / f"seed-{seed}"


def load_replay(path: Path, root: Path, output_root: Path | None = None) -> Replay:
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    protocol = contract["protocol"]
    if protocol.get("setting") != "orig-pub" or protocol.get("comparability") != "not_comparable_with_common_protocol":
        raise ValueError("the replay contract must be labeled orig-pub and not comparable with the common protocol")
    fractions = contract["split"]["fractions"]
    if (fractions["train"], fractions["validation"], fractions["test"]) != (0.7, 0.1, 0.2):
        raise ValueError("the replay uses the article's 70/10/20 split")
    if contract["training"]["epoch_rule"] != "best_validation_accuracy":
        raise ValueError("the replay selects the epoch of best validation accuracy (R-343)")
    default = root / "outputs" / path.stem
    return Replay(contract, _sha(path), root, output_root or default)


def read_dataset(replay: Replay, dataset: str) -> tuple[list[str], list[int]]:
    """Every record of both released files, in file order (positives first), checked by hash."""

    sequences: list[str] = []
    labels: list[int] = []
    files = replay.contract["datasets"][dataset]["files"]
    for label, role in ((1, "positive"), (0, "negative")):
        entry = files[role]
        path = replay.root / entry["path"]
        if _sha(path) != entry["sha256"]:
            raise ValueError(f"{entry['path']} differs from its pinned SHA-256")
        records = [sequence.upper() for _, sequence in parse_fasta(path.read_text(encoding="utf-8"))]
        if len(records) != int(entry["records"]):
            raise ValueError(f"{entry['path']} has {len(records)} records; expected {entry['records']}")
        sequences += records
        labels += [label] * len(records)
    return sequences, labels


def split_indices(labels: Sequence[int], seed: int) -> dict[str, list[int]]:
    """The contract rule: per class, permute file-order indices; test, then validation, then train."""

    labels = np.asarray(labels)
    rng = np.random.default_rng(seed)
    parts: dict[str, list[int]] = {part: [] for part in PARTS}
    for label in (1, 0):
        indices = np.flatnonzero(labels == label)
        permuted = indices[rng.permutation(len(indices))]
        n_test, n_validation = round(0.2 * len(indices)), round(0.1 * len(indices))
        parts["test"] += permuted[:n_test].tolist()
        parts["validation"] += permuted[n_test : n_test + n_validation].tolist()
        parts["train"] += permuted[n_test + n_validation :].tolist()
    return {part: sorted(values) for part, values in parts.items()}


def _new_plan(replay: Replay) -> dict[str, Any]:
    return {
        "replay_contract_sha256": replay.sha256,
        "setting": "orig-pub",
        "comparability": "not_comparable_with_common_protocol",
        "jobs": [
            {"dataset": dataset, "seed": seed, "status": "pending"}
            for dataset in replay.datasets
            for seed in replay.seeds
        ],
    }


def load_or_create_plan(replay: Replay) -> dict[str, Any]:
    if replay.plan_path.exists():
        plan = json.loads(replay.plan_path.read_text(encoding="utf-8"))
        if plan["replay_contract_sha256"] != replay.sha256:
            raise ValueError("the replay contract changed after its plan was created; use a new version")
        return plan
    return _new_plan(replay)


def materialize_splits(replay: Replay, release_path: Path | None = None) -> dict[str, Any]:
    """Write one index manifest per dataset and seed and pin its hash in the plan."""

    replay.gate("split_materialization_enabled", release_path)
    plan = load_or_create_plan(replay)
    for dataset in replay.datasets:
        _, labels = read_dataset(replay, dataset)
        files = replay.contract["datasets"][dataset]["files"]
        for job in plan["jobs"]:
            if job["dataset"] != dataset or "split_sha256" in job:
                continue
            manifest = {
                "dataset": dataset,
                "seed": job["seed"],
                "rule": replay.contract["split"]["rule"],
                "files_sha256": {role: files[role]["sha256"] for role in ("positive", "negative")},
                "rows": len(labels),
                "indices": split_indices(labels, job["seed"]),
            }
            path = replay.split_path(dataset, job["seed"])
            write_json_atomic(path, manifest)
            job["split_sha256"] = _sha(path)
            job["status"] = "split"
            write_json_atomic(replay.plan_path, plan)
    return plan


def _read_split(replay: Replay, job: Mapping[str, Any]) -> dict[str, list[int]]:
    path = replay.split_path(job["dataset"], job["seed"])
    if "split_sha256" not in job or _sha(path) != job["split_sha256"]:
        raise ValueError(f"the split manifest of {job['dataset']} seed {job['seed']} is missing or changed")
    return json.loads(path.read_text(encoding="utf-8"))["indices"]


def training_config(replay: Replay, dataset: str, seed: int) -> Any:
    from .canonical_neural import _canonical_training_config

    contract = replay.contract
    raw = {
        "model": {
            "name": contract["model"]["name"],
            "input": contract["model"]["input"],
            "architecture": {
                "layers": contract["datasets"][dataset]["architecture"]["layers"],
                "dense_units": contract["model"]["dense_units"],
            },
        },
        "training": {**contract["training"], "runner_contract_version": 7, "reconstruction_weight": 0.0},
    }
    config = _canonical_training_config(raw, seed, replay.job_dir(dataset, seed))
    return dataclasses.replace(config, selection_metric="validation_accuracy")


Fit = Callable[[Replay, Mapping[str, Any], dict[str, list[int]], list[str], list[int]], dict[str, Any]]


def neural_fit(replay: Replay, job: Mapping[str, Any], split: dict[str, list[int]],
               sequences: list[str], labels: list[int]) -> dict[str, Any]:  # fmt: skip
    from .neural_training import run_training_with_validation

    config = training_config(replay, job["dataset"], job["seed"])
    rows = {part: split[part] for part in ("train", "validation")}  # test rows never enter
    result = run_training_with_validation(
        [sequences[i] for i in rows["train"]], [labels[i] for i in rows["train"]],
        [sequences[i] for i in rows["validation"]], [labels[i] for i in rows["validation"]],
        config, job["split_sha256"], 0,
    )  # fmt: skip
    state = json.loads(config.state_path.read_text(encoding="utf-8"))
    return {
        "best_epoch": result.best_epoch,
        "epochs_completed": result.epochs_completed,
        "best_validation_accuracy": state["best_validation_accuracy"],
        "checkpoint_sha256": _sha(result.checkpoint_path),
    }


def run_training(replay: Replay, fit: Fit = neural_fit, release_path: Path | None = None,
                 max_jobs: int | None = None) -> dict[str, Any]:  # fmt: skip
    release = replay.gate("training_enabled", release_path)
    plan = load_or_create_plan(replay)
    done = 0
    data: dict[str, tuple[list[str], list[int]]] = {}
    for job in plan["jobs"]:
        if job["status"] != "split":
            continue
        if max_jobs is not None and done >= max_jobs:
            break
        if job["dataset"] not in data:
            data[job["dataset"]] = read_dataset(replay, job["dataset"])
        split = _read_split(replay, job)
        job.update(fit(replay, job, split, *data[job["dataset"]]), status="trained", training_release_sha256=release)
        write_json_atomic(replay.plan_path, plan)
        done += 1
    return plan


def test_metrics(labels: Sequence[int], predictions: Sequence[int]) -> dict[str, float | int]:
    from sklearn.metrics import confusion_matrix, matthews_corrcoef

    tn, fp, fn, tp = (int(v) for v in confusion_matrix(labels, predictions, labels=[0, 1]).ravel())
    return {
        "sensitivity": tp / (tp + fn), "specificity": tn / (tn + fp),
        "matthews_correlation_coefficient": float(matthews_corrcoef(labels, predictions)),
        "accuracy": (tp + tn) / len(labels), "tp": tp, "fp": fp, "tn": tn, "fn": fn,
    }  # fmt: skip


Predict = Callable[[Replay, Mapping[str, Any], list[str]], np.ndarray]


def checkpoint_predict(replay: Replay, job: Mapping[str, Any], sequences: list[str]) -> np.ndarray:
    from .neural_training import predict_cnnprom_checkpoint

    _, predictions = predict_cnnprom_checkpoint(sequences, training_config(replay, job["dataset"], job["seed"]))
    return predictions


def run_test(replay: Replay, predict: Predict = checkpoint_predict, release_path: Path | None = None,
             tracking_uri: str | None = None) -> dict[str, Any]:  # fmt: skip
    release = replay.gate("test_evaluation_enabled", release_path)
    plan = load_or_create_plan(replay)
    if any(job["status"] not in {"trained", "tested"} for job in plan["jobs"]):
        raise ValueError("every job must be trained before the test split is scored")
    data: dict[str, tuple[list[str], list[int]]] = {}
    for job in plan["jobs"]:
        if job["status"] == "tested":
            continue
        checkpoint = replay.job_dir(job["dataset"], job["seed"]) / "best.pt"
        if _sha(checkpoint) != job["checkpoint_sha256"]:
            raise ValueError(f"checkpoint differs for {job['dataset']} seed {job['seed']}")
        if job["dataset"] not in data:
            data[job["dataset"]] = read_dataset(replay, job["dataset"])
        sequences, labels = data[job["dataset"]]
        rows = _read_split(replay, job)["test"]
        predictions = np.asarray(predict(replay, job, [sequences[i] for i in rows]))
        job["test"] = test_metrics([labels[i] for i in rows], predictions.tolist())
        job["run_id"] = _log_run(replay, job, release, tracking_uri)
        job.update(status="tested", test_release_sha256=release)
        write_json_atomic(replay.plan_path, plan)
    report = replay_report(replay, plan)
    write_json_atomic(replay.output_root / "report.json", report)
    return report


def _log_run(replay: Replay, job: Mapping[str, Any], release: str | None, tracking_uri: str | None) -> str:
    import mlflow

    tracking = replay.contract["tracking"]
    uri = tracking_uri or f"sqlite:///{(replay.root / tracking['tracking_uri'].removeprefix('sqlite:///')).as_posix()}"
    client = mlflow.MlflowClient(tracking_uri=uri)
    experiment = client.get_experiment_by_name(tracking["experiment_name"])
    experiment_id = experiment.experiment_id if experiment else client.create_experiment(tracking["experiment_name"])
    tags = {**tracking["tags"], "dataset": job["dataset"], "seed": str(job["seed"]),
            "replay_contract_sha256": replay.sha256, "split_sha256": job["split_sha256"],
            "checkpoint_sha256": job["checkpoint_sha256"], "release_sha256": str(release)}  # fmt: skip
    run = client.create_run(experiment_id, tags=tags, run_name=f"{job['dataset']}-seed-{job['seed']}")
    for key, value in job["test"].items():
        client.log_metric(run.info.run_id, f"test_{key}", float(value))
    client.log_metric(run.info.run_id, "best_epoch", float(job["best_epoch"]))
    client.set_terminated(run.info.run_id)
    return run.info.run_id


def replay_report(replay: Replay, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Per dataset: min, median, max over seeds, and whether each published value lies in the range."""

    datasets: dict[str, Any] = {}
    for dataset in replay.datasets:
        jobs = [job for job in plan["jobs"] if job["dataset"] == dataset]
        published = replay.contract["datasets"][dataset]["published"]
        metrics: dict[str, Any] = {}
        for metric, key in (("sensitivity", "sensitivity"), ("specificity", "specificity"),
                            ("matthews_correlation_coefficient", "correlation_coefficient")):  # fmt: skip
            values = [job["test"][metric] for job in jobs]
            low, high = min(values), max(values)
            target = published.get(key)
            metrics[metric] = {
                "min": low, "median": float(np.median(values)), "max": high, "published": target,
                "reproduced": None if target is None else bool(low <= target <= high),
            }  # fmt: skip
        datasets[dataset] = {"seeds": len(jobs), "metrics": metrics}
    return {
        "replay_contract_sha256": replay.sha256,
        "setting": "orig-pub",
        "comparability": "not_comparable_with_common_protocol",
        "datasets": datasets,
    }
