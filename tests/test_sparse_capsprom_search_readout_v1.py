"""Readout contract of the content-pooling stage 3 search: pins, both lock records, and closed gates (R-783)."""

from pathlib import Path

import yaml

from capsprom.dimension_readout import load_dimension_readout

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "sparse_capsprom_search_readout_v1.yaml"
STUDY = ROOT / "configs" / "sparse_capsprom_search_study_v1.yaml"


def test_the_loader_accepts_the_pins_trials_and_counts_and_no_dataset_is_identical() -> None:
    readout = load_dimension_readout(CONFIG, ROOT)
    assert readout.studies["D"].model_name == "sparsecapsprom"
    assert readout.studies["E"].model_name == "capsprom_effcaps_pool_gain"
    assert not any(readout.identical(d) for d in readout.locks)
    assert readout.output_root == ROOT / "outputs" / "sparse_capsprom_search_readout_v1"


def test_the_rules_are_those_of_the_study_readout_block() -> None:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    study = yaml.safe_load(STUDY.read_text(encoding="utf-8"))
    assert config["design"]["seeds"] == [42, 43, 44] and config["design"]["folds"] == [0, 1, 2, 3, 4]
    assert config["design"]["fits"] == 90 and "seeds 42, 43, 44" in study["readout"]["refit"]
    assert config["reading"]["delta_mcc"] == 0.01 and "within 0.01" in study["lock"]["rule"]
    assert config["design"]["host"]["hosts"].startswith("homegpu01")  # R1, owner choice
    assert config["execution_gates"] == {"owner_design_approval": False, "training_enabled": False,
                                         "test_evaluation_enabled": False}
