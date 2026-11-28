"""The stage-3 execution contract of the local G3 study and its lock record (R-305)."""

import json
from pathlib import Path

import yaml

from capsprom.data.common_training import materialized_dataset_id
from capsprom.data.loading import sha256_file
from capsprom.g3_local import AXIS_FIELD, CONTINUOUS, boundary_axes

CONTRACT = Path("configs/capsprom_g3_local_final_v1.yaml")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_pins_match_the_files_they_name() -> None:
    inherits = _load(CONTRACT)["inherits"]
    for key in ("study_contract", "lock_record", "frozen_space", "training_contract", "materialization_record"):
        assert sha256_file(Path(inherits[key])) == inherits[f"{key}_sha256"], key
    study = _load(Path(inherits["study_contract"]))["inherits"]
    for key in ("frozen_space", "training_contract", "materialization_record"):
        assert inherits[f"{key}_sha256"] == study[f"{key}_sha256"], key


def test_lock_record_holds_one_rule_b_lock_per_dataset_inside_the_frozen_space() -> None:
    inherits = _load(CONTRACT)["inherits"]
    record = json.loads(Path(inherits["lock_record"]).read_text(encoding="utf-8"))
    assert record["study_contract_sha256"] == inherits["study_contract_sha256"]
    assert record["test_partitions_read"] is False
    training = _load(Path(inherits["training_contract"]))
    datasets = [materialized_dataset_id(training, entry) for entry in training["data"]["established"]["datasets"]]
    assert list(record["datasets"]) == datasets
    frozen = _load(Path(inherits["frozen_space"]))["frozen_space"]
    for dataset, lock in record["datasets"].items():
        assert lock["trials"] == 50 and lock["completed"] + lock["pruned"] + lock["failed"] == 50, dataset
        assert lock["value"] >= lock["best_value"] - 0.01, dataset
        assert lock["parameters"] <= lock["best_parameters"], dataset
        assert lock["trial"] in lock["eligible_trials"], dataset
        for axis, field in AXIS_FIELD.items():
            value, allowed = lock["config"][axis], frozen[field]
            if axis in CONTINUOUS:
                assert allowed[0] <= value <= allowed[1], (dataset, axis)
            else:
                assert value in allowed, (dataset, axis)
        assert lock["boundary_axes"] == boundary_axes(lock["config"], frozen), dataset


def test_plan_matches_the_study_contract() -> None:
    contract = _load(CONTRACT)
    study = _load(Path(contract["inherits"]["study_contract"]))
    assert contract["epoch_selection"]["seeds"] == study["final_fits"]["seeds"]
    assert contract["epoch_selection"]["maximum_epochs"] == study["training"]["maximum_epochs"]
    assert contract["epoch_selection"]["patience"] == study["training"]["patience"]
    assert contract["epoch_selection"]["rule"].split()[0] == study["training"]["epoch_rule"]
    assert study["cost_estimate"]["final_fits"].startswith("2160")
    assert contract["plan"]["total_fits"].startswith("2160")


def test_design_approval_keeps_every_execution_gate_closed() -> None:
    contract = _load(CONTRACT)
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert (contract["contract"]["approved_by"], contract["contract"]["approval_log"]) == ("project_owner", "R-306")
    gates = contract["execution_gates"]
    assert gates.pop("owner_contract_approval") is True
    assert not any(gates.values())
    assert contract["data"]["test_partitions_read"] is False
