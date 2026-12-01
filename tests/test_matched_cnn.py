import dataclasses

import pytest
import torch

from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.cnnprom import CnnPromLayered
from capsprom.models.matched_cnn import d3_config, matched_cnn, sensitivity_cnn

# configs/capsprom_basic_canonical_gpu_execution_v4.yaml, the reference X of E16's matched_reference trial.
REFERENCE = CapsPromConfig(
    convolution_filters=256, convolution_kernel=9, primary_channels=32, primary_dim=8, primary_kernel=9,
    primary_stride=2, routing_iterations=3, decoder_mode="disabled",
)  # fmt: skip


def _count(config):
    return sum(p.numel() for p in CnnPromLayered(config).parameters())


def test_reference_reproduces_the_matched_reference_trial():
    pair = matched_cnn(REFERENCE)
    assert pair.config.layers == ((256, 9, 0), (256, 9, 0, 2))  # stride-1 layers keep the three-value form
    assert (pair.config.dense_units, pair.parameters, pair.capsule_parameters) == (32, 869_986, 869_888)
    assert pair.matched and pair.config.stem_residual_blocks == 0


@pytest.mark.parametrize("blocks", [1, 2])
def test_residual_blocks_are_carried_and_matched(blocks):
    capsule = dataclasses.replace(REFERENCE, stem_residual_blocks=blocks)
    pair = matched_cnn(capsule)
    assert pair.config.stem_residual_blocks == blocks
    assert pair.capsule_parameters == 869_888 + blocks * (6 * 256**2 + 2 * 256)
    widths = range(max(1, pair.config.dense_units - 3), pair.config.dense_units + 4)
    gaps = [abs(_count(d3_config(capsule, w)) - pair.capsule_parameters) for w in widths]
    assert abs(pair.parameters - pair.capsule_parameters) == min(gaps)
    assert CnnPromLayered(pair.config)(torch.zeros(2, 81, 4)).shape == (2, 2)


def test_an_unmatchable_pair_is_flagged_and_the_sensitivity_uses_dense_128():
    tiny = CapsPromConfig(convolution_filters=8, primary_channels=2, primary_dim=4, decoder_mode="disabled",
                          output_dim=64, output_capsules=2)  # fmt: skip
    pair = matched_cnn(tiny)
    assert pair.config.dense_units >= 1
    assert pair.matched == (abs(pair.relative_difference) <= 0.05)
    sensitivity = sensitivity_cnn(REFERENCE)
    assert sensitivity.config.dense_units == 128 and sensitivity.capsule_parameters == 869_888
