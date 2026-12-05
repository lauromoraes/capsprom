"""Readout contract of the capsule-dimension search of T0: pins, rules, and the approved design (R-648, R-649)."""

import json
from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "efficient_capsprom_dimension_readout_v1.yaml"
STUDY = ROOT / "configs" / "efficient_capsprom_dimension_study_v1.yaml"
EFFICIENT_READOUT = ROOT / "configs" / "efficient_capsprom_readout_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_the_pinned_files_match_and_the_d_lock_waits_for_the_search() -> None:
    inputs = _load(CONFIG)["inputs"]
    for key, path in inputs.items():
        if f"{key}_sha256" in inputs and inputs[f"{key}_sha256"] is not None:
            assert sha256_file(ROOT / path) == inputs[f"{key}_sha256"], key
    assert inputs["lock_record_sha256"] is None or sha256_file(ROOT / inputs["lock_record"]) == inputs["lock_record_sha256"]


def test_the_e_arm_is_the_efficient_lock_of_r450() -> None:
    config, efficient = _load(CONFIG), _load(EFFICIENT_READOUT)
    record = json.loads((ROOT / config["inputs"]["comparator_lock_record"]).read_text(encoding="utf-8"))
    study = _load(STUDY)

    assert [d["dataset_id"] for d in config["design"]["datasets"]] == study["data"]["datasets"]
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        assert entry["lock_trial_E"] == record["datasets"][dataset]["trial"]
        assert config["parameter_counts"][dataset]["E"] == record["datasets"][dataset]["parameters"]
        assert config["parameter_counts"][dataset]["E"] == efficient["parameter_counts"][dataset]["E"]


def test_the_rules_are_those_of_the_study_readout_block() -> None:
    config, study = _load(CONFIG), _load(STUDY)

    assert config["design"]["seeds"] == [42, 43, 44] and config["design"]["folds"] == [0, 1, 2, 3, 4]
    assert config["reading"]["delta_mcc"] == 0.01 and "within 0.01" in study["lock"]["rule"]
    assert config["design"]["host"]["hosts"].startswith(study["execution"]["host"])
    assert config["measures"]["degenerate_fits"]["threshold"].endswith("below 0.05")
    assert "promotion" not in config and config["reading"]["fixed_before_execution"] is True


def test_the_approved_design_opens_no_execution() -> None:
    config = _load(CONFIG)
    assert config["contract"]["status"] == "draft_design_approved_execution_blocked"
    assert config["contract"]["approval_log"] == "R-649"
    assert config["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                         "test_evaluation_enabled": False}
