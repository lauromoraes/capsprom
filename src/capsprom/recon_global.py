"""Materialization, fits, and screening for the global studies on recon (E15, E16; R-266).

- **Materialization.** Each recon identity of `configs/prokaryotic_recon_training_v1.yaml`
  is pinned by the hash of its `build_manifest.json`, which pins `records.csv`. Both are
  checked before the records are written in the panel format that the neural runner reads.
  Test rows are written but never read here.
- **Fits.** `ReconFit` trains one configuration on four inner folds of one materialized
  dataset and returns the inner MCC on the held-out fold. It is the `fit` of
  `capsprom.search.run_search` and of the screening.
- **Screening.** A fixed list of configurations on fold 0 of every dataset, with a JSON
  plan rewritten atomically after each fit (the pattern of `g3_screening`).
- **Gates.** Materialization needs the gate of the training contract or a release that
  opens it alone for that contract hash. The screening and search drivers take a `fit`
  and check no gate; the command-line layer that builds the fit checks the study gates.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .data.common_training import PARTITIONS
from .data.loading import sha256_file
from .data.pilot_panels import PanelRecord, write_condition
from .state import write_json_atomic

NEGATIVE_FAMILY = "genomic_gc_matched"


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def check_release(release_path: Path, contract_key: str, contract_sha256: str, gate: str) -> str:
    """Return the release hash if it opens `gate` alone for the contract with this hash."""

    release = _load(release_path)
    if release["scope"].get(contract_key) != contract_sha256:
        raise ValueError(f"release targets a different contract ({contract_key})")
    gates = release["execution_gates"]
    if gates.get(gate) is not True:
        raise ValueError(f"release does not open {gate}")
    if any(open_ for name, open_ in gates.items() if name != gate):
        raise ValueError("release opens another gate")
    return sha256_file(release_path)


def _gate(
    contract: Mapping[str, Any],
    gate: str,
    release_path: Path | None,
    contract_key: str,
    digest: str,
) -> str | None:
    if contract["execution_gates"].get(gate) is True:
        return None
    if release_path is None:
        raise ValueError(f"{gate} is closed in the contract and no release was given")
    return check_release(release_path, contract_key, digest, gate)


def read_recon_records(records_dir: Path, build_manifest_sha256: str) -> list[PanelRecord]:
    """Read one recon `records.csv` through its pinned build manifest."""

    manifest_path = records_dir / "build_manifest.json"
    if sha256_file(manifest_path) != build_manifest_sha256:
        raise ValueError(f"build manifest hash differs from the training contract: {manifest_path}")
    expected = json.loads(manifest_path.read_text(encoding="utf-8"))["outputs"]["records.csv"]
    path = records_dir / "records.csv"
    if sha256_file(path) != expected:
        raise ValueError(f"records hash differs from its build manifest: {path}")
    records = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["partition"] not in PARTITIONS:
                raise ValueError(f"unknown partition {row['partition']!r} in {path}")
            label = int(row["label"])
            if label not in {0, 1}:
                raise ValueError(f"label must be 0 or 1 in {path}")
            family = "positive" if label == 1 else NEGATIVE_FAMILY
            records.append(
                PanelRecord(
                    row["record_id"],
                    row["sequence"].upper(),
                    label,
                    row["group"],
                    row["partition"],
                    family,
                )
            )
    return records


def materialize_recon_training(
    contract_path: Path,
    root: Path,
    *,
    release_path: Path | None = None,
    identities: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Write the listed identities (all by default); existing outputs are never overwritten."""

    contract = _load(contract_path)
    digest = sha256_file(contract_path)
    release_sha256 = _gate(
        contract, "materialization_enabled", release_path, "training_contract_sha256", digest
    )
    data = contract["data"]["established"]
    output_root = root / contract["data"]["proposed"]["materialized_root"]
    entries = [e for e in data["datasets"] if identities is None or e["identity"] in identities]
    if identities is not None and len(entries) != len(set(identities)):
        raise ValueError("an identity is not in the training contract")
    written = {}
    for entry in entries:
        records_dir = (
            root
            / Path(data["records_path_pattern"].replace("<identity>", entry["identity"])).parent
        )
        records = read_recon_records(records_dir, entry["build_manifest_sha256"])
        written[entry["identity"]] = write_condition(
            records, output_root / entry["identity"], entry["identity"]
        )
    return {
        "training_contract_sha256": digest,
        "release_sha256": release_sha256,
        "output_root": str(output_root),
        "datasets": written,
    }


def materialized_files(contract: Mapping[str, Any], root: Path, identity: str) -> dict[str, str]:
    """Paths and hashes of one materialized identity's training file and fold manifest."""

    folder = root / contract["data"]["proposed"]["materialized_root"] / identity
    train = sorted(folder.glob(f"{identity}-p-*-train.csv"))
    if len(train) != 1:
        raise ValueError(f"expected one materialized training file in {folder}")
    folds = folder / f"{identity}.folds.csv"
    return {
        "train_path": train[0].relative_to(root).as_posix(),
        "train_sha256": sha256_file(train[0]),
        "fold_manifest": folds.relative_to(root).as_posix(),
        "fold_manifest_sha256": sha256_file(folds),
    }


def config_key(config: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]


def model_contract(
    model: str, config: Mapping[str, Any], training: Mapping[str, Any]
) -> dict[str, Any]:
    """The contract-shaped mapping that `_canonical_training_config` reads."""

    if model == "capsprom":
        from .g3_screening import ARCHITECTURE_AXES

        architecture = {
            **{axis: config[axis] for axis in ARCHITECTURE_AXES},
            "output_capsules": 2,
            "output_dim": 16,
            "routing_mode": "dynamic",
            "decoder_mode": "disabled",
        }
        name, reconstruction = "capsprom_basic", {"reconstruction_weight": 0.0}
    elif model == "cnn":
        architecture = {
            "layers": [list(layer) for layer in config["layers"]],
            "dense_units": config["dense_units"],
        }
        name, reconstruction = "cnnprom_layered", {"reconstruction_weight": 0.0}
    else:
        raise ValueError(f"unknown model {model!r}")
    return {
        "model": {
            "name": name,
            "input": {"sequence_length": 81, "channels": 4},
            "architecture": architecture,
        },
        "training": {
            "runner_contract_version": training["runner_contract_version"],
            "device": training["device"],
            "batch_size": config["batch_size"],
            "learning_rate": config["learning_rate"],
            "learning_rate_schedule": "fixed",
            "maximum_epochs": training["maximum_epochs"],
            "patience": training["patience"],
            **reconstruction,
        },
    }


@dataclass
class ReconFit:
    """One inner fit: train on the other four folds of a dataset, return MCC on `fold`."""

    model: str  # "capsprom" or "cnn"
    root: Path
    output_dir: Path
    datasets: Mapping[str, Mapping[str, str]]  # identity -> materialized_files(...)
    training: Mapping[str, Any]  # runner_contract_version, device, maximum_epochs, patience
    seed: int = 42

    def __call__(self, config: Mapping[str, Any], identity: str, fold: int) -> float:
        from .canonical_neural import _canonical_training_config, _read_fold_assignments
        from .config import DataConfig
        from .data.loading import read_dataset
        from .neural_training import run_training_with_validation

        files = self.datasets[identity]
        train_path, manifest_path = (
            self.root / files["train_path"],
            self.root / files["fold_manifest"],
        )
        if (
            sha256_file(train_path) != files["train_sha256"]
            or sha256_file(manifest_path) != files["fold_manifest_sha256"]
        ):
            raise ValueError(f"materialized files of {identity} changed")
        data_config = DataConfig(
            train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
            sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
            max_test_samples=None, random_seed=self.seed,
        )  # fmt: skip
        split = read_dataset(train_path, data_config, max_samples=None)
        assignments = _read_fold_assignments(manifest_path)
        held_out = [assignments[row_id] == fold for row_id in split.row_ids]
        train = [(x, y) for x, y, out in zip(split.sequences, split.labels, held_out) if not out]
        valid = [(x, y) for x, y, out in zip(split.sequences, split.labels, held_out) if out]
        job_dir = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        training_config = _canonical_training_config(
            model_contract(self.model, config, self.training), self.seed, job_dir
        )
        result = run_training_with_validation(
            [x for x, _ in train], [y for _, y in train], [x for x, _ in valid], [y for _, y in valid],
            training_config, files["fold_manifest_sha256"], fold,
        )  # fmt: skip
        write_json_atomic(
            job_dir / "result.json",
            {"best_validation_mcc": result.best_validation_mcc, "best_epoch": result.best_epoch,
             "epochs_completed": result.epochs_completed, "config": dict(config)},
        )  # fmt: skip
        return float(result.best_validation_mcc)


def run_recon_screening(
    configurations: Sequence[Mapping[str, Any]],
    identities: Sequence[str],
    fit: Any,
    plan_path: Path,
    *,
    validation_fold: int = 0,
    max_fits: int | None = None,
) -> dict[str, Any]:
    """Score each configuration on `validation_fold` of each identity; resumable and append-only."""

    identity = config_key(
        {
            "configurations": list(configurations),
            "identities": list(identities),
            "fold": validation_fold,
        }
    )
    if plan_path.exists():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        if plan["identity"] != identity:
            raise ValueError("screening plan belongs to another configuration list")
    else:
        plan = {
            "identity": identity,
            "jobs": [
                {
                    "point_id": c["id"],
                    "dataset_id": d,
                    "status": "pending",
                    "best_validation_mcc": None,
                    "error": None,
                }
                for c in configurations
                for d in identities
            ],
        }
        write_json_atomic(plan_path, plan)
    by_id = {c["id"]: {k: v for k, v in c.items() if k != "id"} for c in configurations}
    fits = 0
    for job in plan["jobs"]:
        if job["status"] in {"completed", "failed"}:
            continue
        if max_fits is not None and fits >= max_fits:
            break
        try:
            job.update(
                status="completed",
                best_validation_mcc=float(
                    fit(by_id[job["point_id"]], job["dataset_id"], validation_fold)
                ),
            )
        except Exception as exc:  # reported, never replaced (R-121 rule 1)
            job.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        fits += 1
        write_json_atomic(plan_path, plan)
    return plan


def screening_scores(
    plan: Mapping[str, Any], weights: Mapping[str, float]
) -> dict[str, float | None]:
    """Weighted fold-0 score per configuration; None if any dataset failed or is missing (E15 stage 1)."""

    scores: dict[str, float | None] = {}
    for point in dict.fromkeys(job["point_id"] for job in plan["jobs"]):
        jobs = {job["dataset_id"]: job for job in plan["jobs"] if job["point_id"] == point}
        if set(jobs) != set(weights) or any(job["status"] != "completed" for job in jobs.values()):
            scores[point] = None
        else:
            scores[point] = sum(weights[d] * jobs[d]["best_validation_mcc"] for d in weights)
    return scores
