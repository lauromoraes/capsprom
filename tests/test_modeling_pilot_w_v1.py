"""Draft contract of modeling pilot W (R-560): pins, the 2 x 2 factorial, lock values, and closed gates."""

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


def test_draft_opens_nothing():
    assert set(CONTRACT["execution_gates"].values()) == {False}
    assert CONTRACT["contract"]["confirmatory_use_enabled"] is False
    assert CONTRACT["decision"]["promotes_to_lock"] is False


def test_arms_are_the_full_factorial():
    arms = CONTRACT["arms"]
    cells = {(arms[a]["pruning"], arms[a]["orthogonal_votes"]) for a in CONTRACT["design"]["arms"]}
    assert cells == {(False, False), (True, False), (False, True), (True, True)}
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
