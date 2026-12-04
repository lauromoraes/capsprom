"""Capsule symmetry-breaking pilot (R-576, R-578): model fields, contract pins, arms, gates, and the
decision rule."""

from dataclasses import replace
from pathlib import Path

import pytest
import torch
import yaml

from capsprom.models.capsprom import CapsProm, CapsPromConfig, require_original_stem_and_votes
from capsprom.models.capsprom_rc import CapsPromRCConfig
from capsprom.neural_training import NeuralTrainingConfig, _serializable_contract
from capsprom.symmetry_pilot import (
    ARMS,
    adjust_for,
    load_pilot,
    make_arm_fit,
    readout,
    rule_a_epoch,
)

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/capsprom_symmetry_pilot_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
REFIT = yaml.safe_load(
    (ROOT / "configs/capsprom_g3_local_final_v2.yaml").read_text(encoding="utf-8")
)
SMALL = CapsPromConfig(convolution_filters=8, primary_channels=4, decoder_mode="disabled")


def _build(capsule: CapsPromConfig) -> CapsProm:
    torch.manual_seed(7)
    return CapsProm(capsule)


def _base() -> NeuralTrainingConfig:
    return NeuralTrainingConfig(model_name="capsprom_basic", capsule=CapsPromConfig(decoder_mode="disabled"),
                                learning_rate=0.001, batch_size=32, maximum_epochs=2, patience=1, random_seed=1,
                                validation_fraction=0.2, reconstruction_weight=0.0, checkpoint_path=Path("b.pt"),
                                state_path=Path("s.json"))  # fmt: skip


def test_defaults_are_the_current_model_bit_for_bit():
    explicit = replace(SMALL, vote_init_gain=1.0, class_bias="none")
    a, b = _build(SMALL).state_dict(), _build(explicit).state_dict()
    assert a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)
    assert "class_bias" not in dict(_build(SMALL).digit_capsules.named_parameters())
    payload = _serializable_contract(_base())["capsule"]
    assert (
        "vote_init_gain" not in payload and "class_bias" not in payload
    )  # earlier state hashes stay valid


def test_gain_scales_only_the_vote_transforms():
    a, b = _build(SMALL).state_dict(), _build(replace(SMALL, vote_init_gain=2.0)).state_dict()
    for key in a:
        expected = a[key] * 2 if key == "digit_capsules.weight" else a[key]
        assert torch.allclose(b[key], expected), key


def test_class_bias_is_drawn_last_and_is_learned():
    plain, biased = _build(SMALL), _build(replace(SMALL, class_bias="learned"))
    a, b = plain.state_dict(), biased.state_dict()
    assert set(b) - set(a) == {"digit_capsules.class_bias"}
    assert all(torch.equal(a[k], b[k]) for k in a)  # the other layers keep the stream of SB0
    bias = biased.digit_capsules.class_bias
    assert bias.requires_grad and bias.shape == (SMALL.output_capsules, SMALL.output_dim)
    assert not torch.equal(bias[0], bias[1]) and bias.abs().max() < 1.0
    biased(torch.eye(4)[torch.randint(0, 4, (3, SMALL.sequence_length))]).scores.sum().backward()
    assert bias.grad is not None


@pytest.mark.parametrize("change", [{"vote_init_gain": 0.0}, {"class_bias": "fixed"}])
def test_invalid_values_are_refused(change):
    with pytest.raises(ValueError):
        replace(SMALL, **change)


def test_models_with_their_own_head_refuse_the_new_fields():
    for change in ({"vote_init_gain": 2.0}, {"class_bias": "learned"}):
        with pytest.raises(ValueError, match="vote init gain or class bias"):
            require_original_stem_and_votes(replace(SMALL, **change), "m")
        with pytest.raises(ValueError, match="vote init gain or class bias"):
            CapsPromRCConfig(convolution_filters=8, primary_channels=4, **change)


def test_pins_arms_and_sizes_load():
    pilot = load_pilot(PATH, ROOT)
    assert pilot.arms == ARMS == ("SB0", "SB1", "SB2") and len(pilot.locks) == 7
    design = CONTRACT["design"]
    assert (
        design["fits"]
        == len(ARMS) * len(design["datasets"]) * len(design["seeds"]) * len(design["folds"])
        == 1050
    )
    assert not set(design["seeds"]) & set(
        range(42, 62)
    )  # new seeds, not the stem or F1 rate pilots'
    assert sum(d["role"] == "late" for d in design["datasets"]) == 5


def test_gates_and_training_needs_a_release():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True,
        "training_enabled": False,
        "test_evaluation_enabled": False,
    }
    with pytest.raises(ValueError, match="no release"):
        load_pilot(PATH, ROOT).gate(None)


def test_adjust_is_the_refit_training_plus_the_arm_change():
    for arm in ARMS:
        config = adjust_for(arm, REFIT)(_base())
        assert (
            config.capsule.vote_scaling == "inverse_sqrt"
            and config.learning_rate == pytest.approx(0.002)
        )
        assert (config.capsule.vote_init_gain, config.capsule.class_bias) == {
            "SB0": (1.0, "none"),
            "SB1": (2.0, "none"),
            "SB2": (1.0, "learned"),
        }[arm]
    with pytest.raises(ValueError, match="refit"):
        adjust_for("SB1", {})


def test_the_arm_fit_builds_from_the_contract(tmp_path):
    pilot = load_pilot(PATH, ROOT)
    dataset = next(iter(pilot.locks))
    plan = {"datasets": [{"dataset_id": dataset, "lock": dict(pilot.locks[dataset]), "files": {}}]}
    unit = {"key": "k", "dataset_id": dataset, "arm": "SB2", "seed": 62}
    fit = make_arm_fit(pilot, ROOT, plan, unit, tmp_path, release_sha256="r", device="cpu")
    assert fit.training["device"] == "cpu" and fit.tags["capsprom.pilot_arm"] == "SB2"


def test_rule_a_is_the_lower_median():
    assert rule_a_epoch([3, 9, 5, 7, 4]) == 5 and rule_a_epoch([2, 8]) == 2


RULE = CONTRACT["decision_rule"]


def _plan(curve_of):
    datasets = [{"dataset_id": "late"}, {"dataset_id": "ctrl"}]
    units, curves = [], {}
    for d in ("late", "ctrl"):
        for arm in ARMS:
            for seed in range(40):
                jobs = {}
                for fold in range(5):
                    curve = curve_of(arm, d, seed, fold)
                    curves[(arm, d, seed, fold)] = curve
                    best = max(range(len(curve)), key=curve.__getitem__)
                    jobs[f"fold{fold}"] = {"status": "completed", "best_epoch": best + 1,
                                           "best_validation_mcc": curve[best]}  # fmt: skip
                units.append(
                    {
                        "key": f"{d}-{arm}-{seed}",
                        "dataset_id": d,
                        "arm": arm,
                        "seed": seed,
                        "jobs": jobs,
                    }
                )
    plan = {"datasets": datasets, "units": units}
    return plan, lambda dataset, unit, fold: curves[
        (unit["arm"], unit["dataset_id"], unit["seed"], fold)
    ]


def _curve(start, top=0.8, length=20):
    return [0.0] * (start - 1) + [top] * (length - start + 1)


def test_readout_proposes_sb1_when_both_pass_and_sb0_when_none():
    plan, curves = _plan(lambda arm, d, s, f: _curve(7 if arm == "SB0" and d == "late" else 2))
    result = readout(plan, RULE, {"late"}, curves)
    assert result["candidates"]["SB1"]["passes"] and result["candidates"]["SB2"]["passes"]
    assert result["proposed"] == "SB1" and result["test_used_for_selection"] is False
    plan, curves = _plan(lambda arm, d, s, f: _curve(7))
    assert readout(plan, RULE, {"late"}, curves)["proposed"] == "SB0"


def test_readout_refuses_an_unstarted_fold_and_an_mcc_drop():
    def curve_of(arm, d, s, f):
        if arm == "SB0":
            return _curve(7 if d == "late" else 2)
        if arm == "SB1" and f == 0:  # one fold of five starts after the rule A epoch
            return [0.0] * 12 + [0.9] + [0.0] * 7
        return _curve(2, top=0.78 if arm == "SB2" else 0.8)

    plan, curves = _plan(curve_of)
    result = readout(plan, RULE, {"late"}, curves)
    assert not result["candidates"]["SB1"]["checks"]["no_unstarted_at_selection"]
    assert not result["candidates"]["SB2"]["checks"]["mcc_not_lower_by_more_than_delta"]
    assert result["proposed"] == "SB0"


def test_release_draft_pins_the_contract_and_opens_only_training_once_authorized(tmp_path):
    from capsprom.data.loading import sha256_file

    path = ROOT / "configs/capsprom_symmetry_pilot_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    pilot = load_pilot(PATH, ROOT)
    assert release["scope"]["pilot_config_sha256"] == sha256_file(PATH) == pilot.sha256
    assert release["scope"]["maximum_fits"].startswith("1050")
    assert release["release"]["status"] == "draft_pending_owner_authorization"
    assert release["execution_gates"] == {
        "training_enabled": False,
        "test_evaluation_enabled": False,
    }
    with pytest.raises(ValueError):
        pilot.gate(path)
    release["execution_gates"]["training_enabled"] = True
    opened = tmp_path / path.name
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    pilot.gate(opened)
    for dataset, lock in pilot.locks.items():
        capsule = CapsProm(
            replace(_lock_capsule(lock), class_bias="learned")
        ).digit_capsules.class_bias
        assert capsule.numel() == 32, dataset  # the release's memory note


def _lock_capsule(lock):
    from capsprom.modeling_pilot_q import lock_capsule

    return lock_capsule(lock)
