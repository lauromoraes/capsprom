"""Reverse-complement equivariance of the draft RC CapsProm, on random weights and sequences."""

import pytest
import torch

from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_rc import CapsPromRC, CapsPromRCConfig, reverse_complement_one_hot

WIDTHS = dict(convolution_filters=16, primary_channels=6, primary_dim=4, output_dim=8, routing_iterations=3)


def _batch(n: int = 5) -> torch.Tensor:
    generator = torch.Generator().manual_seed(0)
    return torch.nn.functional.one_hot(torch.randint(0, 4, (n, 81), generator=generator), 4).double()


def _model(**overrides) -> CapsPromRC:
    torch.manual_seed(1)
    return CapsPromRC(CapsPromRCConfig(**(WIDTHS | overrides))).double()


def test_reverse_complement_matches_the_string_definition():
    one_hot = torch.nn.functional.one_hot(torch.tensor([[0, 0, 2, 3, 1]]), 4)  # AAGTC
    assert reverse_complement_one_hot(one_hot).argmax(-1).tolist() == [[2, 0, 1, 3, 3]]  # GACTT


@pytest.mark.parametrize("stride", [1, 2])
def test_primary_capsules_are_permuted_by_the_reverse_complement(stride):
    model, x = _model(primary_stride=stride), _batch()
    forward, reverse = model.primary_capsules(x), model.primary_capsules(reverse_complement_one_hot(x))
    torch.testing.assert_close(reverse[:, 0], forward[:, 1].flip(2))
    torch.testing.assert_close(reverse[:, 1], forward[:, 0].flip(2))


def test_the_invariant_head_scores_a_sequence_and_its_reverse_complement_alike():
    model, x = _model(head="invariant"), _batch()
    forward, reverse = model(x), model(reverse_complement_one_hot(x))
    torch.testing.assert_close(reverse.capsules, forward.capsules)
    torch.testing.assert_close(reverse.scores, forward.scores)
    forward.scores.sum().backward()
    assert model.digit_capsules.half_weight.grad is not None


def test_the_oriented_head_keeps_the_strand():
    model, x = _model(), _batch()
    assert not torch.allclose(model(x).scores, model(reverse_complement_one_hot(x)).scores)


def test_shared_weights_halve_the_stem_and_primary_parameters():
    cfg = WIDTHS | dict(primary_stride=2)
    base = CapsProm(CapsPromConfig(**cfg, decoder_mode="disabled"))
    oriented, invariant = _model(primary_stride=2), _model(primary_stride=2, head="invariant")
    count = lambda module: sum(p.numel() for p in module.parameters())  # noqa: E731
    assert count(oriented.stem) * 2 == count(base.convolution)
    assert count(oriented.primary) * 2 == count(base.primary_convolution)
    assert count(oriented.digit_capsules) == count(base.digit_capsules)
    assert count(invariant.digit_capsules) * 2 == count(base.digit_capsules)


@pytest.mark.parametrize(
    "overrides, message",
    [
        (dict(primary_kernel=10, primary_stride=2), "not RC-symmetric"),
        (dict(convolution_filters=15), "must be even"),
        (dict(decoder_mode="masked_flatten"), "without the decoder"),
        (dict(head="both"), "head must be"),
    ],
)
def test_config_refuses_what_breaks_equivariance(overrides, message):
    with pytest.raises(ValueError, match=message):
        CapsPromRCConfig(**(WIDTHS | overrides))
