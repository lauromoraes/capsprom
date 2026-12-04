import hashlib
import json
from pathlib import Path

import yaml

from capsprom.modeling_pilot_q import lock_capsule
from capsprom.models.capsprom_efficient import efficient_parameter_count

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "modeling_pilot_t_v1.yaml"
ARM_MODELS = {"T0": "capsprom_effcaps_pool_gain", "T1": "capsprom_effcaps_entmax", "T2": "capsprom_effcaps_shared",
              "T3": "sparsecapsprom", "T4": "sparsecapsprom_rank2", "T5": "capsprom_effcaps_rank2"}  # fmt: skip


def _contract() -> dict:
    return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))


def test_pins_match_the_files() -> None:
    inputs = _contract()["inputs"]
    for key, path in inputs.items():
        if key.endswith("_sha256") or key == "partitions":
            continue
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == inputs[f"{key}_sha256"], key


def test_arms_fits_and_doubled_rates() -> None:
    config = _contract()
    design = config["design"]

    assert design["arms"] == list(ARM_MODELS)
    assert {arm: spec["model_name"] for arm, spec in config["arms"].items()} == ARM_MODELS
    per_arm = len(design["datasets"]) * len(design["seeds"]) * len(design["folds"])
    assert design["fits"] == len(design["arms"]) * per_arm == 270
    record = json.loads((ROOT / config["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))
    for entry in design["datasets"]:
        lock = record["datasets"][entry["dataset_id"]]
        assert lock["trial"] == entry["lock_trial"]
        assert lock["config"]["learning_rate"] == entry["lock_learning_rate"]
        assert lock["config"]["batch_size"] == entry["batch_size"]
        assert abs(entry["learning_rate"] - 2 * entry["lock_learning_rate"]) < 1e-12


def test_parameter_counts_equal_the_models_at_each_lock() -> None:
    config = _contract()
    record = json.loads((ROOT / config["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))
    for dataset, counts in config["parameter_matching"]["counts"].items():
        lock = record["datasets"][dataset]
        capsule = lock_capsule(lock["config"])
        assert counts["Q0"] == lock["parameters"], dataset
        for arm, model_name in ARM_MODELS.items():
            assert counts[arm] == efficient_parameter_count(model_name, capsule), (dataset, arm)


def test_approved_with_execution_closed() -> None:
    config = _contract()
    assert config["contract"]["status"] == "design_approved_execution_blocked"
    assert config["contract"]["confirmatory_use_enabled"] is False
    assert config["execution_gates"] == {"owner_design_approval": True, "owner_contract_approval": True,
                                         "training_enabled": False, "test_evaluation_enabled": False}
