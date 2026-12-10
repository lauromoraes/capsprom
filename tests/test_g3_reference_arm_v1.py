"""CapsProm reference arm (E5) on the G3 refit v3 protocol: configs/capsprom_g3_reference_arm_v1.yaml."""

import json
from pathlib import Path

import pytest
import yaml

from capsprom import g3_final
from capsprom.canonical_neural import _canonical_training_config
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "configs/capsprom_g3_reference_arm_v1.yaml"
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
PUBLISHED = ROOT / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml"
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _engine(config: dict, job: Path):
    return _canonical_training_config(model_contract("capsprom", config, TRAINING), 13, job)


def test_the_config_is_the_published_reference():
    published = _load(PUBLISHED)
    architecture, training = published["model"]["architecture"], published["training"]
    config = _load(REF)["reference_arm"]["config"]
    for key in g3_final.REFERENCE_CAPSULE_KEYS:
        assert config[key] == architecture[key], key
    assert config["batch_size"] == training["batch_size"] and config["learning_rate"] == training["learning_rate"]
    assert architecture["routing_mode"] == "dynamic" and architecture["decoder_mode"] == "disabled"


def test_the_contract_keeps_the_v3_protocol_and_pairs_by_seed():
    ref, v3 = _load(REF), _load(V3)
    assert "changes_from_v1" not in ref  # published form: no F1, no SB2
    assert ref["epoch_selection"]["seeds"] == v3["epoch_selection"]["seeds"]
    for key in ("maximum_epochs", "patience"):
        assert ref["epoch_selection"][key] == v3["epoch_selection"][key]
    for key in ("study_contract", "lock_record", "training_contract", "materialization_record"):
        assert ref["inherits"][f"{key}_sha256"] == v3["inherits"][f"{key}_sha256"]
    assert ref["inherits"]["g3_counterpart_sha256"] == g3_final.sha256_file(V3)
    assert ref["inherits"]["reference_configuration_sha256"] == g3_final.sha256_file(PUBLISHED)
    assert [gate for gate, open_ in ref["execution_gates"].items() if open_] == ["owner_contract_approval"]


def test_every_lock_becomes_the_same_reference_engine_config(tmp_path):
    adjust = g3_final.training_adjust(_load(REF))
    expected = _engine(_load(REF)["reference_arm"]["config"], tmp_path)
    for lock in json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"].values():
        assert adjust(_engine(lock["config"], tmp_path)) == expected


def test_the_contract_refuses_a_lock_change_and_another_form():
    contract = _load(REF)
    contract["changes_from_v1"] = _load(V3)["changes_from_v1"]
    with pytest.raises(ValueError, match="no lock change"):
        g3_final.training_adjust(contract)
    contract = _load(REF)
    contract["reference_arm"]["form"] = "f1"
    with pytest.raises(ValueError, match="published"):
        g3_final.training_adjust(contract)


@pytest.mark.parametrize("stage_name, gate", [("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")])
def test_each_release_targets_the_contract_and_opens_its_gate_alone(stage_name, gate):
    release_path = ROOT / f"configs/capsprom_g3_reference_arm_v1_{stage_name}_release_v1.yaml"
    release = _load(release_path)
    assert release["scope"]["final_contract_sha256"] == g3_final.sha256_file(REF)
    assert release["release"]["status"] == "authorized"  # R-865
    stage = g3_final.load_final_stage(REF, ROOT, check_ledgers=False)
    assert stage.output_root == ROOT / "outputs/capsprom_g3_reference_arm_v1"
    stage.gate(gate, release_path)
    other = "final_fits_enabled" if gate == "epoch_selection_enabled" else "epoch_selection_enabled"
    with pytest.raises(ValueError, match="does not open"):
        stage.gate(other, release_path)


def test_the_test_release_pins_the_contract_and_the_final_release_and_opens_only_the_test_gate():
    release_path = ROOT / "configs/capsprom_g3_reference_arm_v1_test_release_v1.yaml"
    scope = _load(release_path)["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(REF)
    final = ROOT / "configs/capsprom_g3_reference_arm_v1_final_release_v1.yaml"
    assert scope["final_fit_release_sha256"] == g3_final.sha256_file(final)
    stage = g3_final.load_final_stage(REF, ROOT, check_ledgers=False)
    stage.gate("test_evaluation_enabled", release_path)
    for other in ("epoch_selection_enabled", "final_fits_enabled"):
        with pytest.raises(ValueError, match="does not open"):
            stage.gate(other, release_path)
