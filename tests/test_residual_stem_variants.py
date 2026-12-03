"""The revised residual block variants (specs/residual_stem_block_v2_proposal.md, R-465 to R-486)."""

import dataclasses
from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_rc import CapsPromRCConfig
from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig
from capsprom.models.matched_cnn import d3_config
from capsprom.models.residual import STEM_RESIDUAL_VARIANTS, stem_residual_blocks
from capsprom.neural_training import _serializable_contract
from capsprom.recon_global import model_contract

# s20 and s47 of the E15 study, as in the pilot contracts
S20 = CapsPromConfig(convolution_filters=480, convolution_kernel=13, primary_channels=12, primary_dim=8,
                     primary_kernel=11, primary_stride=1, routing_iterations=4, decoder_mode="disabled")  # fmt: skip
S47 = CapsPromConfig(convolution_filters=224, convolution_kernel=13, primary_channels=28, primary_dim=11,
                     primary_kernel=7, primary_stride=1, routing_iterations=2, decoder_mode="disabled")  # fmt: skip
# Section 2 of the proposal: total parameters at B = 2
TABLE = {
    "post_add": (3_480_384, 1_719_060),
    "identity_start": (3_480_384, 1_719_060),
    "bottleneck": (1_031_904, 1_185_716),
    "dilated": (3_480_384, 1_719_060),
    "bn_branch": (3_484_224, 1_720_852),
}


def _count(model: torch.nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


@pytest.mark.parametrize("variant", STEM_RESIDUAL_VARIANTS)
def test_parameter_counts_match_the_proposal(variant):
    for base, total in zip((S20, S47), TABLE[variant]):
        config = dataclasses.replace(base, stem_residual_blocks=2, stem_residual_variant=variant)
        assert _count(CapsProm(config)) == total


@pytest.mark.parametrize("variant", STEM_RESIDUAL_VARIANTS[1:])
def test_new_variants_start_as_the_identity(variant):
    torch.manual_seed(0)
    blocks = torch.nn.Sequential(*stem_residual_blocks(16, 2, variant)).train()
    features = torch.relu(torch.randn(4, 16, 30))
    assert torch.equal(blocks(features), features)
    loss = blocks(features).pow(2).sum()
    loss.backward()  # the zeroed layer still learns
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for p in blocks.parameters())


def test_dilated_doubles_the_dilation_per_block():
    blocks = stem_residual_blocks(8, 2, "dilated")
    assert [(b.conv_a.dilation[0], b.conv_b.dilation[0]) for b in blocks] == [(1, 1), (2, 2)]


def test_default_variant_is_the_original_block_bit_for_bit():
    small = CapsPromConfig(convolution_filters=32, primary_channels=4, decoder_mode="disabled",
                           stem_residual_blocks=1)  # fmt: skip
    torch.manual_seed(0)
    a = CapsProm(small)
    torch.manual_seed(0)
    b = CapsProm(dataclasses.replace(small, stem_residual_variant="post_add"))
    assert all(torch.equal(a.state_dict()[k], v) for k, v in b.state_dict().items())


def test_variant_needs_blocks_and_models_without_blocks_refuse_it():
    with pytest.raises(ValueError, match="needs stem_residual_blocks"):
        CapsPromConfig(stem_residual_variant="identity_start")
    with pytest.raises(ValueError, match="must be one of"):
        CapsPromConfig(stem_residual_blocks=1, stem_residual_variant="other")
    with pytest.raises(ValueError, match="needs stem_residual_blocks"):
        CnnPromLayeredConfig(layers=((32, 9, 2),), stem_residual_variant="bottleneck")
    with pytest.raises(ValueError):
        CapsPromRCConfig(decoder_mode="disabled", stem_residual_variant="bn_branch")


def test_cnn_and_matched_cnn_carry_the_variant():
    config = CnnPromLayeredConfig(layers=((32, 9, 2), (16, 5, 0)), stem_residual_blocks=2,
                                  stem_residual_variant="bottleneck")  # fmt: skip
    assert CnnPromLayered(config)(torch.zeros(3, 81, 4)).shape == (3, 2)
    capsule = dataclasses.replace(S47, stem_residual_blocks=1, stem_residual_variant="dilated")
    assert d3_config(capsule, 64).stem_residual_variant == "dilated"


def test_runner_path_carries_the_variant_and_omits_the_default():
    training = {"runner_contract_version": 6, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    base = {"convolution_filters": 32, "convolution_kernel": 9, "primary_channels": 4, "primary_dim": 8,
            "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2,
            "routing_gradient_mode": "full", "learning_rate": 0.001, "batch_size": 8,
            "stem_residual_blocks": 2}  # fmt: skip
    engine = _canonical_training_config(
        model_contract("capsprom", {**base, "stem_residual_variant": "bn_branch"}, training), 42, Path("job")
    )
    assert engine.capsule.stem_residual_variant == "bn_branch"
    assert _serializable_contract(engine)["capsule"]["stem_residual_variant"] == "bn_branch"
    plain = _canonical_training_config(model_contract("capsprom", base, training), 42, Path("job"))
    assert "stem_residual_variant" not in _serializable_contract(plain)["capsule"]
