"""Approved contract of modeling pilot W (R-560, R-568): pins, the arms, lock values, counts, and closed gates."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/modeling_pilot_w_v1.yaml").read_text(encoding="utf-8"))
PINNED = ("g3_study_contract", "g3_lock_record", "training_contract", "precedent", "stem_choice",
          "rate_choice", "g3_refit_contract", "routing_ablation")  # fmt: skip


@pytest.mark.parametrize("key", PINNED)
def test_pins_match_the_files(key):
    inputs = CONTRACT["inputs"]
    assert hashlib.sha256((ROOT / inputs[key]).read_bytes()).hexdigest() == inputs[f"{key}_sha256"]


def test_approved_contract_opens_no_execution():
    assert CONTRACT["contract"]["status"] == "design_approved_execution_blocked"
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "owner_contract_approval": True,
        "training_enabled": False, "test_evaluation_enabled": False}  # fmt: skip
    assert CONTRACT["contract"]["confirmatory_use_enabled"] is False
    assert CONTRACT["decision"]["promotes_to_lock"] is False


def test_arms_are_the_full_factorial_plus_the_full_head():
    arms = CONTRACT["arms"]
    assert CONTRACT["design"]["arms"] == ["W0", "W1", "W2", "W3", "W4"]
    cells = [(arms[a]["pruning"], arms[a]["orthogonal_votes"]) for a in ("W0", "W1", "W2", "W3")]
    assert set(cells) == {(False, False), (True, False), (False, True), (True, True)}
    assert (arms["W4"]["pruning"], arms["W4"]["orthogonal_votes"]) == (True, True)
    assert arms["W4"]["model_name"] == "capsprom_orthcaps"
    design = CONTRACT["design"]
    assert design["fits"] == len(design["datasets"]) * len(design["arms"]) * len(
        design["seeds"]
    ) * len(design["folds"])


def test_dataset_values_follow_the_locks():
    locks = json.loads((ROOT / CONTRACT["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))[
        "datasets"
    ]
    for entry in CONTRACT["design"]["datasets"]:
        lock = locks[entry["dataset_id"]]
        config = lock["config"]
        assert lock["trial"] == entry["lock_trial"]
        assert config["learning_rate"] == entry["lock_learning_rate"]
        assert entry["learning_rate"] == pytest.approx(2 * config["learning_rate"])
        positions = (81 - config["convolution_kernel"] + 1 - config["primary_kernel"]) // config[
            "primary_stride"
        ] + 1
        assert (positions, config["primary_channels"], config["primary_dim"]) == (
            entry["positions"], entry["primary_channels"], entry["primary_dim"])  # fmt: skip
        assert entry["n_primary"] == positions * config["primary_channels"]


def test_parameter_counts_follow_the_models():
    from capsprom.models.capsprom import CapsPromConfig
    from capsprom.models.capsprom_efficient import efficient_parameter_count, lock_parameter_count

    locks = json.loads((ROOT / CONTRACT["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))[
        "datasets"
    ]
    fields = set(CapsPromConfig.__dataclass_fields__)
    for entry in CONTRACT["design"]["datasets"]:
        config = {k: v for k, v in locks[entry["dataset_id"]]["config"].items() if k in fields}
        capsule = CapsPromConfig(**config | {"decoder_mode": "disabled"})
        expected = {
            "W0_W1": lock_parameter_count(capsule),
            "W2_W3": lock_parameter_count(capsule) + 2,  # the learned class gains
            # the S2L head (lock primary capsules, routing bias per input and class) plus 2 gains
            "W4": efficient_parameter_count("capsprom_effcaps_routing_pool", capsule) + 2,
        }
        assert CONTRACT["parameter_matching"]["counts"][entry["dataset_id"]] == expected
        assert expected["W4"] - expected["W0_W1"] == 2 * entry["n_primary"] + 2


def test_the_release_targets_the_contract_and_opens_only_training():
    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs/modeling_pilot_w_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    contract_path = ROOT / "configs/modeling_pilot_w_v1.yaml"
    config_sha256 = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    scope = release["scope"]
    assert scope["pilot_config_sha256"] == config_sha256
    assert scope["host"].split()[0] == CONTRACT["design"]["host"]["all_datasets"].split()[0] == "homegpu01"
    assert scope["device"] == CONTRACT["design"]["host"]["device"] == "cuda"
    assert int(scope["maximum_fits"].split()[0]) == CONTRACT["design"]["fits"] == 375
    record_path = "manifests/provenance/prokaryotic_orig_common_training_v2_materialization/materialization.json"
    record = json.loads((ROOT / record_path).read_text(encoding="utf-8"))["datasets"]
    sources = release["transfer"]["sources"]
    assert [s["dataset_id"] for s in sources] == [d["dataset_id"] for d in CONTRACT["design"]["datasets"]]
    for source in sources:
        expected = record[source["dataset_id"]]
        assert (source["train_sha256"], source["fold_manifest_sha256"]) == (
            expected["train"]["sha256"], expected["fold_manifest"]["sha256"])  # fmt: skip
    assert release["transfer"]["pinned_snapshots"] == []
    assert all(not str(CONTRACT["inputs"][k]).startswith("outputs/") for k in PINNED)  # nothing git-ignored
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_pilot_release(path, config_sha256) == hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, config_sha256)
