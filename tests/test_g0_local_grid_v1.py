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


def test_grid_release_pins_the_contract_and_opens_only_the_grid(tmp_path):
    import pytest

    from capsprom import g0_grid

    path = ROOT / "configs/g0_local_grid_v1_grid_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("g0_contract", "training_contract", "materialization_record"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"], key
    assert list(release["execution_gates"]) == ["prokaryotic_grid_enabled"]
    contract = ROOT / "configs/g0_local_grid_v1.yaml"
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            g0_grid.gate(contract, "prokaryotic_grid_enabled", path)
    release["execution_gates"]["prokaryotic_grid_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert g0_grid.gate(contract, "prokaryotic_grid_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        g0_grid.gate(contract, "final_fits_enabled", opened)


def test_final_release_pins_the_contract_and_opens_only_the_final_fits(tmp_path):
    import pytest

    from capsprom import g0_grid

    path = ROOT / "configs/g0_local_grid_v1_final_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("g0_contract", "training_contract", "materialization_record", "grid_release"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"], key
    assert list(release["execution_gates"]) == ["final_fits_enabled"]
    contract = ROOT / "configs/g0_local_grid_v1.yaml"
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            g0_grid.gate(contract, "final_fits_enabled", path)
    release["execution_gates"]["final_fits_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert g0_grid.gate(contract, "final_fits_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        g0_grid.gate(contract, "prokaryotic_grid_enabled", opened)
