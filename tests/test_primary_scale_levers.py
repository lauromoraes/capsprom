"""Primary normalization (R-706) and the F3 patience floor (R-713): off changes nothing."""

import dataclasses
import json
from pathlib import Path

import pytest
import torch

from capsprom import neural_training
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_efficient import check_efficient
from capsprom.models.capsprom_rc import CapsPromRCConfig
from capsprom.models.matched_cnn import d3_config
from capsprom.neural_training import NeuralTrainingConfig, _serializable_contract, run_training_only

CAPSULE = CapsPromConfig(convolution_filters=32, primary_channels=4, decoder_mode="disabled")
PN = dataclasses.replace(CAPSULE, primary_normalization="batch")
SMALL = CapsPromConfig(sequence_length=28, convolution_filters=8, primary_channels=2, primary_dim=4,
                       output_dim=4, routing_iterations=1, decoder_mode="disabled")  # fmt: skip


def _one_hot(batch: int) -> torch.Tensor:
    return torch.nn.functional.one_hot(torch.randint(0, 4, (batch, 81)), 4).float()


def _training(tmp_path: Path, **fields) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(model_name="capsprom_basic", random_seed=1, validation_fraction=0.2, batch_size=4,
                                learning_rate=0.001, maximum_epochs=8, patience=2, reconstruction_weight=0.0,
                                checkpoint_path=tmp_path / "best.pt", state_path=tmp_path / "state.json",
                                **{"capsule": SMALL, **fields})  # fmt: skip


def test_batch_normalization_adds_only_its_layer_and_keeps_the_stream():
    torch.manual_seed(0)
    plain = dict(CapsProm(CAPSULE).named_parameters())
    torch.manual_seed(0)
    arm = dict(CapsProm(PN).named_parameters())
    assert set(arm) - set(plain) == {"primary_normalization.weight", "primary_normalization.bias"}
    assert all(torch.equal(arm[k], p) for k, p in plain.items())


def test_the_primary_pre_squash_norm_starts_near_sqrt_d_in_whatever_the_stem_scale():
    torch.manual_seed(0)
    model = CapsProm(PN).train()
    with torch.no_grad():
        model.convolution.weight.mul_(1e3)  # a stem far out of range, as with residual blocks (R-647)
    seen = {}
    model.primary_normalization.register_forward_hook(lambda _m, _a, out: seen.update(primary=out))
    model(_one_hot(64))
    p = seen["primary"].reshape(64, PN.primary_channels, PN.primary_dim, PN.primary_positions)
    norms = torch.linalg.vector_norm(p, dim=2)
    assert norms.mean().item() == pytest.approx(PN.primary_dim**0.5, rel=0.15)


def test_off_is_absent_from_the_payload_and_on_is_written(tmp_path):
    plain = _serializable_contract(_training(tmp_path))
    assert "primary_normalization" not in plain["capsule"] and "patience_floor_mcc" not in plain
    lever = _training(tmp_path, capsule=dataclasses.replace(SMALL, primary_normalization="batch"),
                      patience_floor_mcc=0.05)  # fmt: skip
    payload = _serializable_contract(lever)
    assert payload["capsule"]["primary_normalization"] == "batch" and payload["patience_floor_mcc"] == 0.05


def test_unknown_values_and_models_without_the_layer_are_refused(tmp_path):
    with pytest.raises(ValueError, match="primary_normalization"):
        dataclasses.replace(CAPSULE, primary_normalization="layer")
    with pytest.raises(ValueError, match="no primary normalization"):
        CapsPromRCConfig(**{**dataclasses.asdict(PN), "decoder_mode": "disabled"})
    with pytest.raises(ValueError, match="no primary normalization"):
        check_efficient("capsprom_effcaps", PN)
    with pytest.raises(ValueError, match="no primary normalization"):
        d3_config(PN, 128)
    with pytest.raises(ValueError, match="patience_floor_mcc needs"):
        _training(tmp_path, patience_floor_mcc=0.05, selection_metric="validation_accuracy")


def _scripted(monkeypatch, mccs):
    scores = iter(mccs)
    monkeypatch.setattr(neural_training, "_validate", lambda *_a: {
        "validation_mcc": next(scores), "validation_loss": 1.0, "validation_accuracy": 0.5})


@pytest.mark.parametrize("floor, epochs", [(None, 3), (0.05, 6)])
def test_patience_waits_below_the_floor_and_counts_from_it(tmp_path, monkeypatch, floor, epochs):
    # Best MCC 0.0 from epoch 1; reaches 0.3 at epoch 4; then flat.
    _scripted(monkeypatch, [0.0, 0.0, 0.0, 0.3, 0.3, 0.3, 0.3, 0.3])
    sequences, labels = ["ACGT" * 7, "TGCA" * 7] * 10, [0, 1] * 10
    result = run_training_only(sequences, labels, _training(tmp_path, patience_floor_mcc=floor))
    assert result.epochs_completed == epochs
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["best_epoch"] == (1 if floor is None else 4)
