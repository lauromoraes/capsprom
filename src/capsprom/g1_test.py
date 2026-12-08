"""Test scoring of the local G1 (CNNProm) final models, the E3 comparator of the G3 locks.

Stage `test` of the three G1 execution contracts (configs/g1_local_cnnprom_usual_v1.yaml and the
two Table 2 contracts), opened only by a release that opens `external_test_enabled` of one
contract alone. It trains nothing. It reuses the scoring, prediction files, plan state, and report
of capsprom.g3_test unchanged, so the G1 and G3 reports are read the same way: strategy A (the
final model of each seed) and sensitivity C (the mean positive score of the five inner-fold best
checkpoints, R-189), with the homology-group bootstrap of protocol v6 and the rule (ii)
sensitivity. Only the checkpoint layout of capsprom.canonical_neural and the CNNProm predictor
differ.

The G1 plan records the final checkpoint hashes but not the fold ones; `fold_checkpoint_hashes`
hashes the fold checkpoints on the host before any test file is there, and the release pins that
manifest. Nothing here may feed back into a lock, an epoch, a threshold, or any other choice.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import yaml

from . import g3_test
from .data.loading import sha256_file
from .recon_global import check_release

GATE = "external_test_enabled"
CONTRACT_KEY = "execution_contract_sha256"


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _fold_key(dataset: str, seed: int, fold: int) -> str:
    return f"{dataset}/seed-{seed}/fold-{fold}"


@dataclass(frozen=True)
class G1TestStage(g3_test.TestStage):
    fold_hashes: Mapping[str, str] = field(default_factory=dict)  # _fold_key -> SHA-256 of best.pt

    def checkpoints(self, dataset: str, seed: int, strategy: str) -> list[tuple[Path, str]]:
        """Checkpoint paths of one score job: the final-fit hash from the plan, fold hashes from the manifest."""

        jobs = [j for j in self.final_plan["jobs"] if (j["dataset_id"], j["seed"]) == (dataset, seed)]
        root = self.final_root / "jobs" / dataset / f"seed-{seed}"
        if strategy == "A":
            job = next(j for j in jobs if j["stage"] == "final_fit")
            if job["status"] != "completed_final_fit_training":
                raise ValueError(f"no final model for {dataset} seed {seed}")
            return [(root / "final-fit" / "best.pt", job["checkpoint_sha256"])]
        folds = sorted((j for j in jobs if j["stage"] == "inner_fold"), key=lambda j: j["fold"])
        if [j["fold"] for j in folds] != list(range(5)) or any(j["status"] != "completed" for j in folds):
            raise ValueError(f"the five fold checkpoints of {dataset} seed {seed} are not all completed")
        return [(root / f"fold-{k}" / "best.pt", self.fold_hashes[_fold_key(dataset, seed, k)]) for k in range(5)]


def fold_checkpoint_hashes(contract_path: Path, output_dir: Path) -> dict[str, Any]:
    """Hash every inner-fold best checkpoint of a completed G1 plan; reads no evaluation file."""

    contract = _load(contract_path)
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["protocol_sha256"] != sha256_file(contract_path):
        raise ValueError("the G1 plan belongs to another contract")
    hashes = {}
    for job in plan["jobs"]:
        if job["stage"] != "inner_fold":
            continue
        if job["status"] != "completed":
            raise ValueError(f"inner fold not completed: {job['dataset_id']} seed {job['seed']} fold {job['fold']}")
        path = output_dir / "jobs" / job["dataset_id"] / f"seed-{job['seed']}" / f"fold-{job['fold']}" / "best.pt"
        hashes[_fold_key(job["dataset_id"], job["seed"], job["fold"])] = sha256_file(path)
    return {
        "contract": contract["protocol"]["name"],
        "contract_sha256": plan["protocol_sha256"],
        "plan_sha256": sha256_file(output_dir / "plan_state.json"),
        "checkpoints": dict(sorted(hashes.items())),
    }


def load_g1_test_stage(contract_path: Path, root: Path, release_path: Path | None, output_dir: Path) -> G1TestStage:
    """Check the release and every pin it names; the contract alone never opens this stage."""

    if release_path is None:
        raise ValueError("the G1 test stage needs its release, which pins the protocol execution successor")
    contract_sha256 = sha256_file(contract_path)
    release_sha256 = check_release(release_path, CONTRACT_KEY, contract_sha256, GATE)
    contract, scope = _load(contract_path), _load(release_path)["scope"]
    protocol = contract["protocol"]
    if scope["materialization_record_sha256"] != protocol["materialization_record_sha256"]:
        raise ValueError("the release pins another materialization record")
    plan_path = output_dir / "plan_state.json"
    if not plan_path.exists() or sha256_file(plan_path) != scope["final_fit_plan_sha256"]:
        raise ValueError("the G1 plan state differs from the one the release pins")
    manifest_path = root / scope["fold_checkpoint_manifest"]
    if sha256_file(manifest_path) != scope["fold_checkpoint_manifest_sha256"]:
        raise ValueError("the fold checkpoint manifest differs from the release pin")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (manifest["contract_sha256"], manifest["plan_sha256"]) != (contract_sha256, scope["final_fit_plan_sha256"]):
        raise ValueError("the fold checkpoint manifest belongs to another contract or plan")
    seeds = tuple(int(s) for s in contract["replication"]["seeds"])
    if [int(s) for s in scope["seeds"]] != list(seeds):
        raise ValueError("the release seeds differ from the G1 contract")
    datasets = tuple(protocol["dataset_ids"])
    if list(scope["dataset_ids"]) != list(datasets):
        raise ValueError("the release datasets differ from the G1 contract")
    uncertainty = g3_test.open_protocol(root, scope)
    record = json.loads((root / protocol["materialization_record"]).read_text(encoding="utf-8"))
    if sha256_file(root / protocol["materialization_record"]) != protocol["materialization_record_sha256"]:
        raise ValueError("the materialization record differs from the G1 contract")
    folder = root / protocol["dataset_root"]
    panels = {d: (folder / d / record["datasets"][d]["test"]["file"], record["datasets"][d]["test"]["sha256"])
              for d in datasets}  # fmt: skip
    from .data.common_training import materialized_dataset_id

    training = _load(root / protocol["training_contract"])
    entries = training["data"]["established"]["datasets"]
    scopes = {materialized_dataset_id(training, e): e["analysis_scope"] for e in entries}
    ids = {e["dataset_id"]: materialized_dataset_id(training, e) for e in entries}
    removed, expected = g3_test.load_rule_ii(root, scope, ids)
    removed = frozenset(r for r in removed if any(r.startswith(f"{d.removesuffix('.orig-common-v1')}:") for d in datasets))
    expected = {d: counts for d, counts in expected.items() if d in datasets}
    if len(removed) != sum(p + n for p, n in expected.values()):
        raise ValueError("the rule (ii) records of these datasets do not match the audit counts")
    tracking = contract.get("tracking", {}).get("tracking_uri")
    return G1TestStage(
        contract_sha256=contract_sha256,
        release_sha256=release_sha256,
        datasets=datasets,
        scopes={d: scopes[d] for d in datasets},
        seeds=seeds,
        locks={d: {"config": {}} for d in datasets},  # the architecture is the contract's, one per contract
        final_plan=json.loads(plan_path.read_text(encoding="utf-8")),
        final_root=output_dir,
        panels=panels,
        uncertainty=uncertainty,
        rule_ii_removed=removed,
        rule_ii_expected=expected,
        tracking_uri=None if tracking is None else tracking.replace(
            "sqlite:///outputs/", f"sqlite:///{(root / 'outputs').as_posix()}/"),
        experiment=f"{protocol['name']}-test",
        model=str(contract["model"]["name"]),
        fold_hashes=manifest["checkpoints"],
    )


def cnnprom_predictor(contract: Mapping[str, Any], *, device: str) -> g3_test.Predict:
    """Promoter score (sigmoid over sigmoid sum) and the raw-score argmax, ties to class 0, of one checkpoint."""

    from .canonical_neural import _canonical_training_config
    from .neural_training import predict_cnnprom_checkpoint

    def predict(path: Path, config: Mapping[str, Any], seed: int, sequences: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
        settings = dataclasses.replace(_canonical_training_config(contract, seed, path.parent), device=device)
        scores, decisions = predict_cnnprom_checkpoint(list(sequences), settings)
        return np.asarray(scores, dtype=float), np.asarray(decisions, dtype=int)

    return predict
