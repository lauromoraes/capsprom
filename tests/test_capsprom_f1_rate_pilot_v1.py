"""F1 learning-rate pilot (R-509, R-510): contract pins, arms, gates, and the decision rule."""

from pathlib import Path

import pytest
import yaml

from capsprom.f1_rate_pilot import ARMS, adjust_for, load_pilot, make_arm_fit, readout, start_epoch
from capsprom.models.capsprom import CapsPromConfig

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/capsprom_f1_rate_pilot_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
RULE = CONTRACT["decision_rule"]
# The stem pilot readout the contract pins; git-ignored, so absent on remote check hosts.
needs_snapshot = pytest.mark.skipif(
    not (ROOT / "outputs/remote_snapshots/capsprom_stem_norm_pilot_v1/readout.json").exists(),
    reason="the returned stem pilot readout is not on this machine",
)


@needs_snapshot
def test_pins_arms_and_sizes_load():
    pilot = load_pilot(PATH, ROOT)
    assert pilot.arms == ARMS and len(pilot.locks) == 6
    design = CONTRACT["design"]
    assert design["fits"] == len(ARMS) * len(design["datasets"]) * len(design["seeds"]) * len(design["folds"]) == 900
    assert not set(design["seeds"]) & set(range(42, 52))  # new seeds, not the stem pilot's


@needs_snapshot
def test_gates_are_closed_and_training_needs_a_release():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "training_enabled": False, "test_evaluation_enabled": False}
    with pytest.raises(ValueError, match="no release"):
        load_pilot(PATH, ROOT).gate(None)


def test_adjust_sets_f1_and_the_rate_factor():
    from capsprom.neural_training import NeuralTrainingConfig

    base = NeuralTrainingConfig(model_name="capsprom_basic", capsule=CapsPromConfig(decoder_mode="disabled"),
                                learning_rate=0.001, batch_size=32, maximum_epochs=2, patience=1, random_seed=1,
                                validation_fraction=0.2, reconstruction_weight=0.0, checkpoint_path=Path("b.pt"),
                                state_path=Path("s.json"))  # fmt: skip
    for arm, factor in (("F1-x1", 1), ("F1-x2", 2), ("F1-x4", 4)):
        config = adjust_for(arm)(base)
        assert config.capsule.vote_scaling == "inverse_sqrt" and config.capsule.stem_normalization == "none"
        assert config.learning_rate == pytest.approx(0.001 * factor)
    with pytest.raises(KeyError):
        adjust_for("F1-x3")


@needs_snapshot
def test_the_arm_fit_builds_from_the_contract(tmp_path):
    pilot = load_pilot(PATH, ROOT)
    dataset = next(iter(pilot.locks))
    plan = {"datasets": [{"dataset_id": dataset, "lock": dict(pilot.locks[dataset]), "files": {}}]}
    unit = {"key": "k", "dataset_id": dataset, "arm": "F1-x4", "seed": 52}
    fit = make_arm_fit(pilot, ROOT, plan, unit, tmp_path, release_sha256="r", device="cpu")
    assert fit.training["device"] == "cpu" and fit.tags["capsprom.pilot_arm"] == "F1-x4"


def test_start_epoch():
    assert start_epoch([0.0, 0.1, 0.25, 0.3], 0.2) == 3
    assert start_epoch([0.0, 0.1], 0.2) is None


def _plan(late: dict[str, set[int]], mcc: dict[str, float] | None = None, collapses: dict[str, set[int]] | None = None):
    """Datasets a (late) and c (control), 2 seeds x 5 folds; cell index = 10 * dataset + 5 * (seed - 1) + fold."""

    units, curves = [], {}
    for arm in ARMS:
        for i, d in enumerate(("a", "c")):
            for seed in (1, 2):
                jobs = {}
                for k in range(5):
                    cell = 10 * i + 5 * (seed - 1) + k
                    bad = cell in (collapses or {}).get(arm, set())
                    jobs[f"fold{k}"] = {"status": "completed", "best_epoch": 8,
                                        "best_validation_mcc": 0.0 if bad else (mcc or {}).get(arm, 0.8)}  # fmt: skip
                    curves[(arm, d, seed, k)] = [0.0] * 7 + [0.5] if cell in late.get(arm, set()) or bad else [0.5] * 8
                units.append({"key": f"{d}-{arm}-{seed}", "dataset_id": d, "arm": arm, "seed": seed, "jobs": jobs})
    plan = {"datasets": [{"dataset_id": "a"}, {"dataset_id": "c"}], "units": units}
    return plan, lambda dataset, unit, fold: curves[(unit["arm"], dataset["dataset_id"], unit["seed"], fold)]


def test_readout_proposes_the_smallest_passing_factor():
    plan, curves = _plan({"F1-x1": set(range(10))})
    result = readout(plan, RULE, {"a"}, curves)
    assert result["arms"]["F1-x1"]["late_starts"] == {"a": 10, "c": 0}
    assert result["candidates"]["F1-x2"]["late_removed"] == 10 and result["proposed"] == "F1-x2"


def test_readout_keeps_the_lock_rate_when_mcc_drops_or_collapses_rise():
    plan, curves = _plan({"F1-x1": set(range(10))}, mcc={"F1-x2": 0.75}, collapses={"F1-x4": {10}})
    result = readout(plan, RULE, {"a"}, curves)
    assert not result["candidates"]["F1-x2"]["checks"]["mcc_not_lower_by_more_than_delta"]
    assert not result["candidates"]["F1-x4"]["checks"]["no_more_collapses"]
    assert result["decision"] == "the lock rate stays" and result["proposed"] == "F1-x1"


def test_readout_counts_late_starts_only_on_the_late_datasets():
    plan, curves = _plan({"F1-x1": set(range(10, 20))})  # late only on the control
    assert readout(plan, RULE, {"a"}, curves)["candidates"]["F1-x2"]["late_removed"] == 0


def test_readout_refuses_an_unfinished_plan():
    plan, curves = _plan({})
    plan["units"][0]["jobs"]["fold0"] = {"status": "pending"}
    with pytest.raises(ValueError, match="completed"):
        readout(plan, RULE, {"a"}, curves)
