from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.models.cnnprom import (
    CnnProm,
    CnnPromConfig,
    CnnPromLayered,
    CnnPromLayeredConfig,
    cnnprom_loss,
)
from capsprom.neural_training import NeuralTrainingConfig, _serializable_contract, build_neural_model

# Shapes and parameter counts of specs/cnnprom_published_architecture_baseline.md.
ARCHITECTURES = {
    "ecoli": (81, ((100, 7, 0), (150, 21, 12)), 600, 395_236),
    "bacillus": (81, ((100, 15, 2), (250, 17, 2)), 2_000, 687_736),
    "human_tata": (251, ((200, 21, 4),), 11_400, 1_476_586),
    "human_non_tata": (251, ((300, 21, 231),), 300, 64_286),
    "mouse_tata": (251, ((200, 21, 6),), 7_600, 990_186),
    "mouse_non_tata": (251, ((100, 15, 2), (250, 21, 2)), 12_250, 2_099_736),
    "arabidopsis_non_tata": (251, ((200, 21, 2),), 23_000, 2_961_386),
    "usual_81": (81, ((200, 21, 2),), 6_000, 785_386),
}


@pytest.mark.parametrize("name", sorted(ARCHITECTURES))
def test_shapes_and_parameter_counts(name):
    length, layers, flat, parameters = ARCHITECTURES[name]
    config = CnnPromLayeredConfig(layers=layers, sequence_length=length)
    model = CnnPromLayered(config)
    assert config.flattened_features == flat
    assert sum(p.numel() for p in model.parameters()) == parameters
    assert model(torch.zeros(3, length, 4)).shape == (3, 2)


def test_invalid_layers_are_rejected():
    with pytest.raises(ValueError):
        CnnPromLayeredConfig(layers=())
    with pytest.raises(ValueError):
        CnnPromLayeredConfig(layers=((100, 90, 0),))
    with pytest.raises(ValueError):
        CnnPromLayeredConfig(layers=((100, 7, -1),))


def test_ecoli_row_matches_the_pilot_model_with_the_same_weights():
    torch.manual_seed(0)
    reference = CnnProm(CnnPromConfig())
    layered = CnnPromLayered(CnnPromLayeredConfig(layers=((100, 7, 0), (150, 21, 12))))
    layered.features[0].load_state_dict(reference.first_convolution.state_dict())
    layered.features[2].load_state_dict(reference.second_convolution.state_dict())
    layered.dense.load_state_dict(reference.dense.state_dict())
    layered.output.load_state_dict(reference.output.state_dict())
    inputs = torch.nn.functional.one_hot(torch.randint(0, 4, (5, 81)), 4).float()
    assert torch.equal(layered(inputs), reference(inputs))


def _config(tmp_path: Path, **kwargs) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(
        random_seed=13,
        validation_fraction=0.2,
        batch_size=16,
        learning_rate=0.001,
        maximum_epochs=2,
        patience=1,
        checkpoint_path=tmp_path / "best.pt",
        state_path=tmp_path / "state.json",
        **kwargs,
    )


def test_existing_payloads_do_not_gain_the_new_field(tmp_path):
    ecoli = _config(tmp_path, model_name="cnnprom_ecoli", cnnprom=CnnPromConfig())
    capsprom = _config(tmp_path, model_name="capsprom_basic")
    for config in (ecoli, capsprom):
        assert "cnnprom_layered" not in _serializable_contract(config)
    assert set(_serializable_contract(ecoli)) - set(_serializable_contract(capsprom)) == {"cnnprom"}


def test_model_name_and_architecture_must_agree(tmp_path):
    layered = CnnPromLayeredConfig(layers=((200, 21, 2),))
    with pytest.raises(ValueError):
        _config(tmp_path, model_name="cnnprom_layered")
    with pytest.raises(ValueError):
        _config(tmp_path, model_name="capsprom_basic", cnnprom_layered=layered)
    with pytest.raises(ValueError):
        _config(
            tmp_path,
            model_name="cnnprom_layered",
            cnnprom_layered=CnnPromLayeredConfig(layers=((200, 21, 2),), sequence_length=251),
        )


def test_canonical_contract_builds_the_layered_model(tmp_path):
    raw = {
        "model": {
            "name": "cnnprom_layered",
            "input": {"sequence_length": 251, "channels": 4},
            "architecture": {"layers": [[300, 21, 231]], "dense_units": 128},
        },
        "training": {"batch_size": 16, "learning_rate": 0.001, "runner_contract_version": 7},
    }
    config = _canonical_training_config(raw, seed=13, job_dir=tmp_path)
    assert config.model_name == "cnnprom_layered"
    assert config.capsule.sequence_length == 251
    model = build_neural_model(config)
    assert isinstance(model, CnnPromLayered)
    assert _serializable_contract(config)["cnnprom_layered"]["layers"] == ((300, 21, 231),)
    features = torch.nn.functional.one_hot(torch.randint(0, 4, (4, 251)), 4).float()
    loss = cnnprom_loss(model(features), torch.tensor([0, 1, 0, 1]))
    loss.backward()
    assert torch.isfinite(loss)


def test_stride_one_layers_keep_the_three_value_form():
    config = CnnPromLayeredConfig(layers=((200, 21, 2, 1),))
    assert config.layers == ((200, 21, 2),)
    assert config == CnnPromLayeredConfig(layers=((200, 21, 2),))


def test_strided_layer_matches_the_matched_reference_cnn():
    config = CnnPromLayeredConfig(layers=((256, 9, 0), (256, 9, 0, 2)), dense_units=32)
    model = CnnPromLayered(config)
    assert config.output_positions == 33
    assert sum(p.numel() for p in model.parameters()) == 869_986
    assert model(torch.zeros(2, 81, 4)).shape == (2, 2)


def test_invalid_stride_is_rejected():
    with pytest.raises(ValueError):
        CnnPromLayeredConfig(layers=((100, 7, 0, 0),))
