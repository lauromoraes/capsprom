import itertools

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
