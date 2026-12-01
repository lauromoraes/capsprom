"""The residual stem axis (R-371, R-416): B = 0 changes nothing, B > 0 adds 6F^2 + 2F per block."""

from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_rc import CapsPromRCConfig
from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig
from capsprom.neural_training import _serializable_contract
from capsprom.recon_global import model_contract
from capsprom.search import SearchSettings
from capsprom.search_spaces import CapsPromSearchSpace, CnnSearchSpace, check_round_trip

CAPSULE = CapsPromConfig(convolution_filters=32, primary_channels=4, decoder_mode="disabled")
SPACE_FIELDS = {"stem_residual_blocks": (0, 1, 2)}


def _count(model: torch.nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


def _one_hot(batch: int = 3, length: int = 81) -> torch.Tensor:
    return torch.nn.functional.one_hot(torch.randint(0, 4, (batch, length)), 4).float()


def test_capsprom_without_blocks_builds_and_draws_as_before():
    torch.manual_seed(0)
    model = CapsProm(CAPSULE)
    after_build = torch.rand(1)
    assert {key.split(".")[0] for key in model.state_dict()} == {
        "convolution",
        "primary_convolution",
        "digit_capsules",
    }
    torch.manual_seed(0)
    again = CapsProm(CapsPromConfig(**{**CAPSULE.__dict__, "stem_residual_blocks": 0}))
    assert torch.equal(torch.rand(1), after_build)
    inputs = _one_hot()
    assert torch.equal(model(inputs).scores, again(inputs).scores)


@pytest.mark.parametrize("blocks", [1, 2])
def test_capsprom_blocks_add_six_f_squared_plus_two_f(blocks):
    filters = CAPSULE.convolution_filters
    model = CapsProm(CapsPromConfig(**{**CAPSULE.__dict__, "stem_residual_blocks": blocks}))
    assert _count(model) - _count(CapsProm(CAPSULE)) == blocks * (6 * filters**2 + 2 * filters)
    assert model(_one_hot()).scores.shape == (3, 2)


def test_cnn_blocks_follow_the_first_layer():
    layers = ((32, 9, 2), (16, 5, 0))
    plain = CnnPromLayered(CnnPromLayeredConfig(layers=layers))
    model = CnnPromLayered(CnnPromLayeredConfig(layers=layers, stem_residual_blocks=2))
    assert _count(model) - _count(plain) == 2 * (6 * 32**2 + 2 * 32)
    assert model(_one_hot()).shape == (3, 2)


def test_models_that_run_their_own_stem_refuse_blocks():
    with pytest.raises(ValueError):
        CapsPromRCConfig(convolution_filters=32, primary_channels=4, primary_stride=1, stem_residual_blocks=1)
    with pytest.raises(ValueError):
        CapsPromConfig(stem_residual_blocks=-1)


@pytest.mark.parametrize("space_class, base", [(CapsPromSearchSpace, 10), (CnnSearchSpace, 12)])
def test_space_axis_is_last_and_absent_by_default(space_class, base):
    plain, extended = space_class(), space_class(**SPACE_FIELDS)
    assert (plain.dimensions, extended.dimensions) == (base, base + 1)
    u = [0.3] * base
    assert "stem_residual_blocks" not in plain.decode(u)
    for last, blocks in ((0.1, 0), (0.5, 1), (0.9, 2)):
        config = extended.decode([*u, last])
        assert {k: v for k, v in config.items() if k != "stem_residual_blocks"} == plain.decode(u)
        assert config["stem_residual_blocks"] == blocks
        check_round_trip(extended, config)
    assert extended.parameter_count(extended.decode([*u, 0.9])) > plain.parameter_count(plain.decode(u))


def test_identity_and_state_payload_omit_the_default():
    settings = SearchSettings(datasets=("a",), weights={"a": 1.0})
    assert settings.identity(CapsPromSearchSpace()) == settings.identity(
        CapsPromSearchSpace(stem_residual_blocks=(0,))
    )
    assert settings.identity(CapsPromSearchSpace()) != settings.identity(CapsPromSearchSpace(**SPACE_FIELDS))

    space = CapsPromSearchSpace(**SPACE_FIELDS)
    config = space.decode([0.5] * 10 + [0.9])
    training = {"runner_contract_version": 6, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    raw = model_contract("capsprom", config, training)
    assert raw["model"]["architecture"]["stem_residual_blocks"] == 2
    engine = _canonical_training_config(raw, 42, Path("job"))
    assert engine.capsule.stem_residual_blocks == 2
    assert _serializable_contract(engine)["capsule"]["stem_residual_blocks"] == 2

    plain = {k: v for k, v in config.items() if k != "stem_residual_blocks"}
    plain_engine = _canonical_training_config(model_contract("capsprom", plain, training), 42, Path("job"))
    assert "stem_residual_blocks" not in _serializable_contract(plain_engine)["capsule"]


def test_cnn_runner_path_carries_the_blocks():
    space = CnnSearchSpace(**SPACE_FIELDS)
    config = space.decode([0.0] + [0.5] * 11 + [0.5])
    training = {"runner_contract_version": 6, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    engine = _canonical_training_config(model_contract("cnn", config, training), 42, Path("job"))
    assert engine.cnnprom_layered.stem_residual_blocks == 1
    assert engine.capsule.stem_residual_blocks == 0
    payload = _serializable_contract(engine)
    assert payload["cnnprom_layered"]["stem_residual_blocks"] == 1
    assert "stem_residual_blocks" not in payload["capsule"]
