"""Stem normalization pilot (R-443, R-444, R-463): contract pins, arms, gates, and the decision rule."""

from pathlib import Path

import pytest
import yaml

from capsprom.distributed.unit import RUNNERS
from capsprom.models.capsprom import CapsPromConfig
from capsprom.stem_norm_pilot import ARMS, adjust_for, arm_fix, load_pilot, mcnemar_one_sided, readout

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/capsprom_stem_norm_pilot_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
RULE = CONTRACT["decision_rule"]


def test_pins_arms_and_sizes_load():
    pilot = load_pilot(PATH, ROOT)
    assert pilot.arms == ARMS and len(pilot.locks) == 4
    design = CONTRACT["design"]
    assert design["fits"] == len(ARMS) * len(design["datasets"]) * len(design["seeds"]) * len(design["folds"]) == 1600


def test_gates_are_closed_and_training_needs_a_release():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "training_enabled": False, "test_evaluation_enabled": False}
    with pytest.raises(ValueError, match="no release"):
        load_pilot(PATH, ROOT).gate(None)


def test_campaign_runner_is_registered():
    assert "stem_norm_pilot" in RUNNERS


def test_adjust_sets_the_fix_and_the_learning_rate():
    from capsprom.neural_training import NeuralTrainingConfig

    base = NeuralTrainingConfig(model_name="capsprom_basic", capsule=CapsPromConfig(decoder_mode="disabled"),
                                learning_rate=0.001, batch_size=32, maximum_epochs=2, patience=1,
                                random_seed=1, validation_fraction=0.2, reconstruction_weight=0.0, checkpoint_path=Path("b.pt"), state_path=Path("s.json"))
    arm = adjust_for("N0F1-lr2")(base)
    assert (arm.capsule.stem_normalization, arm.capsule.vote_scaling) == ("batch_fixed", "inverse_sqrt")
    assert arm.learning_rate == 0.002
    assert adjust_for("R0")(base) == base
    with pytest.raises(ValueError):
        arm_fix("N1")


def test_mcnemar_exact_one_sided():
    assert mcnemar_one_sided(0, 0) == 1.0
    assert mcnemar_one_sided(5, 0) == pytest.approx(1 / 32)
    assert mcnemar_one_sided(6, 1) == pytest.approx(8 / 128)


def _plan(collapses: dict[str, set[int]], mcc: float = 0.8) -> dict:
    """Two datasets x 2 seeds x 5 folds; `collapses` gives the collapsed cell indices per arm."""

    units = []
    for arm in ARMS:
        for d in ("a", "b"):
            for seed in (1, 2):
                base = (0 if d == "a" else 10) + (seed - 1) * 5
                jobs = {f"fold{k}": {"status": "completed",
                                     "best_validation_mcc": 0.0 if base + k in collapses.get(arm, set()) else mcc}
                        for k in range(5)}  # fmt: skip
                units.append({"key": f"{d}-{arm}-{seed}", "dataset_id": d, "arm": arm, "seed": seed, "jobs": jobs})
    return {"datasets": [{"dataset_id": "a"}, {"dataset_id": "b"}], "units": units}


def test_readout_adopts_n0_when_it_removes_stress_collapses():
    rule = RULE | {"minimum_r0_stress_collapses": 6}
    result = readout(_plan({"R0-lr2": set(range(8)), "F1-lr2": set(range(8)), "N0F1-lr2": set(range(8))}), rule)
    assert result["candidates"]["N0"]["passes"] and not result["candidates"]["F1"]["passes"]
    assert result["decision"] == "adopt N0"


def test_readout_prefers_f1_only_when_it_beats_n0():
    rule = RULE | {"minimum_r0_stress_collapses": 6}
    both = readout(_plan({"R0-lr2": set(range(8))}), rule)
    assert both["adopted_arm"] == "N0"  # F1 passes too, but removes nothing N0 leaves
    better = readout(_plan({"R0-lr2": set(range(8)), "N0-lr2": set(range(6)), "N0F1-lr2": set(range(6))}), rule)
    assert better["adopted_arm"] == "F1"


def test_readout_is_inconclusive_with_few_stress_collapses_and_checks_the_mcc_drop():
    assert readout(_plan({"R0-lr2": {0}}), RULE)["decision"] == "inconclusive"
    plan = _plan({"R0-lr2": set(range(8))})
    for unit in plan["units"]:
        if unit["arm"] == "N0":
            for job in unit["jobs"].values():
                job["best_validation_mcc"] = 0.75
    result = readout(plan, RULE | {"minimum_r0_stress_collapses": 6})
    assert not result["candidates"]["N0"]["checks"]["mcc_not_lower_by_more_than_delta"]


def test_readout_refuses_an_unfinished_plan():
    plan = _plan({})
    plan["units"][0]["jobs"]["fold0"] = {"status": "pending"}
    with pytest.raises(ValueError, match="completed"):
        readout(plan, RULE)



def test_the_release_targets_the_contract_and_opens_only_training():
    import hashlib

    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs/capsprom_stem_norm_pilot_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    sha256 = hashlib.sha256(PATH.read_bytes()).hexdigest()
    assert release["scope"]["pilot_config_sha256"] == sha256
    assert release["release"]["status"] == "authorized"
    assert check_pilot_release(path, sha256) == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_arm_fit_builds_from_the_contract(tmp_path):
    from capsprom.stem_norm_pilot import make_arm_fit

    pilot = load_pilot(PATH, ROOT)
    dataset = next(iter(pilot.locks))
    plan = {"datasets": [{"dataset_id": dataset, "lock": dict(pilot.locks[dataset]), "files": {}}]}
    unit = {"key": "k", "dataset_id": dataset, "arm": "N0-lr2", "seed": 42}
    fit = make_arm_fit(pilot, ROOT, plan, unit, tmp_path, release_sha256="r", device="cpu")
    assert fit.training["device"] == "cpu" and fit.tags["capsprom.pilot_arm"] == "N0-lr2"
