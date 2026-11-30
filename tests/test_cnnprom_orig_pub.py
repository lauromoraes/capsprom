"""CNNProm orig-pub replay (R-348) on synthetic FASTA files; no test row of any real file is scored."""

import hashlib
import json
import random
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import cnnprom_orig_pub as replay_module

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/cnnprom_orig_pub_replay_v1.yaml"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_split_rule_is_stratified_disjoint_and_seeded():
    labels = [1] * 839 + [0] * 3000
    split = replay_module.split_indices(labels, 13)
    assert {part: len(rows) for part, rows in split.items()} == {"train": 2687, "validation": 384, "test": 768}
    assert sum(labels[i] for i in split["test"]) == 168 and sum(labels[i] for i in split["validation"]) == 84
    assert sorted(split["train"] + split["validation"] + split["test"]) == list(range(len(labels)))
    assert split == replay_module.split_indices(labels, 13) and split != replay_module.split_indices(labels, 29)


def test_the_real_contract_is_closed():
    replay = replay_module.load_replay(CONTRACT, ROOT)
    assert replay.datasets == ("cnnprom-ecoli-sigma70.orig-pub-v1", "cnnprom-bacillus-subtilis.orig-pub-v1")
    assert len(replay.seeds) == 10
    for gate in ("split_materialization_enabled", "training_enabled", "test_evaluation_enabled"):
        with pytest.raises(ValueError, match="closed in the contract"):
            replay.gate(gate, None)


def _fasta(path: Path, count: int, motif: str, seed: int) -> None:
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i in range(count):
        sequence = "".join(rng.choice("ACGT") for _ in range(40)) + motif + "".join(rng.choice("acgt") for _ in range(35))
        lines += [f">r{i}", sequence]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _synthetic(tmp_path: Path, **training) -> replay_module.Replay:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    datasets = {}
    for index, (name, entry) in enumerate(contract["datasets"].items()):
        files = {}
        for role, count, motif in (("positive", 30, "TATAAT"), ("negative", 50, "GCGCGC")):
            path = tmp_path / "raw" / f"{index}-{role}.fa"
            _fasta(path, count, motif, index * 10 + count)
            files[role] = {"path": path.relative_to(tmp_path).as_posix(), "sha256": _sha(path), "records": count}
        datasets[name] = {**entry, "files": files}
    contract["datasets"] = datasets
    contract["replication"]["seeds"] = [13, 42]
    contract["training"].update(device="cpu", **training)
    contract["execution_gates"].update(
        split_materialization_enabled=True, training_enabled=True, test_evaluation_enabled=True)  # fmt: skip
    path = tmp_path / "configs" / "replay.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    return replay_module.load_replay(path, tmp_path)


def _fake_fit(replay, job, split, sequences, labels):
    assert not set(split["test"]) & set(split["train"] + split["validation"])
    checkpoint = replay.job_dir(job["dataset"], job["seed"]) / "best.pt"
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    checkpoint.write_text(f"{job['dataset']}-{job['seed']}")
    return {"best_epoch": 3, "epochs_completed": 5, "best_validation_accuracy": 1.0, "checkpoint_sha256": _sha(checkpoint)}


def _predict(replay, job, sequences):
    return np.array([int("TATAAT" in s) for s in sequences])


def test_stages_resume_and_report(tmp_path):
    replay = _synthetic(tmp_path)
    with pytest.raises(ValueError, match="every job must be trained"):
        replay_module.run_test(replay, _predict)
    plan = replay_module.materialize_splits(replay)
    assert {job["status"] for job in plan["jobs"]} == {"split"}
    split = json.loads(replay.split_path("cnnprom-ecoli-sigma70.orig-pub-v1", 13).read_text())
    assert split["rows"] == 80 and len(split["indices"]["test"]) == 16
    plan = replay_module.run_training(replay, _fake_fit, max_jobs=3)
    assert [job["status"] for job in plan["jobs"]] == ["trained"] * 3 + ["split"]
    replay_module.run_training(replay, _fake_fit)
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    report = replay_module.run_test(replay, _predict, tracking_uri=uri)
    ecoli = report["datasets"]["cnnprom-ecoli-sigma70.orig-pub-v1"]["metrics"]
    assert ecoli["sensitivity"]["max"] == 1.0 and ecoli["sensitivity"]["reproduced"] is False
    bacillus = report["datasets"]["cnnprom-bacillus-subtilis.orig-pub-v1"]["metrics"]
    assert bacillus["matthews_correlation_coefficient"]["published"] == 0.86
    assert report["comparability"] == "not_comparable_with_common_protocol"
    plan = json.loads(replay.plan_path.read_text())
    assert all(job["status"] == "tested" and job["run_id"] for job in plan["jobs"])


def test_a_changed_split_or_checkpoint_stops_the_run(tmp_path):
    replay = _synthetic(tmp_path)
    replay_module.materialize_splits(replay)
    path = replay.split_path("cnnprom-ecoli-sigma70.orig-pub-v1", 13)
    path.write_text(path.read_text().replace('"seed": 13', '"seed": 14'))
    with pytest.raises(ValueError, match="missing or changed"):
        replay_module.run_training(replay, _fake_fit)
    other = _synthetic(tmp_path / "other")
    replay_module.materialize_splits(other)
    replay_module.run_training(other, _fake_fit)
    (other.job_dir("cnnprom-ecoli-sigma70.orig-pub-v1", 42) / "best.pt").write_text("tampered")
    with pytest.raises(ValueError, match="checkpoint differs"):
        replay_module.run_test(other, _predict, tracking_uri=f"sqlite:///{(tmp_path / 'm.db').as_posix()}")


def test_a_changed_raw_file_is_refused(tmp_path):
    replay = _synthetic(tmp_path)
    (tmp_path / "raw" / "0-positive.fa").write_text(">x\n" + "A" * 81 + "\n")
    with pytest.raises(ValueError, match="pinned SHA-256"):
        replay_module.materialize_splits(replay)


def test_real_fit_selects_the_earliest_epoch_of_best_validation_accuracy(tmp_path):
    replay = _synthetic(tmp_path, maximum_epochs=4, patience=4)
    replay_module.materialize_splits(replay)
    plan = replay_module.run_training(replay, max_jobs=1)
    job = plan["jobs"][0]
    config = replay_module.training_config(replay, job["dataset"], job["seed"])
    assert config.selection_metric == "validation_accuracy" and config.model_name == "cnnprom_layered"
    state = json.loads(config.state_path.read_text())
    accuracies = [epoch["validation_accuracy"] for epoch in state["history"]]
    assert job["best_epoch"] == int(np.argmax(accuracies)) + 1
    assert job["best_validation_accuracy"] == max(accuracies)
    assert state["contract"]["selection_metric"] == "validation_accuracy"
    predictions = replay_module.checkpoint_predict(replay, job, ["A" * 81, "C" * 81])
    assert predictions.shape == (2,)


def test_default_selection_metric_leaves_existing_contract_hashes(tmp_path):
    from capsprom.neural_training import _serializable_contract

    replay = _synthetic(tmp_path)
    config = replay_module.training_config(replay, replay.datasets[0], 13)
    import dataclasses

    assert "selection_metric" not in _serializable_contract(dataclasses.replace(config, selection_metric="validation_mcc"))
    with pytest.raises(ValueError, match="selection_metric"):
        dataclasses.replace(config, selection_metric="validation_loss")


def test_script_reports_without_reading_test_rows(tmp_path):
    import importlib.util

    replay = _synthetic(tmp_path)
    spec = importlib.util.spec_from_file_location("run_replay", ROOT / "scripts/run_cnnprom_orig_pub_replay.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.main(["split", "--contract", "configs/replay.yaml"], root=tmp_path)
    assert result["jobs"] == {"split": 4} and result["replay_contract_sha256"] == replay.sha256


def test_an_unapproved_contract_opens_no_gate(tmp_path):
    import dataclasses

    replay = _synthetic(tmp_path)
    contract = {**replay.contract, "execution_gates": {**replay.contract["execution_gates"], "owner_contract_approval": False}}
    with pytest.raises(ValueError, match="not approved"):
        replay_module.materialize_splits(dataclasses.replace(replay, contract=contract))
