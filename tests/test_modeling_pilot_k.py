import dataclasses
import json
from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.g3_final import training_adjust
from capsprom.modeling_pilot_k import ARM_ENGINE, TRAINED, anchor_jobs, arm_adjust, decide, load_pilot, prepare_plan, run
from capsprom.models.capsprom import CapsProm, CapsPromConfig, squash
from capsprom.neural_training import (
    _serializable_contract,
    build_neural_model,
    run_training_with_validation,
    shift_windows,
)
from capsprom.recon_global import config_key, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_k_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
LOCK = {"convolution_filters": 16, "convolution_kernel": 9, "primary_channels": 4, "primary_dim": 6,
        "primary_kernel": 7, "primary_stride": 2, "routing_iterations": 3,
        "routing_gradient_mode": "final_iteration", "batch_size": 8,
        "learning_rate": 0.001}  # fmt: skip
V3 = {"changes_from_v1": {"vote_scaling": "inverse_sqrt (F1)", "learning_rate": "2 x the lock's learning rate",
                          "class_bias": "learned (SB2)"}}  # fmt: skip


def _engine(tmp_path, arm, seed=13, fold=0):
    base = _canonical_training_config(model_contract("capsprom", LOCK, RULES), seed, tmp_path / arm)
    return arm_adjust(arm, training_adjust(V3), seed, fold)(base)


def test_shift_windows_moves_rows_and_zeroes_vacated_positions():
    x = torch.arange(2 * 5 * 1, dtype=torch.float32).reshape(2, 5, 1) + 1
    out = shift_windows(x, torch.tensor([2, -1]))
    assert out[0, :, 0].tolist() == [0, 0, 1, 2, 3] and out[1, :, 0].tolist() == [7, 8, 9, 10, 0]
    assert torch.equal(shift_windows(x, torch.zeros(2, dtype=torch.long)), x)


def test_refactored_forward_equals_the_original_stem():
    torch.manual_seed(0)
    model = CapsProm(CapsPromConfig(convolution_filters=8, primary_channels=4, primary_dim=4, decoder_mode="disabled"))
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (3, 81)), 4).float()
    cfg = model.config
    primary = model.primary_convolution(torch.relu(model.convolution(model._channels_first(x))))
    primary = primary.reshape(3, cfg.primary_channels, cfg.primary_dim, cfg.primary_positions)
    primary = squash(primary.permute(0, 1, 3, 2).reshape(3, cfg.primary_capsules, cfg.primary_dim))
    assert torch.equal(model(x).capsules, model.digit_capsules(primary))


def test_arms_change_one_thing_and_default_contracts_keep_their_hash(tmp_path):
    k0 = _engine(tmp_path, "K0")
    assert k0.capsule.class_bias == "learned" and k0.capsule.vote_scaling == "inverse_sqrt"
    payload = _serializable_contract(k0)
    assert "shift_augmentation" not in payload and "stem_activation" not in payload["capsule"]
    k3, k4 = _engine(tmp_path, "K3"), _engine(tmp_path, "K4")
    assert k3.shift_augmentation == 2 and _serializable_contract(k3)["shift_augmentation"] == 2
    assert k4.capsule.stem_activation == "exp" and _serializable_contract(k4)["capsule"]["stem_activation"] == "exp"
    k1, k2 = _engine(tmp_path, "K1"), _engine(tmp_path, "K2", seed=29, fold=3)
    assert k1.model_name == "capsprom_lock_branch" and k1.capsprom_variant.permutation_seed is None
    assert k2.model_name == "capsprom_lock_branch_permuted" and k2.capsprom_variant.permutation_seed == 29003
    assert k1.capsule == k0.capsule and k1.learning_rate == k0.learning_rate


def test_lock_branch_keeps_f1_and_sb2(tmp_path):
    model = build_neural_model(_engine(tmp_path, "K1"))
    routing, cfg = model.digit_capsules, model.config
    assert routing._parameters.get("class_bias") is not None
    assert routing.vote_scale == pytest.approx((cfg.primary_capsules + 8) ** -0.5)
    assert sum(p is routing.class_bias for p in model.parameters()) == 1


def test_shift_needs_one_hot_input(tmp_path):
    with pytest.raises(ValueError, match="one-hot"):
        dataclasses.replace(_engine(tmp_path, "K1"), shift_augmentation=2)


@pytest.mark.parametrize("arm", TRAINED)
def test_each_arm_trains_one_epoch(tmp_path, arm):
    generator = torch.Generator().manual_seed(1)
    sequences = ["".join("ACGT"[i] for i in torch.randint(0, 4, (81,), generator=generator)) for _ in range(24)]
    labels = [i % 2 for i in range(24)]
    result = run_training_with_validation(sequences[:16], labels[:16], sequences[16:], labels[16:],
                                          _engine(tmp_path, arm), "a" * 64, 0)  # fmt: skip
    assert result.epochs_completed == 1


def test_contract_arms_match_the_runner():
    import yaml

    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert {a: config["arms"][a]["engine"] for a in TRAINED} == ARM_ENGINE
    assert config["execution_gates"] == {"training_enabled": False, "test_evaluation_enabled": False}


# ---- runner on the pinned v3 plan (skipped where the plan and training files are absent) -------------


def _pilot(tmp_path):
    try:
        pilot = load_pilot(CONFIG, ROOT)
    except FileNotFoundError:  # the pinned v3 plan and the training files are git-ignored
        pytest.skip("pinned v3 plan or training files absent")
    return dataclasses.replace(pilot, output_root=tmp_path / "out")


def _fake(tmp_path, anchor, calls, gains):
    class Fake:
        def __init__(self, arm, seed):
            self.output_dir, self.arm, self.seed = tmp_path / "fake" / arm / str(seed), arm, seed

        def __call__(self, config, dataset, fold):
            calls.append((dataset, self.arm, self.seed, fold))
            job = anchor[(dataset, self.seed, fold)]
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            (out / "result.json").write_text(json.dumps({
                "best_epoch": job["best_epoch"],
                "best_validation_mcc": job["best_validation_mcc"] + gains(self.arm, dataset),
                "epochs_completed": 9, "mlflow_run_id": None}))  # fmt: skip

    return lambda pilot, root, dataset, arm, seed, fold, **_: Fake(arm, seed)


def _gains(arm, dataset):
    if "putida" in dataset:
        return 0.0
    return {"K1": 0.03, "K2": 0.025, "K3": 0.02}.get(arm, -0.02 if "ecoli" in dataset else 0.0)


def test_run_checks_first_resumes_and_decides(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)
    assert len(plan["units"]) == 60
    with pytest.raises(FileExistsError):
        prepare_plan(pilot, ROOT)
    anchor = anchor_jobs(pilot, ROOT)
    calls = []
    first = run(pilot, ROOT, limit=2, fit_factory=_fake(tmp_path, anchor, calls, _gains))
    assert first["check"] == "passed" and len(calls) == 1 + 10 and calls[0][1:] == ("K0", 13, 0)
    run(pilot, ROOT, fit_factory=_fake(tmp_path, anchor, calls, _gains))
    assert len(calls) == 1 + 300  # the check is not rerun; completed jobs are skipped
    result = decide(pilot, json.loads((pilot.output_root / "plan_state.json").read_text()), anchor)
    arms = result["arms"]
    assert arms["K3"]["helps"] is True and len(arms["K3"]["up"]) == 2
    assert arms["K1"]["helps"] is False  # K1 - K2 is 0.005, below delta: the gain is not the vector's
    assert arms["K4"]["helps"] is False and len(arms["K4"]["down"]) == 1


def test_failed_check_stops_the_run(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)

    class Off:
        output_dir = tmp_path / "off"

        def __call__(self, config, dataset, fold):
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            expected = plan["check"]["expected"]
            (out / "result.json").write_text(json.dumps({**expected, "best_validation_mcc":
                                                         expected["best_validation_mcc"] + 1e-6}))  # fmt: skip

    with pytest.raises(RuntimeError, match="equivalence"):
        run(pilot, ROOT, fit_factory=lambda *a, **k: Off())
    assert json.loads((pilot.output_root / "plan_state.json").read_text())["check"]["status"] == "failed"


def test_run_refuses_without_a_release(tmp_path):
    pilot = _pilot(tmp_path)
    prepare_plan(pilot, ROOT)
    with pytest.raises(ValueError):
        run(pilot, ROOT, fit_factory=lambda *a, **k: None)


APPROVED_SHA256 = "dc91f0c27b092a6b53df6661c342742dd8249257001d789450ef3f3b4da3eefb"  # R-829


def test_the_contract_is_the_approved_one():
    from capsprom.data.loading import sha256_file

    assert sha256_file(CONFIG) == APPROVED_SHA256  # a change needs a new version


def test_the_release_targets_the_approved_contract_and_opens_only_training():
    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/modeling_pilot_k_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert release["scope"]["pilot_contract_sha256"] == APPROVED_SHA256
    assert set(release["execution_gates"]) == {"training_enabled"}
    assert check_release(path, "pilot_contract_sha256", APPROVED_SHA256, "training_enabled")
