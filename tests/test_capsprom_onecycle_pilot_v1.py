import dataclasses
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom.models.capsprom import CapsPromConfig  # noqa: E402
from capsprom.neural_training import (  # noqa: E402
    NeuralTrainingConfig,
    SimulatedFixedEpochInterruption,
    _serializable_contract,
    run_fixed_epoch_training,
    run_training_with_validation,
)
from capsprom.onecycle_pilot import ARMS, adjust_for, load_pilot, pilot_readout, run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_onecycle_pilot_v1.yaml"
SEQUENCES = ["ACGT" * 7 for _ in range(10)] + ["TGCA" * 7 for _ in range(10)]
LABELS = [0] * 10 + [1] * 10


def _config(tmp_path: Path, **changes) -> NeuralTrainingConfig:
    capsule = CapsPromConfig(
        sequence_length=28, convolution_filters=8, primary_channels=2, primary_dim=4,
        output_capsules=2, output_dim=4, decoder_hidden=(8, 8), routing_iterations=1,
        decoder_mode="disabled",
    )  # fmt: skip
    config = NeuralTrainingConfig(
        model_name="capsprom_basic", random_seed=42, validation_fraction=0.2, batch_size=8,
        learning_rate=0.001, maximum_epochs=4, patience=4, checkpoint_path=tmp_path / "best.pt",
        state_path=tmp_path / "state.json", capsule=capsule, reconstruction_weight=0.0,
    )  # fmt: skip
    return dataclasses.replace(config, **changes)


def _train(config):
    return run_training_with_validation(
        SEQUENCES[2:18], LABELS[2:18], SEQUENCES[:2] + SEQUENCES[18:], LABELS[:2] + LABELS[18:],
        config, "manifest", 0,
    )  # fmt: skip


def test_onecycle_steps_per_batch_over_all_epochs(tmp_path):
    import json

    config = _config(tmp_path, learning_rate_schedule="onecycle")
    assert _serializable_contract(config)["learning_rate_schedule"] == "onecycle"
    result = _train(config)
    assert result.epochs_completed == 4
    rates = [row["learning_rate"] for row in json.loads(config.state_path.read_text())["history"]]
    # 16 rows at batch 8: 2 batches per epoch, 8 steps; starts at max_lr / 25, peaks, anneals
    assert rates[0] == pytest.approx(0.001 / 25)
    assert max(rates) > rates[0] and rates[-1] < max(rates)
    latest = torch.load(tmp_path / "best.latest.pt", weights_only=False)
    assert latest["scheduler_state"]["_step_count"] == 1 + 4 * 2
    with pytest.raises(ValueError, match="one-cycle"):
        _config(tmp_path, learning_rate_schedule="onecycle", contract_version=6)


def test_onecycle_resume_is_exact(tmp_path):
    provenance = {"rule": "fixture_lower_median", "fold_best_epochs": [3] * 5}
    configs = {}
    for name in ("continuous", "resumed"):
        (tmp_path / name).mkdir()
        configs[name] = _config(tmp_path / name, learning_rate_schedule="onecycle", maximum_epochs=3, patience=3)
    run_fixed_epoch_training(SEQUENCES, LABELS, configs["continuous"], epochs=3, selection_provenance=provenance)
    with pytest.raises(SimulatedFixedEpochInterruption):
        run_fixed_epoch_training(SEQUENCES, LABELS, configs["resumed"], epochs=3,
                                 selection_provenance=provenance, interrupt_after_epoch=1)  # fmt: skip
    run_fixed_epoch_training(SEQUENCES, LABELS, configs["resumed"], epochs=3, selection_provenance=provenance)
    a, b = (torch.load(configs[n].checkpoint_path, weights_only=False) for n in ("continuous", "resumed"))
    assert a["scheduler_state"]["_step_count"] == b["scheduler_state"]["_step_count"] == 1 + 3 * 3
    assert all(torch.equal(a["model_state"][k], b["model_state"][k]) for k in a["model_state"])


def test_fixed_schedule_payload_is_unchanged(tmp_path):
    payload = _serializable_contract(_config(tmp_path))
    assert payload["learning_rate_schedule"] == "fixed" and "weight_decay" not in payload


def test_contract_loads_and_arms_set_schedule_and_patience(tmp_path):
    pilot = load_pilot(CONTRACT, ROOT)
    assert [b["id"] for b in pilot["base_configurations"]] == ["s20", "s47"]
    base = _config(tmp_path, maximum_epochs=50, patience=15)
    for arm, (schedule, patience) in ARMS.items():
        config = adjust_for(arm)(base)
        assert (config.learning_rate_schedule, config.patience) == (schedule, patience)
        assert config.capsule.vote_scaling == "inverse_sqrt" and config.weight_decay == 0.0


def test_run_refuses_without_a_release():
    with pytest.raises(ValueError, match="training_enabled is closed"):
        run(CONTRACT, ROOT, release_path=None)


def _plans(values):
    return {
        (seed, arm): {"jobs": [{"point_id": b, "dataset_id": d, "status": "completed",
                                "best_validation_mcc": values[arm] + 0.01 * seed * (arm == "fixed-50")}
                               for b in ("s20", "s47") for d in ("x", "y", "z")]}  # fmt: skip
        for seed in (0, 1, 2)
        for arm in ARMS
    }


def test_readout_decides_on_the_schedule_effect_only():
    result = pilot_readout(_plans({"fixed-50": 0.5, "onecycle-50": 0.6, "fixed-es": 0.4}))
    assert result["proposed"] == "onecycle-50" and result["noise_floor"] == pytest.approx(0.01)
    effect = result["epoch_rule_effect_descriptive"]["fixed-50_minus_fixed-es"]
    assert effect["median_difference"] == pytest.approx(0.11)
    same = pilot_readout(_plans({"fixed-50": 0.5, "onecycle-50": 0.51, "fixed-es": 0.4}))
    assert same["proposed"] == "fixed-50" and same["decision"] == "the fixed rate stays"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    import hashlib

    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/capsprom_onecycle_pilot_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("contract", "training_contract", "materialization_record"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"]
    digest = scope["contract_sha256"]
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open training_enabled"):
            check_release(path, "contract_sha256", digest, "training_enabled")
        release["execution_gates"]["training_enabled"] = True
        path = tmp_path / "authorized.yaml"
        path.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert check_release(path, "contract_sha256", digest, "training_enabled")
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_release(tmp_path / "both.yaml", "contract_sha256", digest, "training_enabled")
