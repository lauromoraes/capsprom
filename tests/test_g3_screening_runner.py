import csv
import hashlib
import json
import random
from pathlib import Path

import pytest
import yaml

from capsprom.data.common_training import materialize_common_training, read_build_records
from capsprom.g3_screening import (
    point_contract,
    prepare_screening_plan,
    run_screening_job,
    run_screening_queue,
)
from capsprom.canonical_neural import _canonical_training_config

ROOT = Path(__file__).resolve().parents[1]
POINT = {
    "id": "s00",
    "convolution_filters": 8,
    "convolution_kernel": 5,
    "primary_channels": 2,
    "primary_dim": 4,
    "primary_kernel": 5,
    "primary_stride": 3,
    "routing_iterations": 2,
    "routing_gradient_mode": "final_iteration",
    "learning_rate": 0.001,
    "batch_size": 16,
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_records(path: Path) -> None:
    rng = random.Random(7)
    partitions = ["test"] + [f"train:{fold}" for fold in range(5)]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["record_id", "record_index", "source_class", "label", "sequence", "group", "partition", "v3_partition", "n_loci"])
        index = 0
        for partition in partitions:
            for label in (0, 1):
                for _ in range(6):
                    sequence = "".join(rng.choice("ACGT") for _ in range(81))
                    source = "positive" if label else "negative_downstream"
                    writer.writerow([f"rec-{index}", index, source, label, sequence, f"g{index}", partition, "train", 1])
                    index += 1


def _workspace(tmp_path: Path, *, materialization_open: bool = True) -> tuple[Path, Path, Path]:
    records = tmp_path / "build" / "toy-dataset" / "records.csv"
    _write_records(records)
    contract = {
        "data": {
            "established": {
                "datasets": [{"dataset_id": "toy-dataset", "collection_id": "toy-collection", "records_sha256": _sha(records)}],
                "records_path_pattern": "build/<dataset_id>/records.csv",
            },
            "proposed": {"materialized_dataset_id": "<collection_id>.orig-common-v1", "materialized_root": "interim/common"},
        },
        "execution_gates": {"materialization_enabled": materialization_open},
    }
    contract_path = tmp_path / "configs" / "training.yaml"
    contract_path.parent.mkdir(parents=True)
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    config = {
        "inherits": {"training_contract": "configs/training.yaml", "training_contract_sha256": _sha(contract_path)},
        "data": {"training_folds": [1, 2, 3, 4], "validation_fold": 0},
        "sample": {
            "fixed_axes": {
                "output_capsules": 2,
                "output_dim": 4,
                "routing_mode": "dynamic",
                "decoder_mode": "disabled",
                "reconstruction_weight": 0.0,
            }
        },
        "training": {
            "runner_contract_version": 7,
            "device": "cpu",
            "seed": 42,
            "learning_rate_schedule": "fixed",
            "maximum_epochs": 2,
            "patience": 2,
        },
        "execution": {
            "tracking_uri": f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}",
            "experiment_name": "g3-screening-test",
        },
        "execution_gates": {"owner_config_approval": False, "screening_enabled": False},
        "configurations": [POINT, {**POINT, "id": "s01", "routing_iterations": 1}],
    }
    config_path = tmp_path / "configs" / "screening.yaml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return contract_path, config_path, tmp_path / "out"


def _release(tmp_path: Path, scope: dict, gates: dict) -> Path:
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump({"scope": scope, "execution_gates": gates}), encoding="utf-8")
    return path


def test_reader_checks_the_pinned_hash_and_partitions(tmp_path):
    records = tmp_path / "records.csv"
    _write_records(records)
    rows = read_build_records(records, _sha(records))
    assert len(rows) == 72 and {row.negative_family for row in rows} == {"positive", "negative_downstream"}
    with pytest.raises(ValueError, match="hash differs"):
        read_build_records(records, "0" * 64)
    records.write_text(records.read_text().replace("train:4", "train:5"), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown partition"):
        read_build_records(records, _sha(records))


def test_materialization_is_blocked_without_gate_or_exact_release(tmp_path):
    contract_path, _, _ = _workspace(tmp_path, materialization_open=False)
    with pytest.raises(ValueError, match="blocked"):
        materialize_common_training(contract_path, tmp_path)
    wrong = _release(tmp_path, {"training_contract_sha256": _sha(contract_path)}, {"materialization_enabled": True, "screening_enabled": True})
    with pytest.raises(ValueError, match="another gate"):
        materialize_common_training(contract_path, tmp_path, release_path=wrong)
    exact = _release(tmp_path, {"training_contract_sha256": _sha(contract_path)}, {"materialization_enabled": True})
    result = materialize_common_training(contract_path, tmp_path, release_path=exact)
    folder = tmp_path / "interim" / "common" / "toy-collection.orig-common-v1"
    folds = list(csv.DictReader((folder / "toy-collection.orig-common-v1.folds.csv").open()))
    assert result["release_sha256"] == _sha(exact)
    assert len(folds) == 60 and {row["fold"] for row in folds} == {"0", "1", "2", "3", "4"}


def test_point_contract_builds_the_listed_capsprom(tmp_path):
    _, config_path, _ = _workspace(tmp_path)
    config = yaml.safe_load(config_path.read_text())
    training = _canonical_training_config(point_contract(config, POINT), 42, tmp_path / "job")
    assert training.model_name == "capsprom_basic"
    assert training.capsule.convolution_filters == 8 and training.capsule.primary_stride == 3
    assert (training.batch_size, training.learning_rate, training.contract_version) == (16, 0.001, 7)


@pytest.mark.slow
def test_screening_runs_only_under_an_exact_release_and_resumes(tmp_path, monkeypatch):
    contract_path, config_path, output = _workspace(tmp_path)
    materialize_common_training(contract_path, tmp_path)
    plan = prepare_screening_plan(config_path, tmp_path, output)
    assert len(plan["jobs"]) == 2
    with pytest.raises(FileExistsError):
        prepare_screening_plan(config_path, tmp_path, output)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="blocked"):
        run_screening_job(config_path, tmp_path, output, "s00", "toy-collection.orig-common-v1")
    release = _release(tmp_path, {"screening_config_sha256": _sha(config_path)}, {"screening_enabled": True})
    first = run_screening_queue(config_path, tmp_path, output, release_path=release, limit=1)
    assert [job["status"] for job in first] == ["completed"]
    assert -1.0 <= first[0]["best_validation_mcc"] <= 1.0
    rest = run_screening_queue(config_path, tmp_path, output, release_path=release)
    assert [job["point_id"] for job in rest] == ["s01"]
    state = json.loads((output / "plan_state.json").read_text())
    assert state["completed_jobs"] == 2
    again = run_screening_job(config_path, tmp_path, output, "s00", "toy-collection.orig-common-v1", release_path=release)
    assert again["status"] == "completed"


def test_screening_never_lists_a_test_file(tmp_path):
    contract_path, config_path, output = _workspace(tmp_path)
    materialize_common_training(contract_path, tmp_path)
    plan = prepare_screening_plan(config_path, tmp_path, output)
    assert all(item["train_path"].endswith("-train.csv") for item in plan["datasets"])
    assert "test" not in json.dumps(plan["datasets"]).replace("-train.csv", "")


def test_real_screening_config_pins_the_current_contract():
    config = yaml.safe_load((ROOT / "configs" / "capsprom_g3_screening_v1.yaml").read_text())
    contract = yaml.safe_load((ROOT / config["inherits"]["training_contract"]).read_text())
    assert contract["data"]["proposed"]["materialized_dataset_id"] == "<collection_id>.orig-common-v1"
    assert point_contract(config, config["configurations"][0])["model"]["architecture"]["decoder_mode"] == "disabled"


def _two_build_contract(tmp_path: Path) -> tuple[dict, Path, Path]:
    first = tmp_path / "build_a" / "toy-a" / "records.csv"
    second = tmp_path / "build_b" / "toy-b" / "records.csv"
    _write_records(first)
    _write_records(second)
    contract = {
        "data": {
            "established": {
                "datasets": [
                    {"dataset_id": "toy-a", "collection_id": "toy-a", "build": "a", "records_sha256": _sha(first)},
                    {"dataset_id": "toy-b", "collection_id": "toy-b", "build": "b", "records_sha256": _sha(second)},
                ],
                "records_path_patterns": {
                    "a": "build_a/<dataset_id>/records.csv",
                    "b": "build_b/<dataset_id>/records.csv",
                },
            },
            "proposed": {"materialized_dataset_id": "<collection_id>.orig-common-v1", "materialized_root": "interim/v2"},
        },
        "execution_gates": {"materialization_enabled": True},
    }
    contract_path = tmp_path / "configs" / "training_v2.yaml"
    contract_path.parent.mkdir(parents=True, exist_ok=True)
    contract_path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    return contract, contract_path, second


def test_materializer_reads_each_entry_from_its_build(tmp_path):
    _, contract_path, _ = _two_build_contract(tmp_path)
    result = materialize_common_training(contract_path, tmp_path)
    assert set(result["datasets"]) == {"toy-a.orig-common-v1", "toy-b.orig-common-v1"}


def test_screened_entries_follow_the_pinned_subset(tmp_path):
    from capsprom.g3_screening import screened_entries

    contract, _, second = _two_build_contract(tmp_path)
    assert len(screened_entries({"data": {}}, contract)) == 2
    pinned = {"data": {"datasets_pinned": [{"dataset_id": "toy-b", "records_sha256": _sha(second)}]}}
    assert [entry["dataset_id"] for entry in screened_entries(pinned, contract)] == ["toy-b"]
    wrong = {"data": {"datasets_pinned": [{"dataset_id": "toy-b", "records_sha256": "0" * 64}]}}
    with pytest.raises(ValueError, match="differs"):
        screened_entries(wrong, contract)
    missing = {"data": {"datasets_pinned": [{"dataset_id": "toy-c", "records_sha256": "0" * 64}]}}
    with pytest.raises(ValueError, match="not in the training contract"):
        screened_entries(missing, contract)
