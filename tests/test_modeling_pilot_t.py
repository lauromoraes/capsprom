"""Runner of modeling pilot T (R-594, R-596) on its contract, fakes, and a tiny dataset."""

import json
from pathlib import Path

import pytest
import torch
import yaml
from test_modeling_pilot_q import _files, _release
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config, prepare_plan, run_queue
from capsprom.modeling_pilot_t import (
    ARM_MODELS,
    ARMS,
    adjust_for,
    batch_support,
    decide,
    load_pilot,
    make_t_fit,
    passes,
    position_offsets,
    start_epochs,
    support,
)
from capsprom.modeling_pilot_u import read_rows
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import ReconFit, config_key, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_t_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
LOCK = {"convolution_filters": 16, "convolution_kernel": 9, "primary_channels": 3, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
        "learning_rate": 0.001, "batch_size": 16}  # fmt: skip


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_is_the_lock_with_its_model_and_twice_the_rate(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path)
        job = adjust_for(arm, 2.0)(base)
        entry = next(d for d in pilot.config["design"]["datasets"] if d["dataset_id"] == dataset)
        assert job.model_name == ARM_MODELS[arm]
        assert job.learning_rate == pytest.approx(entry["learning_rate"], rel=1e-12)
        assert (job.batch_size, job.maximum_epochs, job.patience) == (lock["batch_size"], 50, 15)
        assert job.capsule.vote_scaling == "none"
        model = build_neural_model(job)
        assert sum(p.numel() for p in model.parameters()) == pilot.config["parameter_matching"]["counts"][dataset][arm]


def test_load_refuses_a_changed_rate(tmp_path):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["design"]["datasets"][0]["learning_rate"] = config["design"]["datasets"][0]["lock_learning_rate"]
    changed = tmp_path / "modeling_pilot_t_v1.yaml"
    changed.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="learning rates"):
        load_pilot(changed, ROOT)


def test_rule_follows_the_contract():
    assert passes({"a": 0.01, "b": 0.01, "c": -0.01}, 0.01)  # the bounds reach it
    assert not passes({"a": 0.02, "b": 0.0, "c": 0.0}, 0.01)  # +delta in one dataset only
    assert not passes({"a": 0.02, "b": 0.02, "c": -0.02}, 0.01)  # below -delta in the third
    assert passes({"a": None, "b": 0.02, "c": 0.02}, 0.01) is None


def test_start_epochs_read_mcc_and_class_symmetry():
    history = [{"epoch": e, "validation_mcc": 0.1 * e, "validation_true_1_capsule_1_norm_mean": 0.3 + 0.05 * e,
                "validation_true_0_capsule_1_norm_mean": 0.3} for e in range(1, 6)]  # fmt: skip
    assert start_epochs(history) == {"first_mcc_0.2": 2, "symmetry_break": 2}
    assert start_epochs([{"epoch": 1, "validation_mcc": 0.0}]) == {"first_mcc_0.2": None, "symmetry_break": None}


def test_support_quantities_equal_a_direct_count():
    # 2 rows, 2 classes, 2 channels x 3 positions; capsule i = channel * 3 + position
    weights = torch.zeros(2, 2, 6)
    weights[0, 1, [1, 4]] = torch.tensor([0.75, 0.25])  # position 1 in both channels
    weights[0, 0, 0] = 1.0
    weights[1, :, :] = 1 / 6  # dense
    offsets = [-30.0, -10.0, 5.0]  # position 0 in -35, position 1 in -10
    out = batch_support(weights, torch.tensor([1, 0]), channels=2, offsets=offsets)
    assert out["k_share"].flatten().tolist() == pytest.approx([1 / 6, 2 / 6, 1.0, 1.0])
    assert out["effective"][0, 1] == pytest.approx(1 / (0.75**2 + 0.25**2))
    assert out["largest"][0, 1] == pytest.approx(0.75)
    assert out["position_mass"][0, 1].tolist() == pytest.approx([0.0, 1.0, 0.0])
    assert out["position_hit"][0, 1].tolist() == [0.0, 1.0, 0.0]
    assert out["channel_mass"][0, 1].tolist() == pytest.approx([0.75, 0.25])
    assert out["minus10_ratio"][0] == pytest.approx(1.0 / (1 / 3))  # all class-1 mass in a third of the span
    assert out["minus35_ratio"][0] == pytest.approx(0.0)
    assert out["minus10_ratio"][1] == pytest.approx(1.0)  # a uniform map gives 1


def test_position_offsets_centre_the_receptive_fields():
    # stem kernel 9, primary kernel 9, stride 2: position p covers nt 2p .. 2p + 16, centre 2p + 8
    assert position_offsets(LOCK, 3) == [8 - 60, 10 - 60, 12 - 60]


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = 0.5 + 0.006 * ARMS.index(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        history = [{"epoch": e, "validation_mcc": score if e > 6 else 0.0,
                    "validation_true_1_capsule_1_norm_mean": 0.5 if e > 4 else 0.3,
                    "validation_true_0_capsule_1_norm_mean": 0.3} for e in range(1, 19)]  # fmt: skip
        (job / "state.json").write_text(json.dumps({"history": history}))
        return score


def test_plan_runs_and_decides(pilot, tmp_path):
    assert pilot.config["execution_gates"]["training_enabled"] is False
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    out = tmp_path / "out"
    plan = prepare_plan(pilot, _files(pilot), out)
    assert len(plan["units"]) == 54
    _FakeFit.calls = []
    run_queue(pilot, ROOT, out, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 270 == pilot.config["design"]["fits"]
    result = decide(json.loads((out / "plan_state.json").read_text()), pilot.config, out)
    # fake scores rise by 0.006 per arm index: T1 below delta, T2 and T3 above it in every dataset
    assert result["passes"] == {"T1": False, "T2": True, "T3": True}
    assert result["kept_as_candidates"] == ["T2", "T3"]
    assert all(abs(v) < 1e-12 for v in result["median_differences"]["interaction"].values())
    assert all(p["at_least_minus_delta"] for p in result["parsimony"].values())
    start = result["start_of_learning"]["T3/" + next(iter(pilot.locks))]
    assert start["first_mcc_0.2"]["quantiles"]["median"] == 7 and start["symmetry_break"]["quantiles"]["median"] == 5


def test_t_fit_uses_the_arm_adjust(pilot, tmp_path):
    plan = {"datasets": [{"dataset_id": d, "files": f} for d, f in _files(pilot).items()]}
    unit = {"key": "k", "dataset_id": next(iter(pilot.locks)), "arm": "T3", "seed": 44}
    fit = make_t_fit(pilot, ROOT, plan, unit, tmp_path, device="cpu")
    assert fit.tags["capsprom.pilot_arm"] == "T3" and fit.seed == 44
    base = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, "T3", 44), RULES), 44, tmp_path)
    job = fit.adjust(base)
    assert (job.model_name, job.learning_rate) == ("sparsecapsprom", 0.002)


def test_support_rescores_validation_rows(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
    rows = read_rows(tmp_path, files["d1.recon"])
    out = tmp_path / "pilot"
    out.mkdir()
    arms = ("T0", "T3")
    plan = {"config_sha256": pilot.sha256,
            "datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{arm}--s43", "dataset_id": "d1.recon", "arm": arm, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed"} for k in FOLDS}} for arm in arms]}  # fmt: skip
    (out / "plan_state.json").write_text(json.dumps(plan))

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                        adjust=adjust_for(unit["arm"], 2.0))  # fmt: skip

    for unit in plan["units"]:
        fit = factory(pilot, tmp_path, plan, unit, out)
        for fold in FOLDS:
            fit(fit_config(LOCK, unit["arm"], 43), "d1.recon", fold)
    report = support(pilot, tmp_path, out, fit_factory=factory)
    dense, sparse = report["units"]["d1--T0--s43"], report["units"]["d1--T3--s43"]
    assert dense["rows"] == sparse["rows"] == len(rows)
    assert "k_share" not in dense["class1"] and "dead_channels_by_fold" not in dense
    assert 0 < sparse["class1"]["k_share"]["median"] <= 1 and len(sparse["dead_channels_by_fold"]) == len(FOLDS)
    positions = len(sparse["position_offsets"])
    assert len(sparse["class1"]["position_mass_label1"]) == positions
    assert sum(sparse["class1"]["position_mass_label1"]) == pytest.approx(1.0, abs=1e-5)
