"""The MAC counts against cases worked by hand, and the identity that ties the two models."""

import pytest

from capsprom.efficiency_axes import capsprom_macs, layered_cnn_macs
from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.cnnprom import CnnPromLayeredConfig
from capsprom.models.matched_cnn import d3_config

SMALL = CapsPromConfig(sequence_length=20, convolution_filters=3, convolution_kernel=5, primary_channels=2,
                       primary_dim=4, primary_kernel=3, primary_stride=2, output_dim=6, routing_iterations=3,
                       decoder_mode="disabled")


def test_capsprom_macs_by_hand():
    # stem: 16 positions x 3 filters x 4 channels x 5; primary: 7 positions x 8 outputs x 3 x 3
    # 14 primary capsules x 2 classes = 28 pairs; votes 28 x 4 x 6; routing (3 sums + 2 updates) x 28 x 6
    assert SMALL.primary_positions == 7 and SMALL.primary_capsules == 14
    assert capsprom_macs(SMALL) == {"stem_convolution": 960, "primary_convolution": 504, "votes": 672,
                                    "routing": 840, "decoder": 0, "total": 2976}


def test_uniform_coupling_is_one_sum_and_the_decoder_counts_when_built():
    uniform = CapsPromConfig(**{**SMALL.__dict__, "routing_mode": "uniform"})
    assert capsprom_macs(uniform)["routing"] == 28 * 6
    decoded = CapsPromConfig(**{**SMALL.__dict__, "decoder_mode": "masked_flatten", "decoder_hidden": (5, 7)})
    assert capsprom_macs(decoded)["decoder"] == 12 * 5 + 5 * 7 + 7 * 80


def test_layered_cnn_macs_by_hand():
    # layer 1: 20 - 5 + 1 = 16 positions x 3 x 4 x 5 = 960, pooled by 2 to 8
    # layer 2: (8 - 3) // 2 + 1 = 3 positions x 8 x 3 x 3 = 216; flattened 24
    config = CnnPromLayeredConfig(layers=((3, 5, 2), (8, 3, 0, 2)), sequence_length=20, dense_units=10)
    assert layered_cnn_macs(config) == {"convolutions": 1176, "dense": 240, "output": 20, "total": 1436}


def test_matched_cnn_shares_the_convolutions_and_swaps_votes_for_the_dense_layer():
    capsule, cnn = capsprom_macs(SMALL), layered_cnn_macs(d3_config(SMALL, 12))
    assert cnn["convolutions"] == capsule["stem_convolution"] + capsule["primary_convolution"]
    # dense width = output_capsules x output_dim reproduces the vote MACs exactly
    assert cnn["dense"] == capsule["votes"]


def test_unsupported_stems_are_refused():
    with pytest.raises(ValueError):
        capsprom_macs(CapsPromConfig(stem_normalization="batch_fixed"))
