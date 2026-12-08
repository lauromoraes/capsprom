"""Local G3 CapsProm search of E3 (configs/capsprom_g3_local_study_v1.yaml; R-280 to R-282).

One sequential TPE study per dataset of training contract v2 over the frozen G3 space,
with no starting trial (D9). A trial trains one configuration on inner folds 0 to 4 of
its dataset; each fit is `ReconFit` over the contract-v2 materialized training file,
which never opens a test file. The study state is the `search.py` ledger of each dataset,
rewritten atomically after every fit; the Optuna study is rebuilt from it on resume.

The search gate is `search_enabled` of the study contract or a release that opens it
alone for the contract hash. Final fits and test evaluation are not implemented here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .data.common_training import materialized_dataset_id
from .data.loading import sha256_file
from .recon_global import RUNNER_CONTRACT_VERSION, ReconFit, _gate, materialized_files

PINS = ("frozen_space", "training_contract", "materialization_record", "evaluation_protocol",
        "reference_configuration")  # fmt: skip
CONTINUOUS = {"convolution_filters", "primary_channels", "learning_rate"}
AXIS_FIELD = {
    "convolution_filters": "convolution_filters", "convolution_kernel": "convolution_kernels",
    "primary_channels": "primary_channels", "primary_dim": "primary_dims",
    "primary_kernel": "primary_kernels", "primary_stride": "primary_strides",
    "routing_iterations": "routing_iterations", "routing_gradient_mode": "routing_gradient_modes",
    "learning_rate": "learning_rate", "batch_size": "batch_sizes",
}  # fmt: skip


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class LocalStudy:
    path: Path
    sha256: str
    contract: Mapping[str, Any]
    training_contract: Mapping[str, Any]
    frozen_space: Mapping[str, list]
    datasets: tuple[str, ...]  # materialized identities, in training-contract order
    output_root: Path

    def gate(self, gate: str, release_path: Path | None) -> str | None:
        return _gate(self.contract, gate, release_path, "study_contract_sha256", self.sha256)

    def space(self) -> Any:
        from .search_spaces import CapsPromSearchSpace

        return CapsPromSearchSpace(**{name: tuple(value) for name, value in self.frozen_space.items()})

    def settings(self, dataset: str) -> Any:
        from .search import SearchSettings

        search = self.contract["search"]
        if search["starting_trials"]:
            raise ValueError("the local G3 studies start with no enqueued trial (D9, R-280)")
        return SearchSettings(
            datasets=(dataset,),
            weights={dataset: 1.0},
            trials=int(search["trials_k"]),
            startup_trials=int(search["startup_trials_s"]),
            sampler_seed=int(search["sampler_seed"]),
            folds=5,
            rungs=tuple(search["pruning"]["rungs"]),
            lock_delta=0.01,  # rule B of M-17
        )

    def ledger_path(self, dataset: str) -> Path:
        return self.output_root / "search" / dataset / "ledger.json"

    def fit(self, root: Path, *, device: str = "cuda", release_sha256: str | None = None,
            datasets: Sequence[str] | None = None) -> ReconFit:  # datasets: a shard (R-853), default all
        training = self.contract["training"]
        tags = {
            "capsprom.study_contract_sha256": self.sha256,
            "capsprom.training_contract_sha256": self.contract["inherits"]["training_contract_sha256"],
            **({"capsprom.release_sha256": release_sha256} if release_sha256 else {}),
        }
        return ReconFit(
            model="capsprom",
            root=root,
            output_dir=self.output_root / "search",
            datasets={d: materialized_files(self.training_contract, root, d)
                      for d in (self.datasets if datasets is None else datasets)},
            training={
                "runner_contract_version": RUNNER_CONTRACT_VERSION,
                "device": device,
                "maximum_epochs": int(training["maximum_epochs"]),
                "patience": int(training["patience"]),
            },
            seed=int(training["selection_seed"]),
            tracking_uri=f"sqlite:///{(self.output_root / 'mlflow.db').as_posix()}",
            experiment_name=f"{self.contract['study']['name']}-search",
            tags=tags,
        )


def load_local_study(study_path: Path, root: Path) -> LocalStudy:
    """Load the local G3 study contract and check every pinned hash."""

    contract = _load(study_path)
    inherits = contract["inherits"]
    for key in PINS:
        if sha256_file(root / inherits[key]) != inherits[f"{key}_sha256"]:
            raise ValueError(f"inherited file hash differs from the study contract: {inherits[key]}")
    training = _load(root / inherits["training_contract"])
    record = json.loads((root / inherits["materialization_record"]).read_text(encoding="utf-8"))
    if record["training_contract_sha256"] != inherits["training_contract_sha256"]:
        raise ValueError("the materialization record belongs to another training contract")
    datasets = tuple(
        materialized_dataset_id(training, entry) for entry in training["data"]["established"]["datasets"]
    )
    if set(datasets) != set(record["datasets"]):
        raise ValueError("the materialization record does not cover the training contract")
    output_root = root / "outputs" / study_path.stem
    if root / contract["execution"]["output_root"] != output_root:
        raise ValueError("execution.output_root must be outputs/<study file stem>")
    return LocalStudy(
        path=study_path,
        sha256=sha256_file(study_path),
        contract=contract,
        training_contract=training,
        frozen_space=_load(root / inherits["frozen_space"])["frozen_space"],
        datasets=datasets,
        output_root=output_root,
    )


def check_materialized(study: LocalStudy, root: Path, datasets: Sequence[str] | None = None) -> None:
    """Every materialized training file and fold manifest must match the materialization record.

    `datasets` limits the check to a shard of a run split by dataset (G2a, R-853); default all.
    """

    record = json.loads((root / study.contract["inherits"]["materialization_record"]).read_text(encoding="utf-8"))
    for dataset in study.datasets if datasets is None else datasets:
        files = materialized_files(study.training_contract, root, dataset)
        expected = record["datasets"][dataset]
        if files["train_sha256"] != expected["train"]["sha256"]:
            raise ValueError(f"training file of {dataset} differs from the materialization record")
        if files["fold_manifest_sha256"] != expected["fold_manifest"]["sha256"]:
            raise ValueError(f"fold manifest of {dataset} differs from the materialization record")


def boundary_axes(config: Mapping[str, Any], frozen: Mapping[str, list]) -> list[str]:
    """Axes whose value sits on an end of its frozen range (lock record, R-280)."""

    axes = []
    for axis, name in AXIS_FIELD.items():
        allowed = frozen[name]
        if len(allowed) < 2 or isinstance(allowed[0], str):
            continue
        if axis in CONTINUOUS:
            low, high = allowed
            if config[axis] <= low or config[axis] >= high:
                axes.append(axis)
        elif config[axis] in (min(allowed), max(allowed)):
            axes.append(axis)
    outputs = frozen.get("output_dims", ())  # R-629; only the capsule-dimension study searches it
    if len(outputs) > 1 and config["output_dim"] in (min(outputs), max(outputs)):
        axes.append("output_dim")
    return axes


def study_report(study: LocalStudy, dataset: str) -> dict[str, Any]:
    from .search import select_lock

    path = study.ledger_path(dataset)
    if not path.exists():
        return {"trials": 0}
    ledger = json.loads(path.read_text(encoding="utf-8"))
    states = [trial["state"] for trial in ledger["trials"]]
    report: dict[str, Any] = {
        "trials": len(states),
        "fits_completed": ledger["fits_completed"],
        **{state: states.count(state) for state in sorted(set(states))},
    }
    settings = study.settings(dataset)
    if len(states) == settings.trials and "running" not in states:
        lock = select_lock(ledger, settings.lock_delta)
        report["lock"] = {
            **lock,
            "boundary_axes": boundary_axes(lock["config"], study.frozen_space),
            "ledger_sha256": sha256_file(path),
        }
    return report
