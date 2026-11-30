"""Pins, grid, approval, and closed gates of the G0 group contract (R-345, R-350)."""

import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/g0_local_grid_v1.yaml").read_text(encoding="utf-8"))


def test_pins_match_the_files():
    inherits = CONTRACT["inherits"]
    for key in ("training_contract", "materialization_record", "evaluation_protocol"):
        assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"], key


def test_grid_is_the_approved_one():
    models = CONTRACT["models"]
    assert models["logistic_regression"]["grid"] == {"C": [0.01, 0.1, 1, 10]}
    assert models["xgboost"]["grid"] == {"max_depth": [3, 4, 6], "n_estimators": [300, 600], "learning_rate": [0.05, 0.1]}
    assert models["xgboost"]["fixed"]["n_jobs"] == 8
    assert models["configurations_per_dataset"] == 4 + 3 * 2 * 2


def test_approved_with_every_execution_gate_closed_and_the_test_not_read():
    gates = dict(CONTRACT["execution_gates"])
    assert gates.pop("owner_study_approval") is True and CONTRACT["study"]["approval_log"] == "R-350"
    assert not any(gates.values())
    assert CONTRACT["domains"]["test_partitions_read_by_the_grid"] is False
    assert CONTRACT["selection"]["test_used_for_selection"] is False
    assert CONTRACT["domains"]["eukaryotic"]["inputs_pinned"] is False
