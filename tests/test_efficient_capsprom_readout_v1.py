import json
from pathlib import Path

import pytest
import yaml

from capsprom.efficient_readout import load_readout, readout, with_anchor

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "efficient_capsprom_readout_v1.yaml"
STUDY = ROOT / "configs" / "efficient_capsprom_local_study_v1.yaml"
PILOT_Q = ROOT / "configs" / "modeling_pilot_q_v2.yaml"
DATA = ROOT / "data/interim/prokaryotic_orig_common_training_v2"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_the_readout_keeps_the_rules_fixed_by_the_study_contract() -> None:
    config, study = _load(CONFIG), _load(STUDY)

    assert study["readout"]["anchor"].split("(")[1].split(")")[0] == config["anchor"]["plan_state_sha256"]
    assert config["design"]["seeds"] == [42, 43, 44] and config["design"]["folds"] == [0, 1, 2, 3, 4]
    assert config["promotion"]["delta_mcc"] == 0.01 and config["promotion"]["datasets_at_or_above_delta"] == 2
    assert config["promotion"]["comparisons"] == {"E": ["Q0"]}
    assert config["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                         "test_evaluation_enabled": False}


def test_the_contract_loads_the_three_locks_and_their_sizes() -> None:
    contract = load_readout(CONFIG, ROOT)
    counts = _load(PILOT_Q)["parameter_matching"]["counts"]

    assert list(contract.locks) == list(contract.study.datasets)
    assert {d: c["Q0"] for d, c in contract.config["parameter_counts"].items()} == {d: c["Q0"] for d, c in counts.items()}
    assert [contract.record["datasets"][d]["trial"] for d in contract.locks] == [10, 23, 7]
    with pytest.raises(ValueError, match="blocked by the contract"):
        contract.gate(None)


def _plan(contract, scores: dict[tuple[str, str, int], float]) -> dict:
    units = [{"key": f"{d}--{arm}--s{seed}", "dataset_id": d, "arm": arm, "seed": seed,
              "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": value} for k in range(5)}}
             for (d, arm, seed), value in scores.items()]
    return {"datasets": [{"dataset_id": d} for d in contract.locks], "units": units}


def test_the_readout_rule_sensitivity_parsimony_and_reproduction() -> None:
    contract = load_readout(CONFIG, ROOT)
    small, medium, large = contract.locks
    gain = {small: 0.02, medium: 0.015, large: -0.005}
    scores = {}
    for d in contract.locks:
        for seed in (42, 43, 44):
            scores[(d, "Q0", seed)] = 0.5
            scores[(d, "E", seed)] = 0.5 + gain[d] - (0.03 if seed == 42 and d == large else 0.0)
    result = readout(_plan(contract, scores), contract)

    assert result["primary"]["promoted"] == {"E": True}
    assert result["sensitivity_seeds_43_44"]["promoted"] == {"E": True}
    counts = contract.config["parameter_counts"]
    assert result["parsimony_parameter_ratio"] == {d: counts[d]["E"] / counts[d]["Q0"] for d in contract.locks}
    ledger = contract.record["datasets"][small]["lock_fold_scores"]
    assert result["seed_42_reproduction_max_abs_difference"][small] == pytest.approx(
        max(abs(0.52 - v) for v in ledger.values()))

    scores[(medium, "E", 43)] = scores[(medium, "E", 44)] = 0.48
    assert readout(_plan(contract, scores), contract)["primary"]["promoted"] == {"E": False}


def test_the_anchor_adds_the_q0_units_of_pilot_q_v2() -> None:
    contract = load_readout(CONFIG, ROOT)
    path = ROOT / contract.config["anchor"]["plan_state"]
    if not path.exists():
        pytest.skip("the pilot Q v2 plan snapshot is a local output, not in git")
    source = json.loads(path.read_text(encoding="utf-8"))
    plan = {"datasets": source["datasets"], "units": []}

    anchored = with_anchor(plan, contract, ROOT)
    assert sorted((u["dataset_id"], u["seed"]) for u in anchored["units"]) == sorted(
        (d, s) for d in contract.locks for s in (42, 43, 44))
    assert {u["arm"] for u in anchored["units"]} == {"Q0"}
    changed = {**plan, "datasets": [{**source["datasets"][0], "files": {}}, *source["datasets"][1:]]}
    with pytest.raises(ValueError, match="training files differ"):
        with_anchor(changed, contract, ROOT)


def test_the_fit_is_the_search_fit_with_the_unit_seed(tmp_path: Path) -> None:
    if not DATA.exists():
        pytest.skip("materialized training files are local data, not in git")
    from capsprom.efficient_readout import make_fit, materialized_inputs
    from capsprom.modeling_pilot_q import prepare_plan

    contract = load_readout(CONFIG, ROOT)
    plan = prepare_plan(contract, materialized_inputs(contract, ROOT), tmp_path)
    assert len(plan["units"]) == 9 and {u["arm"] for u in plan["units"]} == {"E"}
    unit = plan["units"][1]
    fit = make_fit(contract, ROOT, plan, unit, tmp_path, device="cpu")

    assert fit.seed == unit["seed"] == 43
    assert fit.output_dir == tmp_path / "units" / unit["key"]
    assert fit.tags["capsprom.model"] == "capsprom_effcaps_pool_gain"
    assert fit.tags["capsprom.readout_config_sha256"] == contract.sha256
    assert list(fit.datasets) == [unit["dataset_id"]]


def test_the_release_opens_only_this_contract_s_training() -> None:
    from capsprom.data.loading import sha256_file

    release_path = ROOT / "configs" / "efficient_capsprom_readout_v1_release_v1.yaml"
    release = _load(release_path)

    assert release["release"]["status"] == "authorized"
    assert release["scope"]["pilot_config_sha256"] == sha256_file(CONFIG)
    assert release["execution_gates"] == {"training_enabled": True}
    assert load_readout(CONFIG, ROOT).gate(release_path) == sha256_file(release_path)
