"""N0 stem normalization and F1 bounded vote sum (R-436, R-443, R-444): off changes nothing."""

import dataclasses

import pytest
import torch

from capsprom.models.capsprom import CapsProm, CapsPromConfig, squash
from capsprom.models.capsprom_efficient import check_efficient
from capsprom.models.capsprom_rc import CapsPromRCConfig
from capsprom.models.matched_cnn import d3_config

CAPSULE = CapsPromConfig(convolution_filters=32, primary_channels=4, decoder_mode="disabled")
N0 = dataclasses.replace(CAPSULE, stem_normalization="batch_fixed")
F1 = dataclasses.replace(CAPSULE, vote_scaling="inverse_sqrt")


def _one_hot(batch: int = 6) -> torch.Tensor:
    return torch.nn.functional.one_hot(torch.randint(0, 4, (batch, 81)), 4).float()


def _parameters(model: torch.nn.Module) -> dict[str, torch.Tensor]:
    return dict(model.named_parameters())


def test_off_is_the_original_model():
    torch.manual_seed(0)
    model = CapsProm(CAPSULE)
    assert not hasattr(model, "stem_normalization")
    assert model.digit_capsules.vote_scale == 1.0
    assert {key.split(".")[0] for key in model.state_dict()} == {"convolution", "primary_convolution", "digit_capsules"}


@pytest.mark.parametrize("capsule", [N0, F1, dataclasses.replace(N0, vote_scaling="inverse_sqrt")])
def test_arms_keep_the_parameters_and_their_initial_values(capsule):
    torch.manual_seed(0)
    original = CapsProm(CAPSULE)
    torch.manual_seed(0)
    arm = CapsProm(capsule)
    assert _parameters(arm).keys() == _parameters(original).keys()
    assert all(torch.equal(p, _parameters(original)[k]) for k, p in _parameters(arm).items())


def test_n0_is_one_parameter_free_batch_norm_before_the_relu():
    model = CapsProm(N0)
    norms = [m for m in model.modules() if isinstance(m, torch.nn.BatchNorm2d)]
    assert len(norms) == 1 and not list(norms[0].parameters())
    assert norms[0].running_var.shape == (CAPSULE.convolution_filters,)
    model.train()
    inputs = _one_hot(16)
    model(inputs)
    stem = model.stem_normalization(model.convolution(model._channels_first(inputs)))
    assert torch.allclose(stem.mean(dim=(0, 2, 3)), torch.zeros(CAPSULE.convolution_filters), atol=1e-5)


def test_n0_evaluation_output_does_not_depend_on_the_batch():
    model = CapsProm(N0)
    model.train()
    model(_one_hot(32))
    model.eval()
    inputs = _one_hot(8)
    with torch.no_grad():
        whole = model(inputs).scores
        alone = torch.cat([model(inputs[i : i + 1]).scores for i in range(8)])
    assert torch.allclose(whole, alone, atol=1e-6)


def test_f1_divides_the_coupled_sum_by_the_square_root_of_the_primary_count():
    capsule = dataclasses.replace(F1, routing_mode="uniform")
    torch.manual_seed(0)
    model = CapsProm(capsule)
    assert model.digit_capsules.vote_scale == pytest.approx(capsule.primary_capsules**-0.5)
    primary = squash(torch.randn(3, capsule.primary_capsules, capsule.primary_dim))
    votes = torch.einsum("bid,ijdo->bijo", primary, model.digit_capsules.weight)
    expected = squash(0.5 * votes.sum(dim=1) / capsule.primary_capsules**0.5)
    assert torch.allclose(model.digit_capsules(primary), expected, atol=1e-6)


def test_unknown_values_are_refused():
    with pytest.raises(ValueError, match="stem_normalization"):
        dataclasses.replace(CAPSULE, stem_normalization="batch")
    with pytest.raises(ValueError, match="vote_scaling"):
        dataclasses.replace(CAPSULE, vote_scaling="mean")


@pytest.mark.parametrize("capsule", [N0, F1])
def test_models_with_their_own_stem_refuse_the_arms(capsule):
    rc_fields = {**dataclasses.asdict(capsule), "primary_channels": 4}
    if capsule is F1:  # the RC model applies F1 since pilot U (R-535); it still refuses N0
        assert CapsPromRCConfig(**rc_fields).vote_scaling == "inverse_sqrt"
    else:
        with pytest.raises(ValueError, match="no stem normalization"):
            CapsPromRCConfig(**rc_fields)
    with pytest.raises(ValueError, match="no stem normalization"):
        check_efficient("capsprom_effcaps", capsule)
    if capsule is F1:  # F1 is capsule-side; the matched CNN keeps the stem and drops it (R-730)
        assert d3_config(capsule, 128).layers == d3_config(CAPSULE, 128).layers
    else:
        with pytest.raises(ValueError, match="no stem normalization"):
            d3_config(capsule, 128)
