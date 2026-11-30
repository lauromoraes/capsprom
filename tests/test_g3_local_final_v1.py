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


# The stage-3 driver (capsprom.g3_final) with stand-in fits; no model is trained here.

import dataclasses  # noqa: E402
import statistics  # noqa: E402

import pytest  # noqa: E402

from capsprom import g3_final  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _stage(tmp_path: Path, datasets: int = 2) -> g3_final.FinalStage:
    stage = g3_final.load_final_stage(ROOT / CONTRACT, ROOT, check_ledgers=False)
    study = dataclasses.replace(stage.study, datasets=stage.study.datasets[:datasets])
    return dataclasses.replace(stage, study=study, output_root=tmp_path / "out")


def _inner(config, dataset, seed, fold):
    return {"best_validation_mcc": 0.5 + 0.01 * fold, "best_epoch": 1 + (seed + 3 * fold) % 7,
            "epochs_completed": 20, "checkpoint_sha256": f"{dataset}-{seed}-{fold}", "run_id": "r"}  # fmt: skip


def _final(config, dataset, seed, epochs, provenance):
    assert provenance["rule"] == "lower_median_fold_best_epoch"
    return {"checkpoint_sha256": f"{dataset}-{seed}-{epochs}", "training_state_sha256": "s",
            "training_rows": 10, "run_id": "f"}  # fmt: skip


def test_stage_loads_the_36_locks_and_the_run_seeds() -> None:
    stage = g3_final.load_final_stage(ROOT / CONTRACT, ROOT, check_ledgers=False)
    assert len(stage.locks) == 36 and list(stage.locks) == list(stage.study.datasets)
    assert stage.seeds == (13, 29, 42, 71, 101, 137, 173, 211, 251, 293)
    assert stage.output_root == ROOT / "outputs" / "capsprom_g3_local_final_v1"


def test_stage_refuses_a_changed_pin_and_a_missing_or_changed_ledger(tmp_path: Path) -> None:
    contract = _load(CONTRACT)
    contract["inherits"]["lock_record_sha256"] = "0" * 64
    changed = tmp_path / CONTRACT.name
    changed.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="pinned file hash"):
        g3_final.load_final_stage(changed, ROOT, check_ledgers=False)
    stage = g3_final.load_final_stage(ROOT / CONTRACT, ROOT, check_ledgers=False)
    if not stage.study.ledger_path(stage.study.datasets[0]).exists():
        with pytest.raises(FileNotFoundError):
            g3_final.load_final_stage(ROOT / CONTRACT, ROOT)


def test_gates_are_closed_and_open_only_through_a_release_of_one_gate(tmp_path: Path) -> None:
    stage = _stage(tmp_path)
    for gate in ("epoch_selection_enabled", "final_fits_enabled"):
        with pytest.raises(ValueError, match="no release"):
            stage.gate(gate, None)
    release = {"scope": {"final_contract_sha256": stage.sha256},
               "execution_gates": {"epoch_selection_enabled": True, "final_fits_enabled": False}}  # fmt: skip
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert stage.gate("epoch_selection_enabled", path) == sha256_file(path)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("final_fits_enabled", path)
    release["execution_gates"]["final_fits_enabled"] = True
    path.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        stage.gate("epoch_selection_enabled", path)


def test_plan_runs_in_order_resumes_and_selects_the_lower_median_epoch(tmp_path: Path) -> None:
    whole = g3_final.run_epoch_selection(_stage(tmp_path / "a"), _inner)
    stage = _stage(tmp_path / "b")
    for _ in range(30):
        plan = g3_final.run_epoch_selection(stage, _inner, max_fits=7)
    assert plan["jobs"] == whole["jobs"]
    assert len(plan["jobs"]) == 2 * 10 * 6 and plan["test_partitions_read"] is False
    finals = [job for job in plan["jobs"] if job["stage"] == "final_fit"]
    assert {job["status"] for job in finals} == {"ready_for_final_fit"}
    for job in finals:
        folds = [j for j in plan["jobs"] if j["stage"] == "inner_fold" and (j["dataset"], j["seed"]) == (job["dataset"], job["seed"])]
        assert job["fold_best_epochs"] == [j["best_epoch"] for j in folds]
        assert job["selected_epoch"] == statistics.median_low(job["fold_best_epochs"])
    done = g3_final.run_final_fits(stage, _final)
    assert {job["status"] for job in done["jobs"] if job["stage"] == "final_fit"} == {"completed_final_fit_training"}
    report = g3_final.plan_report(done)
    assert report["counts"] == {"inner_fold:completed": 100, "final_fit:completed_final_fit_training": 20}


def test_final_fits_wait_for_their_folds_and_a_failure_stops_and_resumes(tmp_path: Path) -> None:
    stage = _stage(tmp_path, datasets=1)
    g3_final.run_epoch_selection(stage, _inner, max_fits=4)
    assert g3_final.run_final_fits(stage, _final)["jobs"][5]["status"] == "blocked_pending_epoch_selection"

    def broken(config, dataset, seed, fold):
        raise RuntimeError("CUDA out of memory")

    with pytest.raises(RuntimeError):
        g3_final.run_epoch_selection(stage, broken)
    plan = json.loads(stage.plan_path.read_text(encoding="utf-8"))
    assert plan["jobs"][4]["error"].startswith("RuntimeError") and plan["jobs"][4]["attempts"] == 1
    plan = g3_final.run_epoch_selection(stage, _inner, max_fits=1)
    assert plan["jobs"][4]["status"] == "completed" and plan["jobs"][4]["attempts"] == 2
    assert plan["jobs"][5]["status"] == "ready_for_final_fit"


def test_plan_of_another_contract_is_refused(tmp_path: Path) -> None:
    stage = _stage(tmp_path, datasets=1)
    g3_final.run_epoch_selection(stage, _inner, max_fits=1)
    with pytest.raises(ValueError, match="another stage-3 contract"):
        g3_final.run_epoch_selection(dataclasses.replace(stage, sha256="0" * 64), _inner)


EPOCHS_RELEASE = Path("configs/capsprom_g3_local_final_v1_epochs_release_v1.yaml")


def test_epoch_release_targets_this_contract_and_opens_only_epoch_selection(tmp_path: Path) -> None:
    release = _load(EPOCHS_RELEASE)
    scope = release["scope"]
    contract = _load(CONTRACT)
    assert scope["final_contract_sha256"] == sha256_file(CONTRACT)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    assert scope["seeds"] == contract["epoch_selection"]["seeds"]
    assert scope["maximum_fits"].startswith("1800")
    assert set(release["execution_gates"]) == {"epoch_selection_enabled", "final_fits_enabled", "test_evaluation_enabled"}
    stage = _stage(tmp_path)
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert not any(release["execution_gates"].values())
        with pytest.raises(ValueError, match="does not open"):
            stage.gate("epoch_selection_enabled", ROOT / EPOCHS_RELEASE)
        release["execution_gates"]["epoch_selection_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        stage.gate("epoch_selection_enabled", opened)
        with pytest.raises(ValueError, match="does not open"):
            stage.gate("final_fits_enabled", opened)
    else:
        assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["epoch_selection_enabled"]
        stage.gate("epoch_selection_enabled", ROOT / EPOCHS_RELEASE)


FINAL_RELEASE = Path("configs/capsprom_g3_local_final_v1_final_release_v1.yaml")


def test_final_release_targets_this_contract_and_opens_only_final_fits(tmp_path: Path) -> None:
    release = _load(FINAL_RELEASE)
    scope = release["scope"]
    contract = _load(CONTRACT)
    assert scope["final_contract_sha256"] == sha256_file(CONTRACT)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    assert scope["epoch_selection_release_sha256"] == sha256_file(EPOCHS_RELEASE)
    assert scope["seeds"] == contract["epoch_selection"]["seeds"]
    assert scope["maximum_final_fits"].startswith("360")
    assert set(release["execution_gates"]) == {"epoch_selection_enabled", "final_fits_enabled", "test_evaluation_enabled"}
    stage = _stage(tmp_path)
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert not any(release["execution_gates"].values())
        with pytest.raises(ValueError, match="does not open"):
            stage.gate("final_fits_enabled", ROOT / FINAL_RELEASE)
        release["execution_gates"]["final_fits_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        stage.gate("final_fits_enabled", opened)
        with pytest.raises(ValueError, match="does not open"):
            stage.gate("epoch_selection_enabled", opened)
    else:
        assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["final_fits_enabled"]
        stage.gate("final_fits_enabled", ROOT / FINAL_RELEASE)


TEST_RELEASE = Path("configs/capsprom_g3_local_final_v1_test_release_v1.yaml")


def test_test_release_draft_pins_the_final_fits_and_keeps_every_gate_closed(tmp_path: Path) -> None:
    release = _load(TEST_RELEASE)
    scope = release["scope"]
    contract = _load(CONTRACT)
    assert scope["final_contract_sha256"] == sha256_file(CONTRACT)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    assert scope["final_fit_release_sha256"] == sha256_file(FINAL_RELEASE)
    assert scope["materialization_record_sha256"] == sha256_file(ROOT / scope["materialization_record"])
    assert scope["evaluation_protocol_execution_sha256"] == sha256_file(ROOT / scope["evaluation_protocol_execution"])
    assert scope["seeds"] == contract["epoch_selection"]["seeds"]
    record = json.loads((ROOT / scope["materialization_record"]).read_text(encoding="utf-8"))
    assert len(record["datasets"]) == 36 and all("test" in entry for entry in record["datasets"].values())
    assert set(release["execution_gates"]) == {"epoch_selection_enabled", "final_fits_enabled", "test_evaluation_enabled"}
    assert release["release"]["status"] == "draft_pending_owner_authorization"
    assert not any(release["execution_gates"].values())
    stage = _stage(tmp_path)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("test_evaluation_enabled", ROOT / TEST_RELEASE)
    release["execution_gates"]["test_evaluation_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    stage.gate("test_evaluation_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("final_fits_enabled", opened)
