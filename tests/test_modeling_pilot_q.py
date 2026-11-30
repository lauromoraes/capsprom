import hashlib
import json
from pathlib import Path

import pytest
import yaml
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.modeling_pilot import decide
from capsprom.modeling_pilot_q import (
    ARM_MODELS,
    ARMS,
    adjust_for,
    fit_config,
    load_pilot,
    make_fit,
    prepare_plan,
    run_queue,
    run_unit,
    unit_key,
)
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import ReconFit, config_key, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_q_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


def _files(pilot):
    return {d: {"train_path": f"interim/{d}-train.csv", "train_sha256": "0" * 64,
                "fold_manifest": f"interim/{d}.folds.csv", "fold_manifest_sha256": "1" * 64} for d in pilot.locks}


def _release(tmp_path, digest, gates=None):
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump({"scope": {"pilot_config_sha256": digest},
                                    "execution_gates": gates or {"training_enabled": True}}))
    return path


def test_load_checks_the_locks_and_the_listed_sizes(pilot):
    assert list(pilot.locks) == [d["dataset_id"] for d in pilot.config["design"]["datasets"]]
    assert pilot.output_root == ROOT / "outputs/modeling_pilot_q_v1"
    assert pilot.config["execution_gates"]["training_enabled"] is False


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_is_the_lock_with_only_its_change(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path)
        job = adjust_for(arm, pilot.tolerance)(base)
        assert job.model_name == ARM_MODELS[arm]
        assert (job.learning_rate, job.batch_size) == (lock["learning_rate"], lock["batch_size"])
        assert (job.maximum_epochs, job.patience, job.random_seed) == (50, 15, 43)
        assert job.reconstruction_weight == 0.0 and job.capsule.decoder_mode == "disabled"
        counts = pilot.config["parameter_matching"]["counts"][dataset]
        model = build_neural_model(job)
        assert sum(p.numel() for p in model.parameters()) == counts[arm]
        if arm == "Q3m":
            assert job.capsule.primary_channels == counts["Q3m_primary_channels"]
        else:
            assert job.capsule == base.capsule


def test_training_rules_come_from_the_g3_study(pilot, tmp_path):
    plan = {"datasets": [{"dataset_id": d, "files": f} for d, f in _files(pilot).items()]}
    unit = {"key": "k", "dataset_id": next(iter(pilot.locks)), "arm": "Q3", "seed": 44}
    fit = make_fit(pilot, ROOT, plan, unit, tmp_path, device="cpu")
    assert (fit.training["maximum_epochs"], fit.training["patience"], fit.seed) == (50, 15, 44)
    assert fit.output_dir == tmp_path / "units" / "k" and fit.tags["capsprom.pilot_arm"] == "Q3"


def test_job_configs_are_unique_per_arm_and_seed(pilot):
    lock = next(iter(pilot.locks.values()))
    keys = {config_key(fit_config(lock, arm, seed)) for arm in ARMS for seed in (42, 43, 44)}
    assert len(keys) == 18


def test_gate_needs_an_exact_release(pilot, tmp_path):
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    with pytest.raises(ValueError, match="different pilot config"):
        pilot.gate(_release(tmp_path, "0" * 64))
    with pytest.raises(ValueError, match="another gate"):
        pilot.gate(_release(tmp_path, pilot.sha256, {"training_enabled": True, "test_evaluation_enabled": True}))
    assert pilot.gate(_release(tmp_path, pilot.sha256)) == hashlib.sha256((tmp_path / "release.yaml").read_bytes()).hexdigest()


class _FakeFit:
    calls: list = []
    fail_at: int | None = None

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]
        self.release_sha256 = release_sha256

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append((config["pilot_arm"], config["pilot_seed"], identity, fold))
        if _FakeFit.fail_at is not None and len(_FakeFit.calls) == _FakeFit.fail_at:
            raise RuntimeError("simulated interruption")
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = 0.5 + 0.01 * ARMS.index(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))
        return score


def test_plan_runs_resumes_and_decides(pilot, tmp_path):
    release = _release(tmp_path, pilot.sha256)
    plan = prepare_plan(pilot, _files(pilot), tmp_path / "out")
    assert len(plan["units"]) == 6 * 3 * 3
    with pytest.raises(FileExistsError):
        prepare_plan(pilot, _files(pilot), tmp_path / "out")
    _FakeFit.calls, _FakeFit.fail_at = [], 8
    with pytest.raises(RuntimeError):
        run_queue(pilot, ROOT, tmp_path / "out", release_path=release, fit_factory=_FakeFit)
    state = json.loads((tmp_path / "out/plan_state.json").read_text())
    done = [j for u in state["units"] for j in u["jobs"].values() if j["status"] == "completed"]
    assert len(done) == 7  # five of the first unit, two of the second
    _FakeFit.fail_at = None
    run_queue(pilot, ROOT, tmp_path / "out", release_path=release, fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 270 + 1  # the interrupted job runs again, nothing else twice
    state = json.loads((tmp_path / "out/plan_state.json").read_text())
    assert all(j["status"] == "completed" for u in state["units"] for j in u["jobs"].values())
    result = decide(state, pilot.config)
    assert result["promoted"] == {"Q1": True, "Q2": True, "Q3": True, "Q4": True}
    assert set(result["readings_only"]) == {"Q3m_vs_Q3", "Q3_vs_Q1", "Q3_vs_Q2"}


def test_run_refuses_a_plan_of_another_config(pilot, tmp_path):
    prepare_plan(pilot, _files(pilot), tmp_path)
    plan = json.loads((tmp_path / "plan_state.json").read_text())
    plan["config_sha256"] = "0" * 64
    (tmp_path / "plan_state.json").write_text(json.dumps(plan))
    key = unit_key(next(iter(pilot.locks)), "Q0", 42)
    with pytest.raises(ValueError, match="hashes differ"):
        run_unit(pilot, ROOT, tmp_path, key, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)


@pytest.mark.parametrize("arm", ["Q0", "Q3m", "Q4"])
def test_recon_fit_trains_the_adjusted_arm(arm, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    lock = {"convolution_filters": 32, "convolution_kernel": 9, "primary_channels": 4, "primary_dim": 8,
            "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
            "learning_rate": 0.001, "batch_size": 16}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    fit = ReconFit("capsprom", tmp_path, tmp_path / "out", files, training, seed=43, adjust=adjust_for(arm, 0.05))
    config = fit_config(lock, arm, 43)
    score = fit(config, "d1.recon", 1)
    job = tmp_path / "out/jobs" / config_key(config) / "d1.recon/fold-1"
    state = json.loads((job / "state.json").read_text())
    assert -1.0 <= score <= 1.0 and state["contract"]["model_name"] == ARM_MODELS[arm]
    if arm == "Q3m":
        assert state["contract"]["capsule"]["primary_channels"] == 5
