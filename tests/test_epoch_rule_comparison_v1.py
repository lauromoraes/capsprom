"""The median against max epoch-rule comparison (R-471); stand-in curves only."""

from pathlib import Path

import pytest
import yaml

from capsprom import epoch_floor, epoch_rule_comparison as erc
from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/epoch_rule_comparison_v1.yaml")
RELEASE = Path("configs/epoch_rule_comparison_v1_measurement_release_v1.yaml")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_contract_pins_units_and_closed_gates() -> None:
    contract = _load(ROOT / CONTRACT)
    comparison = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    floor = _load(ROOT / "configs/epoch_floor_sensitivity_v1.yaml")
    assert contract["units"] == floor["units"]
    assert set(contract["inputs"]) == set(comparison.units)
    assert sum(len(u.datasets) for u in comparison.units.values()) == 74
    assert comparison.tolerance == 0.01 and contract["rule"]["test_used_for_selection"] is False
    for spec in contract["units"].values():
        assert sha256_file(ROOT / spec["execution_contract"]) == spec["execution_contract_sha256"]
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert (contract["contract"]["approved_by"], contract["contract"]["approval_log"]) == ("project_owner", "R-472")
    gates = dict(contract["execution_gates"])
    assert gates.pop("owner_contract_approval") is True
    assert not any(gates.values())
    with pytest.raises(ValueError, match="no release"):
        comparison.gate("measurement_enabled", None)


def test_measurement_release_pins_the_provisional_records_and_opens_one_gate() -> None:
    release = _load(ROOT / RELEASE)
    scope = release["scope"]
    assert scope["sensitivity_contract_sha256"] == sha256_file(ROOT / CONTRACT)
    total = 0
    for unit, item in scope["provisional"].items():
        assert sha256_file(ROOT / item["path"]) == item["sha256"], unit
        record = __import__("json").loads((ROOT / item["path"]).read_text())
        assert record["rule_sha256"] == epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT).rule_sha256
        assert len(record["needs_extension"]) == item["maximum_fits"]
        total += item["maximum_fits"]
    assert total == scope["maximum_fits"] == 310
    assert release["release"]["status"] == "authorized"
    assert release["execution_gates"] == {"measurement_enabled": True, "refit_enabled": False, "test_evaluation_enabled": False}
    epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT).gate("measurement_enabled", ROOT / RELEASE)  # accepted


def test_rule_epochs_lower_median_and_max() -> None:
    assert erc.rule_epochs([28, 26, 7, 30, 25]) == (26, 30)  # rule A of R-098 on five folds
    assert erc.rule_epochs([9, 3, 12, 5]) == (5, 12)  # four folds: the second smallest


def _unit() -> epoch_floor.Unit:
    return epoch_floor.Unit("u", "G1", Path("c"), Path("p"), ("d",), (1,), 6)


def _curves(bests: list[int], length: int) -> dict:
    mcc = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    return {"curves": {"d": [{"seed": 1, "fold": f, "best_epoch": b, "validation_mcc": mcc[:length]} for f, b in enumerate(bests)]}}


def test_compare_unit_leaves_one_fold_out_and_lists_short_curves() -> None:
    record = erc.compare_unit(_unit(), _curves([2, 2, 3, 3, 5], 6))
    fold0 = record["datasets"]["d"]["folds"][0]  # others 2, 3, 3, 5 -> median 3, max 5
    assert (fold0["median_epoch"], fold0["max_epoch"]) == (3, 5)
    assert fold0["difference"] == pytest.approx(0.5 - 0.3)
    fold4 = record["datasets"]["d"]["folds"][4]  # others 2, 2, 3, 3 -> median 2, max 3
    assert (fold4["median_epoch"], fold4["max_epoch"]) == (2, 3)
    assert record["needs_extension"] == [] and record["datasets"]["d"]["median_difference"] == pytest.approx(0.2)
    short = erc.compare_unit(_unit(), _curves([2, 2, 3, 3, 5], 4))
    assert len(short["needs_extension"]) == 4 and short["datasets"]["d"]["median_difference"] is None
    longer = {"d": [{"seed": 1, "fold": f, "validation_mcc": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]} for f in range(5)]}
    assert erc.compare_unit(_unit(), _curves([2, 2, 3, 3, 5], 4), [longer])["needs_extension"] == []


def test_decide_keeps_the_median_unless_the_max_gains_delta() -> None:
    def record(*values: float | None) -> dict:
        return {"unit": "u", "needs_extension": [], "datasets": {str(i): {"median_difference": v} for i, v in enumerate(values)}}

    assert erc.decide([record(0.02, 0.01, 0.0)], 0.01)["primary"] == erc.MAX  # median exactly delta
    assert erc.decide([record(0.02, 0.009, 0.0)], 0.01)["primary"] == erc.MEDIAN
    assert erc.decide([record(0.0, 0.0)], 0.01)["sensitivity"] == erc.MAX
    with pytest.raises(ValueError, match="extension"):
        erc.decide([record(0.02, None)], 0.01)
