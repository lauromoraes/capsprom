"""Approved contract of modeling pilot V (R-656, R-658, R-660): pins, arms, answers, and closed gates."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "configs/modeling_pilot_v_v1.yaml"
CONTRACT = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
COMMITTED = ("pilot_u_contract", "pilot_u_release", "eligibility_audit")
SNAPSHOTS = ("pilot_u_plan", "pilot_u_decide")  # git-ignored returns
EXCLUSIONS = ROOT / "data/interim/modeling_pilot_v_v1/divergent_exclusions"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("key", COMMITTED)
def test_pins_match_the_files(key):
    inputs = CONTRACT["inputs"]
    assert _sha(ROOT / inputs[key]) == inputs[f"{key}_sha256"]


@pytest.mark.parametrize("key", SNAPSHOTS)
def test_snapshot_pins_match_when_present(key):
    path = ROOT / CONTRACT["inputs"][key]
    if not path.exists():
        pytest.skip(f"{path} is a returned snapshot, absent in this checkout")
    assert _sha(path) == CONTRACT["inputs"][f"{key}_sha256"]


def test_gates_are_closed_and_the_answers_are_recorded():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "owner_contract_approval": True,
        "training_enabled": False, "test_evaluation_enabled": False}  # fmt: skip
    assert CONTRACT["contract"]["confirmatory_use_enabled"] is False
    assert CONTRACT["decision"]["promotes_to_lock"] is False
    assert set(CONTRACT["owner_answers"]) == {"exclusion_source", "loss_weighting", "reuse_u0_u1", "collapse_guard", "host"}


def test_settings_match_pilot_u():
    pilot_u = yaml.safe_load((ROOT / CONTRACT["inputs"]["pilot_u_contract"]).read_text(encoding="utf-8"))
    u = {d["dataset_id"]: d for d in pilot_u["design"]["datasets"]}
    for entry in CONTRACT["design"]["datasets"]:
        assert (entry["lock_trial"], entry["learning_rate"]) == (u[entry["dataset_id"]]["lock_trial"], u[entry["dataset_id"]]["learning_rate"])
    assert CONTRACT["design"]["seeds"] == pilot_u["design"]["seeds"]
    assert CONTRACT["design"]["arms"] == ["V0", "V1", "V2", "V3"]


def test_exclusion_summary_belongs_to_this_contract():
    summary = json.loads((ROOT / "manifests/provenance/modeling_pilot_v_v1_exclusions/summary.json").read_text())
    assert summary["contract_sha256"] == _sha(CONTRACT_PATH)
    assert [d["train_positives_excluded"] for d in summary["datasets"].values()] == [8, 33, 254]


def test_plan_pins_pilot_u_and_the_lists(tmp_path):
    needed = [ROOT / CONTRACT["inputs"][k] for k in SNAPSHOTS] + [EXCLUSIONS]
    if not all(p.exists() for p in needed):
        pytest.skip("pilot U's returned plan or the exclusion lists are not on this machine")
    from capsprom.modeling_pilot_v import load_pilot, prepare_plan

    pilot, pilot_u = load_pilot(CONTRACT_PATH, ROOT)
    try:
        plan = prepare_plan(pilot, pilot_u, ROOT, tmp_path)
    except FileNotFoundError:
        pytest.skip("the materialized training files are not on this machine")
    assert len(plan["units"]) == 30 and {u["arm"] for u in plan["units"]} == {"V1", "V2"}
    assert [d["exclusion"]["rows"] for d in plan["datasets"]] == [8, 33, 254]
    assert [c["arm"] for c in plan["checks"]] == ["U0", "U1"] and all(c["status"] == "pending" for c in plan["checks"])
    assert all(isinstance(c["expected"]["best_validation_mcc"], float) for c in plan["checks"])
