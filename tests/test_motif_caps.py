import itertools

import pytest
import torch

from capsprom.models.motif_caps import MotifCapsNet, sparsemax
from capsprom.models.spacing_caps import one_hot, synthetic_spacing_set


def test_sparsemax_is_a_sparse_distribution():
    logits = torch.tensor([[2.0, 1.0, -1.0], [0.0, 0.0, 0.0]])
    weights = sparsemax(logits)
    assert torch.allclose(weights.sum(-1), torch.ones(2))
    assert torch.allclose(weights[0], torch.tensor([1.0, 0.0, 0.0]))  # gap >= 1 leaves one winner
    assert torch.allclose(weights[1], torch.full((3,), 1 / 3))
    assert torch.allclose(sparsemax(logits.T, dim=0), weights.T)


def test_every_arm_builds_and_scores():
    x = one_hot(synthetic_spacing_set(4, seed=0)[0])
    for motif_layer, sparse, position in itertools.product((False, True), repeat=3):
        model = MotifCapsNet(motif_layer=motif_layer, sparse=sparse, position=position)
        assert model(x).shape == (4,)
        assert model.last_support >= 1


def test_content_heads_build_and_score_on_motif_capsules():
    x = one_hot(synthetic_spacing_set(4, seed=0)[0])
    for head in ({}, {"weights": "uniform"}, {"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"}):
        model = MotifCapsNet(motif_layer=True, sparse=False, position=False, window=9, dilation=4, head=head)
        assert model(x).shape == (4,)
        assert model.head.positions == 81 - 6 + 1 - 33 + 1 and model.last_support >= 1
    c10 = {"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"}
    model = MotifCapsNet(motif_layer=True, sparse=False, position=True, window=9, dilation=4, head=c10)
    assert model(x).shape == (4,) and model.head.weight.shape[2] == 8 + 1  # motif pose + position
    with pytest.raises(ValueError):
        MotifCapsNet(motif_layer=False, sparse=False, position=False, head={})


def test_dilated_window_reaches_38_nt_and_second_start_scores():
    x = one_hot(synthetic_spacing_set(4, seed=0)[0])
    model = MotifCapsNet(motif_layer=True, sparse=False, position=False, window=9, dilation=4,
                         nonlinearity="exp", gain_init=0.0)  # fmt: skip
    assert model(x).shape == (4,)
    assert model.bias.shape[1] == (81 - 6 + 1 - 33 + 1) * 4  # span 33 positions + 6-nt kernel = 38 nt
    primary = torch.randn(1, 76, 8, 4)
    assert torch.equal(model._motifs(primary)[0, 0], model._motifs(primary[:, ::4][:, :9].repeat_interleave(4, 1))[0, 0])
