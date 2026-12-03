"""Reverse-complement equivariance of the draft RC CapsProm, on random weights and sequences."""

import pytest
import torch

from capsprom.models.capsprom import CapsProm, CapsPromConfig, DynamicRoutingCapsules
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
        (dict(head="signed"), "0 < rc_minus_dims"),
        (dict(head="signed", rc_minus_dims=8), "0 < rc_minus_dims"),
        (dict(rc_minus_dims=2), "need the signed head"),
        (dict(head="invariant", oriented_bias=True), "need the signed head"),
        (dict(stem_normalization="batch_fixed"), "no stem normalization"),
        (dict(stem_dropout=0.1), "no stem normalization or stem dropout"),
    ],
)
def test_config_refuses_what_breaks_equivariance(overrides, message):
    with pytest.raises(ValueError, match=message):
        CapsPromRCConfig(**(WIDTHS | overrides))


SIGNED = dict(head="signed", rc_minus_dims=3)


def _final_sums(model: CapsPromRC, x: torch.Tensor) -> torch.Tensor:
    routing = model.digit_capsules
    routing.record_routing = True
    model(x)
    routing.record_routing = False
    return routing.last_routing[2]


def _with_beta(**overrides) -> CapsPromRC:
    model = _model(**(SIGNED | dict(oriented_bias=True) | overrides))
    with torch.no_grad():
        model.digit_capsules.beta.normal_()
    return model


@pytest.mark.parametrize("stride", [1, 2])
def test_the_signed_head_sum_flips_sign_on_the_minus_components(stride):
    model, x = _model(primary_stride=stride, **SIGNED), _batch()
    forward, reverse = _final_sums(model, x), _final_sums(model, reverse_complement_one_hot(x))
    torch.testing.assert_close(reverse, forward * model.digit_capsules.pose_sign)
    torch.testing.assert_close(model(reverse_complement_one_hot(x)).scores, model(x).scores)


def test_beta_starts_at_zero_so_the_biased_head_starts_invariant():
    model, x = _model(oriented_bias=True, **SIGNED), _batch()
    assert not model.digit_capsules.beta.any()
    torch.testing.assert_close(model(reverse_complement_one_hot(x)).scores, model(x).scores)


def test_beta_adds_exactly_the_antisymmetric_term_and_is_additive_over_capsules():
    model, x = _with_beta(), _batch()
    beta = model.digit_capsules.readout_bias
    forward, reverse = _final_sums(model, x), _final_sums(model, reverse_complement_one_hot(x))
    gap = (forward + beta).square().sum(-1) - (reverse + beta).square().sum(-1)
    terms = model.oriented_contributions(x)
    torch.testing.assert_close(gap, 4 * terms.sum((2, 3, 4)))
    torch.testing.assert_close(terms.sum((2, 3, 4)), (forward[..., -3:] * beta[:, -3:]).sum(-1))
    scores, reverse_scores = model(x).scores, model(reverse_complement_one_hot(x)).scores
    assert torch.equal(scores > reverse_scores, gap > 0)
    scores.sum().backward()
    assert model.digit_capsules.beta.grad is not None


def test_f1_scales_the_vote_sum_as_in_the_base_layer():
    for head, extra in (("oriented", {}), ("signed", dict(rc_minus_dims=3))):
        # One iteration keeps the coupling uniform, so only the scale differs.
        plain = _model(head=head, routing_iterations=1, **extra)
        scaled = _model(head=head, routing_iterations=1, vote_scaling="inverse_sqrt", **extra)
        n = plain.config.primary_capsules
        torch.testing.assert_close(_final_sums(scaled, _batch()) * n**0.5, _final_sums(plain, _batch()))


def test_the_readout_bias_leaves_the_base_layer_unchanged():
    torch.manual_seed(3)
    layer, inputs = DynamicRoutingCapsules(12, 4, 2, 8, 3).double(), torch.randn(5, 12, 4).double()
    assert layer.readout_bias is None and not layer.record_routing
    first = layer(inputs)
    layer.record_routing = True
    torch.testing.assert_close(layer(inputs), first)
    assert layer.last_routing[2].shape == (5, 2, 8)


def test_the_pose_sign_is_not_saved_so_pilot_r_checkpoints_still_load():
    invariant = _model(head="invariant")
    assert "digit_capsules.pose_sign" not in invariant.state_dict()
    _model(head="invariant").load_state_dict(invariant.state_dict())
