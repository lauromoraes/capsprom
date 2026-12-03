import dataclasses
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom.models.capsprom import CapsPromConfig  # noqa: E402
from capsprom.neural_training import (  # noqa: E402
    NeuralTrainingConfig,
    _build_optimizer,
    _serializable_contract,
    build_neural_model,
    run_training_with_validation,
)
from capsprom.weight_decay_pilot import ARMS, adjust_for, load_pilot, readout, run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_weight_decay_pilot_v1.yaml"


def _config(tmp_path: Path, **changes) -> NeuralTrainingConfig:
    capsule = CapsPromConfig(
        sequence_length=28, convolution_filters=8, primary_channels=2, primary_dim=4,
        output_capsules=2, output_dim=4, decoder_hidden=(8, 8), routing_iterations=1,
        decoder_mode="disabled",
    )  # fmt: skip
    config = NeuralTrainingConfig(
        model_name="capsprom_basic", random_seed=42, validation_fraction=0.2, batch_size=8,
        learning_rate=0.001, maximum_epochs=2, patience=2, checkpoint_path=tmp_path / "best.pt",
        state_path=tmp_path / "state.json", capsule=capsule, reconstruction_weight=0.0,
    )  # fmt: skip
    return dataclasses.replace(config, **changes)


def test_default_keeps_adam_and_the_payload(tmp_path):
    config = _config(tmp_path)
    assert "weight_decay" not in _serializable_contract(config)
    optimizer = _build_optimizer(build_neural_model(config), config)
    assert type(optimizer) is torch.optim.Adam and optimizer.defaults["weight_decay"] == 0
    decayed = _config(tmp_path, weight_decay=1e-3)
    assert _serializable_contract(decayed) == {**_serializable_contract(config), "weight_decay": 1e-3}
    optimizer = _build_optimizer(build_neural_model(decayed), decayed)
    assert type(optimizer) is torch.optim.AdamW and optimizer.defaults["weight_decay"] == 1e-3
    with pytest.raises(ValueError, match="weight_decay"):
        _config(tmp_path, weight_decay=-1e-4)


def test_adamw_trains_and_changes_the_weights(tmp_path):
    sequences = ["ACGT" * 7 for _ in range(10)] + ["TGCA" * 7 for _ in range(10)]
    labels = [0] * 10 + [1] * 10
    for name, decay in (("adam", 0.0), ("adamw", 1e-2)):
        folder = tmp_path / name
        folder.mkdir()
        config = _config(folder, weight_decay=decay)
        result = run_training_with_validation(
            sequences[2:18], labels[2:18], sequences[:2] + sequences[18:], labels[:2] + labels[18:],
            config, "manifest", 0,
        )  # fmt: skip
        assert result.epochs_completed >= 1
    adam = torch.load(tmp_path / "adam" / "best.pt", weights_only=False)
    adamw = torch.load(tmp_path / "adamw" / "best.pt", weights_only=False)
    adam = adam.get("model_state", adam)
    adamw = adamw.get("model_state", adamw)
    assert any(not torch.equal(adam[k], adamw[k]) for k in adam if torch.is_tensor(adam[k]))


def test_contract_loads_and_arms_set_f1_and_decay(tmp_path):
    pilot = load_pilot(CONTRACT, ROOT)
    assert [b["id"] for b in pilot["base_configurations"]] == ["s20", "s47"]
    config = adjust_for(ARMS["adamw-1e-3"])(_config(tmp_path))
    assert config.capsule.vote_scaling == "inverse_sqrt" and config.weight_decay == 1e-3
    assert adjust_for(0.0)(_config(tmp_path)).weight_decay == 0.0


def test_run_refuses_without_a_release():
    with pytest.raises(ValueError, match="training_enabled is closed"):
        run(CONTRACT, ROOT, release_path=None)


def _plans(scores):
    """scores[(seed, arm)] -> mcc for every (base, dataset) cell."""
    return {
        key: {"jobs": [{"point_id": b, "dataset_id": d, "status": "completed",
                        "best_validation_mcc": value + (0.01 * seed if arm == "adam" else 0.0)}
                       for b in ("s20", "s47") for d in ("x", "y", "z")]}  # fmt: skip
        for key, value in scores.items()
        for seed, arm in [key]
    }


def test_readout_applies_the_decision_rule():
    seeds = (0, 1, 2)
    base = {(s, a): 0.5 for s in seeds for a in ARMS}
    # control varies by 0.01 per seed: sd 0.01, the noise floor; mean control 0.51
    result = readout(_plans({**base, **{(s, "adamw-1e-3"): 0.6 for s in seeds}}))
    assert result["noise_floor"] == pytest.approx(0.01)
    assert result["proposed"] == "adamw-1e-3"
    assert result["arms"]["adamw-1e-3"]["median_difference"] == pytest.approx(0.09)
    # a collapse makes the arm ineligible; Adam stays when no eligible arm beats the floor
    collapsed = readout(_plans({**base, **{(s, "adamw-1e-3"): 0.6 for s in seeds}, (0, "adamw-1e-3"): 0.0}))
    assert collapsed["arms"]["adamw-1e-3"]["eligible"] is False
    assert collapsed["proposed"] == "adam"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    import hashlib

    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/capsprom_weight_decay_pilot_v1_release_v2.yaml"  # v1 targets contract 0.1.0, superseded (R-494)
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
