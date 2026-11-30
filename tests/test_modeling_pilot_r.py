"""Runner of modeling pilot R (R-338, R-340) on its contract, fakes, and a tiny materialized dataset."""

import json
from pathlib import Path

import pytest
import torch
import yaml
from test_modeling_pilot_q import _files, _release
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.modeling_pilot import decide
from capsprom.modeling_pilot_q import fit_config, run_queue
from capsprom.modeling_pilot_r import (
    ARM_MODELS,
    ARMS,
    adjust_for,
    load_pilot,
    make_rc_fit,
    prepare_plan,
    rc_diagnostic,
)
from capsprom.models.capsprom_rc import RCAugmented
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import ReconFit, config_key, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_r_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
LOCK = {"convolution_filters": 32, "convolution_kernel": 9, "primary_channels": 3, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
        "learning_rate": 0.001, "batch_size": 16}  # fmt: skip


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_is_the_lock_with_only_its_change(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path)
        job = adjust_for(arm)(base)
        assert job.model_name == ARM_MODELS[arm]
        assert (job.learning_rate, job.batch_size, job.random_seed) == (lock["learning_rate"], lock["batch_size"], 43)
        assert job.reconstruction_weight == 0.0 and job.capsule.decoder_mode == "disabled"
        model = build_neural_model(job)
        assert sum(p.numel() for p in model.parameters()) == pilot.config["parameter_matching"]["counts"][dataset][arm]
        assert isinstance(model, RCAugmented) == (arm == "R1")


def test_rc_augmentation_flips_training_rows_only():
    torch.manual_seed(0)
    seen = []

    class Probe(torch.nn.Module):
        def forward(self, one_hot, labels=None):
            seen.append(one_hot.clone())
            return one_hot

    wrapper = RCAugmented(Probe())
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (64, 81)), 4).float()
    wrapper.eval()
    wrapper(x)
    wrapper.train()
    wrapper(x)
    assert torch.equal(seen[0], x)
    flipped = [not torch.equal(a, b) for a, b in zip(seen[1], x)]
    assert 16 < sum(flipped) < 48
    assert all(torch.equal(a, b.flip(0).flip(1)) for a, b, f in zip(seen[1], x, flipped) if f)


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = 0.5 + 0.01 * ARMS.index(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        return score


def test_plan_runs_and_decides(pilot, tmp_path):
    assert pilot.config["execution_gates"]["training_enabled"] is False
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    plan = prepare_plan(pilot, _files(pilot), tmp_path / "out")
    assert len(plan["units"]) == 5 * 3 * 3
    _FakeFit.calls = []
    run_queue(pilot, ROOT, tmp_path / "out", release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 225
    result = decide(json.loads((tmp_path / "out/plan_state.json").read_text()), pilot.config)
    assert result["promoted"] == {"R2": True, "R3": True}
    assert set(result["readings_only"]) == {"R1_vs_R0", "R2_vs_R1", "R3_vs_R2", "R4_vs_R2"}


def test_rc_fit_swaps_the_adjust(pilot, tmp_path):
    plan = {"datasets": [{"dataset_id": d, "files": f} for d, f in _files(pilot).items()]}
    unit = {"key": "k", "dataset_id": next(iter(pilot.locks)), "arm": "R3", "seed": 44}
    fit = make_rc_fit(pilot, ROOT, plan, unit, tmp_path, device="cpu")
    assert fit.tags["capsprom.pilot_arm"] == "R3" and fit.seed == 44
    base = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, "R3", 44), RULES), 44, tmp_path)
    assert fit.adjust(base).capsule.convolution_filters == 64


@pytest.mark.parametrize("arm", ["R1", "R2", "R4"])
def test_recon_fit_trains_the_adjusted_arm(arm, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    fit = ReconFit("capsprom", tmp_path, tmp_path / "out", files, training, seed=43, adjust=adjust_for(arm))
    config = fit_config(LOCK, arm, 43)
    assert -1.0 <= fit(config, "d1.recon", 1) <= 1.0
    state = json.loads((tmp_path / "out/jobs" / config_key(config) / "d1.recon/fold-1/state.json").read_text())
    assert state["contract"]["model_name"] == ARM_MODELS[arm]
    assert state["contract"]["capsule"]["primary_channels"] == (3 if arm == "R1" else 4)


def test_diagnostic_rescores_validation_rows(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
    plan = {"config_sha256": pilot.sha256, "datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{arm}--s43", "dataset_id": "d1.recon", "arm": arm, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed"} for k in range(5)}} for arm in ("R0", "R2", "R4")]}  # fmt: skip
    out = tmp_path / "pilot"
    out.mkdir()
    (out / "plan_state.json").write_text(json.dumps(plan))

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                        adjust=adjust_for(unit["arm"]))  # fmt: skip

    for unit in plan["units"][:2]:
        fit = factory(pilot, tmp_path, plan, unit, out)
        for fold in range(5):
            fit(fit_config(LOCK, unit["arm"], 43), "d1.recon", fold)
    report = rc_diagnostic(pilot, tmp_path, out, fit_factory=factory)
    assert set(report) == {"d1--R0--s43", "d1--R2--s43"}  # R4 is not a diagnostic arm
    for entry in report.values():
        assert entry["rows"] > 0 and entry["mean_absolute_gap"] >= 0.0
