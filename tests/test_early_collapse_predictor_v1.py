"""The early collapse predictor contract (design approved): pins, frozen sections, set sizes, closed gates."""

import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load(
    (ROOT / "configs/early_collapse_predictor_v1.yaml").read_text(encoding="utf-8")
)


def test_pins():
    inputs = CONTRACT["inputs"]
    for name in ("held_out_contract", "collapse_inventory"):
        assert (
            hashlib.sha256((ROOT / inputs[name]).read_bytes()).hexdigest()
            == inputs[f"{name}_sha256"]
        ), name


def test_the_design_sections_are_those_fixed_before_the_held_out_pilot_returned():
    text = (ROOT / CONTRACT["inputs"]["proposal"]).read_text(encoding="utf-8")
    sections = text[text.index("## 4. Labels") : text.index("## 7. Cost")]
    assert (
        hashlib.sha256(sections.encode()).hexdigest()
        == CONTRACT["inputs"]["proposal_sections_4_to_6_sha256"]
    )


def test_the_set_sizes():
    data = CONTRACT["data"]
    runs = data["development"]
    assert len({r["run"] for r in runs}) == 15
    assert (sum(r["fits"] for r in runs), sum(r["collapses"] for r in runs)) == (12459, 111)
    assert "g3_search" not in {r["run"] for r in runs} and "dimension_pilot" not in {
        r["run"] for r in runs
    }
    assert data["duplicates"]["development_after"]["collapses"] <= 111
    held_out = data["duplicates"]["held_out_after"]
    assert held_out["collapses"] * 0.8 <= 35 < held_out["collapses"] * 0.8 + 1  # R1
    assert 1 / held_out["late_starts"] <= 0.10 < 2 / held_out["late_starts"]  # R2


def test_development_open_with_both_reading_gates_closed():
    assert CONTRACT["contract"]["status"] == "development_open_readings_blocked"
    gates = CONTRACT["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert gates["development_enabled"] is True
    assert gates["held_out_read_enabled"] is False
    assert gates["test_evaluation_enabled"] is False
    assert CONTRACT["execution"]["test_partitions_read"] is False
