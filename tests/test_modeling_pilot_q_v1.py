import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.capsprom_efficient import efficient_parameter_count, lock_parameter_count, matched_primary_channels
from capsprom.neural_training import MODEL_ADAPTERS

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "modeling_pilot_q_v1.yaml"
LOCK_KEYS = ("convolution_filters", "convolution_kernel", "primary_channels", "primary_dim", "primary_kernel",
             "primary_stride", "routing_iterations", "routing_gradient_mode")
ARM_MODELS = {"Q1": "capsprom_effcaps_routing", "Q2": "capsprom_effcaps_primary", "Q3": "capsprom_effcaps",
              "Q4": "capsprom_effcaps_faithful"}


def _config() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@pytest.mark.parametrize("key", ["g3_study_contract", "g3_lock_record", "training_contract", "precedent"])
def test_pins_match(key):
    inputs = _config()["inputs"]
    assert hashlib.sha256((ROOT / inputs[key]).read_bytes()).hexdigest() == inputs[f"{key}_sha256"]


def test_gates_are_closed_and_nothing_is_confirmatory():
    config = _config()
    assert config["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                         "test_evaluation_enabled": False}
    assert config["contract"]["confirmatory_use_enabled"] is False
    assert config["promotion"]["scores_reported_as_performance"] == "never"


def test_design_follows_pilot_p_and_the_g3_training_rules():
    config = _config()
    design, precedent = config["design"], yaml.safe_load((ROOT / config["inputs"]["precedent"]).read_text())
    assert design["seeds"] == precedent["design"]["seeds"] and design["folds"] == precedent["design"]["folds"]
    assert design["fits"] == len(design["arms"]) * len(design["datasets"]) * 3 * 5 == 270
    assert config["promotion"]["delta_mcc"] == precedent["promotion"]["delta_mcc"]
    assert config["promotion"]["rule"].startswith(precedent["promotion"]["rule"])
    study = yaml.safe_load((ROOT / config["inputs"]["g3_study_contract"]).read_text())
    assert "maximum 50 epochs, patience 15" in design["training_rules"]
    assert (study["training"]["maximum_epochs"], study["training"]["patience"]) == (50, 15)
    for arm, model in ARM_MODELS.items():
        assert config["arms"][arm]["model_name"] == model and model in MODEL_ADAPTERS
    assert config["arms"]["Q3m"]["model_name"] == "capsprom_effcaps"


def test_arm_sizes_follow_the_locks():
    config = _config()
    locks = json.loads((ROOT / config["inputs"]["g3_lock_record"]).read_text())["datasets"]
    counts = config["parameter_matching"]["counts"]
    for dataset in config["design"]["datasets"]:
        lock = locks[dataset["dataset_id"]]
        assert lock["trial"] == dataset["lock_trial"]
        capsule = CapsPromConfig(**{k: lock["config"][k] for k in LOCK_KEYS}, decoder_mode="disabled")
        expected = {"Q0": lock_parameter_count(capsule)}
        expected.update({arm: efficient_parameter_count(model, capsule) for arm, model in ARM_MODELS.items()})
        channels = matched_primary_channels(capsule, config["parameter_matching"]["tolerance"])
        widened = CapsPromConfig(**{**capsule.__dict__, "primary_channels": channels})
        expected.update(Q3m=efficient_parameter_count("capsprom_effcaps", widened), Q3m_primary_channels=channels)
        assert counts[dataset["dataset_id"]] == expected
        assert expected["Q0"] == lock["parameters"]
