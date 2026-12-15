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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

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


def read_recon_records(
    records_dir: Path, build_manifest_sha256: str, records_sha256: str | None = None
) -> list[PanelRecord]:
    """Read one recon `records.csv` through its pinned build manifest.

    `records_sha256` comes from a release for a build whose manifest stays on another host
    (the E. coli builds, R-198). If the manifest is present it must still agree.
    """

    manifest_path = records_dir / "build_manifest.json"
    expected = records_sha256
    if records_sha256 is None or manifest_path.exists():
        if sha256_file(manifest_path) != build_manifest_sha256:
            raise ValueError(
                f"build manifest hash differs from the training contract: {manifest_path}"
            )
        pinned = json.loads(manifest_path.read_text(encoding="utf-8"))["outputs"]["records.csv"]
        if expected is not None and expected != pinned:
            raise ValueError(
                f"release records hash differs from the build manifest: {manifest_path}"
            )
        expected = pinned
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
    local_only = set(data.get("host_class", {}).get("local_only_regulondb", []))
    pinned = {}
    if release_path is not None:
        pinned = _load(release_path)["scope"].get("records_sha256_manifest_kept_local") or {}
        if not set(pinned) <= local_only:
            raise ValueError("only local-only builds may be read without their build manifest")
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
        records = read_recon_records(
            records_dir, entry["build_manifest_sha256"], pinned.get(entry["identity"])
        )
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
    if "output_dim" in config:  # R-629; absent in spaces that fix it at 16
        architecture["output_dim"] = config["output_dim"]
    if "stem_residual_blocks" in config:  # R-416; absent in spaces without the axis
        architecture["stem_residual_blocks"] = config["stem_residual_blocks"]
    if "stem_residual_variant" in config:  # R-486; absent means post_add
        architecture["stem_residual_variant"] = config["stem_residual_variant"]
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
    tracking_uri: str | None = None  # one MLflow run per fit when set
    experiment_name: str = "capsprom-global-recon"
    tags: Mapping[str, str] = field(default_factory=dict)  # contract and release hashes
    # Optional change of the engine config after it is built from `config` (pilot Q arms).
    adjust: Callable[[Any], Any] | None = None
    # Optional change of the training rows (pilot V): (sequence, label, row_id) of the four training
    # folds and the engine config -> rows, config, and facts logged with the fit. Validation untouched.
    prepare_train: (
        Callable[
            [list[tuple[str, int, str]], Any], tuple[list[tuple[str, int]], Any, dict[str, float]]
        ]
        | None
    ) = None

    def __call__(self, config: Mapping[str, Any], identity: str, fold: int) -> float:
        from .canonical_neural import _canonical_training_config, _read_fold_assignments
        from .config import DataConfig
        from .data.loading import read_dataset
        from .neural_training import run_training_with_validation
        from .tracking import log_history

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
        train_rows = [
            (x, y, r)
            for x, y, r, out in zip(split.sequences, split.labels, split.row_ids, held_out)
            if not out
        ]
        train = [(x, y) for x, y, _ in train_rows]
        valid = [(x, y) for x, y, out in zip(split.sequences, split.labels, held_out) if out]
        key = f"{config_key(config)}/{identity}/fold-{fold}"
        job_dir = self.output_dir / "jobs" / key
        training_config = _canonical_training_config(
            model_contract(self.model, config, self.training), self.seed, job_dir
        )
        if self.adjust is not None:
            training_config = self.adjust(training_config)
        facts: dict[str, float] = {}
        if self.prepare_train is not None:
            train, training_config, facts = self.prepare_train(train_rows, training_config)
        client, run_id = self._start_run(key, config, identity, fold, files)
        try:
            result = run_training_with_validation(
                [x for x, _ in train], [y for _, y in train], [x for x, _ in valid], [y for _, y in valid],
                training_config, files["fold_manifest_sha256"], fold,
            )  # fmt: skip
        except Exception as exc:
            if client is not None:
                client.set_tag(run_id, "capsprom.failure", f"{type(exc).__name__}: {exc}")
                client.set_terminated(run_id, status="FAILED")
            raise
        metrics = {
            "best_validation_mcc": result.best_validation_mcc,
            "best_epoch": result.best_epoch,
            "epochs_completed": result.epochs_completed,
            **facts,
        }
        if client is not None:
            for name, value in metrics.items():
                client.log_metric(run_id, name, float(value))
            log_history(client, run_id, training_config.state_path)
            client.set_terminated(run_id, status="FINISHED")
        write_json_atomic(
            job_dir / "result.json", {**metrics, "config": dict(config), "mlflow_run_id": run_id}
        )
        return float(result.best_validation_mcc)

    def _start_run(
        self,
        key: str,
        config: Mapping[str, Any],
        identity: str,
        fold: int,
        files: Mapping[str, str],
    ) -> tuple[Any, str | None]:
        """Get or create the MLflow run of one fit; a resumed fit reuses its run."""

        if self.tracking_uri is None:
            return None, None
        import mlflow
        from mlflow import MlflowClient

        from .canonical_neural import _get_or_create_experiment, _get_or_create_mlflow_run
        from .tracking import log_run_environment

        mlflow.set_tracking_uri(self.tracking_uri)
        client = MlflowClient()
        experiment_id = _get_or_create_experiment(client, self.experiment_name, None)
        run_id = _get_or_create_mlflow_run(
            client, experiment_id, run_name=key, identity_tag="capsprom.fit_key",
            identity_value=key, extra_tags={"capsprom.model": self.model, **self.tags},
        )  # fmt: skip
        log_run_environment(client, run_id, str(self.training["device"]))
        params = {
            "identity": identity,
            "fold": fold,
            "seed": self.seed,
            "config": json.dumps(dict(config), sort_keys=True),
            **files,
        }
        logged = client.get_run(run_id).data.params
        for name, value in params.items():
            if name not in logged:
                client.log_param(run_id, name, value)
        return client, run_id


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


# --- Study contracts (E15, E16) -------------------------------------------------------

RUNNER_CONTRACT_VERSION = 7  # the neural runner version of the G3 screening
MODELS = {"E15": "capsprom", "E16": "cnn"}


def _checked(root: Path, path: str, sha256: str) -> dict[str, Any]:
    if sha256_file(root / path) != sha256:
        raise ValueError(f"inherited file hash differs from the study contract: {path}")
    return _load(root / path)


def _tuples(value: Any) -> Any:
    return tuple(_tuples(item) for item in value) if isinstance(value, list) else value


@dataclass(frozen=True)
class ReconStudy:
    """What the drivers need from one E15 or E16 study contract, its hashes checked."""

    path: Path
    sha256: str
    contract: Mapping[str, Any]
    e15: Mapping[str, Any]  # the E15 contract itself for E15
    training_contract_path: Path
    training_contract: Mapping[str, Any]
    model: str
    identities: tuple[str, ...]  # the primary recon identities, in contract order
    weights: Mapping[str, float]
    output_root: Path

    def gate(self, gate: str, release_path: Path | None) -> str | None:
        if self.contract["execution_gates"].get("owner_study_approval") is not True:
            raise ValueError("the study contract is not approved by the owner")
        return _gate(self.contract, gate, release_path, "study_contract_sha256", self.sha256)

    def tags(self, release_sha256: str | None) -> dict[str, str]:
        tags = {
            "capsprom.study_contract_sha256": self.sha256,
            "capsprom.training_contract_sha256": sha256_file(self.training_contract_path),
        }
        return {**tags, **({"capsprom.release_sha256": release_sha256} if release_sha256 else {})}

    def fit(
        self, root: Path, stage: str, *, device: str = "cuda", release_sha256: str | None = None
    ) -> ReconFit:
        training = self.training_contract["training"]["established"]
        files = {
            identity: materialized_files(self.training_contract, root, identity)
            for identity in self.identities
        }
        return ReconFit(
            model=self.model,
            root=root,
            output_dir=self.output_root / stage,
            datasets=files,
            training={
                "runner_contract_version": RUNNER_CONTRACT_VERSION,
                "device": device,
                "maximum_epochs": training["maximum_epochs"],
                "patience": training["patience"],
            },
            seed=int(self.e15["stage_1_screening"]["seed"]),
            tracking_uri=f"sqlite:///{(self.output_root / 'mlflow.db').as_posix()}",
            experiment_name=f"{self.contract['study']['name']}-{stage}",
            tags=self.tags(release_sha256),
        )

    def screening_configurations(self, root: Path) -> list[dict[str, Any]]:
        stage = self.contract["stage_1_screening"]
        if "configurations" in self.contract:  # a contract's own sample (E16 v2, targeted screenings)
            return [dict(item) for item in self.contract["configurations"]]
        if self.model == "capsprom":
            sample = _load(root / self.contract["inherits"]["screening_sample"])["configurations"]
            return [dict(item) for item in sample]
        sample = stage.get("configurations", self.contract.get("configurations"))
        if sample is None:
            raise ValueError("the screening sample is not in this study contract yet")
        return [dict(item) for item in sample]

    def search_space(self) -> Any:
        from .search_spaces import CapsPromSearchSpace, CnnSearchSpace

        frozen = self.contract["stage_2_search"].get("frozen_space")
        if frozen is None:
            raise ValueError("the frozen space is not in this study contract yet")
        space = CapsPromSearchSpace if self.model == "capsprom" else CnnSearchSpace
        return space(**{name: _tuples(value) for name, value in frozen.items()})

    def search_settings(self) -> Any:
        from .search import SearchSettings

        stage, e15_stage = self.contract["stage_2_search"], self.e15["stage_2_search"]
        if self.model == "cnn":
            starting = self.contract["starting_trials"]["trials"]
        else:
            starting = stage.get("starting_configurations", [])
        return SearchSettings(
            datasets=self.identities,
            weights=self.weights,
            trials=int(stage["trials_k"]),
            startup_trials=int(stage["startup_trials_s"]),
            sampler_seed=int(e15_stage["selection_seed"]),
            folds=5,
            rungs=tuple(e15_stage["pruning"]["rungs"]),
            lock_delta=0.01,  # rule B of M-17
            starting_configs=tuple(
                {key: value for key, value in item.items() if key != "id"} for item in starting
            ),
        )


def load_study(study_path: Path, root: Path) -> ReconStudy:
    """Load an E15 or E16 study contract and check every inherited hash it relies on."""

    contract = _load(study_path)
    model = MODELS[contract["study"]["experiment"]]
    inherits = contract["inherits"]
    if model == "cnn":
        e15 = _checked(root, inherits["e15_study"], inherits["e15_study_sha256"])
    else:
        e15 = contract
    if inherits["training_contract_sha256"] != e15["inherits"]["training_contract_sha256"]:
        raise ValueError("the study and E15 pin different training contracts")
    training_path = root / inherits["training_contract"]
    training = _checked(root, inherits["training_contract"], inherits["training_contract_sha256"])
    dependency = _checked(
        root, e15["inherits"]["dependency_manifest"], e15["inherits"]["dependency_manifest_sha256"]
    )
    clusters = {e["dataset_id"]: e["dependency_cluster_id"] for e in dependency["datasets"]}
    primary = [
        entry
        for entry in training["data"]["established"]["datasets"]
        if entry["analysis_scope"] == "primary"
    ]
    subset = contract.get("pilot_identities")  # a pilot runs on a few primary identities
    if subset is not None:
        unknown = set(subset) - {entry["identity"] for entry in primary}
        if unknown or len(set(subset)) != len(subset):
            raise ValueError(f"pilot_identities must be distinct primary identities: {sorted(unknown)}")
        primary = [entry for entry in primary if entry["identity"] in subset]
    identities = tuple(entry["identity"] for entry in primary)
    from .search import cluster_weights

    weights = cluster_weights(
        identities, {entry["identity"]: clusters[entry["dataset_id"]] for entry in primary}
    )
    output_root = root / "outputs" / study_path.stem
    declared = contract.get("execution", {}).get("output_root")
    if declared is not None and root / declared != output_root:
        raise ValueError("execution.output_root must be outputs/<study file stem>")
    return ReconStudy(
        path=study_path,
        sha256=sha256_file(study_path),
        contract=contract,
        e15=e15,
        training_contract_path=training_path,
        training_contract=training,
        model=model,
        identities=identities,
        weights=weights,
        output_root=output_root,
    )
