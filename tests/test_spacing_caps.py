"""Spacing-capsule prototype (R-346) on synthetic sequences only."""

import numpy as np
import torch

from capsprom.models.spacing_caps import (
    MINUS_10,
    MINUS_35,
    NEGATIVE_SPACERS,
    POSITIVE_SPACERS,
    SpacingCapsules,
    one_hot,
    synthetic_spacing_set,
)


def test_generator_plants_both_hexamers_and_labels_by_spacer():
    sequences, labels, spacers = synthetic_spacing_set(200, seed=3)
    assert labels.tolist() == [i % 2 for i in range(200)]
    for sequence, label, spacer in zip(sequences, labels, spacers, strict=True):
        assert len(sequence) == 81 and spacer in (POSITIVE_SPACERS if label else NEGATIVE_SPACERS)
        starts = [i for i in range(81 - 5) if sequence[i : i + 6] == MINUS_35]
        assert any(sequence[s + 6 + spacer : s + 12 + spacer] == MINUS_10 for s in starts)


def test_start_grid_and_sigma_bounds():
    model = SpacingCapsules(parts=2, parents=5, delta_range=20.0, sigma=6.0)
    assert model.delta[0].tolist() == [0.0] * 5
    assert model.delta[1].tolist() == [-20.0, -10.0, 0.0, 10.0, 20.0]
    assert torch.allclose(model.sigma, torch.full((5,), 6.0))
    with torch.no_grad():
        model.sigma_raw.fill_(1e3)
        assert torch.allclose(model.sigma, torch.full((5,), 15.0))
        model.sigma_raw.fill_(-1e3)
        assert torch.allclose(model.sigma, torch.full((5,), 1.0))


def _hand_set(use_position: bool) -> SpacingCapsules:
    model = SpacingCapsules(parts=2, parents=1, sigma=1.0, use_position=use_position)
    with torch.no_grad():
        for part, motif in enumerate((MINUS_35, MINUS_10)):
            model.detect.weight[part] = 4 * (2 * one_hot([motif])[0] - 1)
            model.detect.bias[part] = -4 * 5.5
        model.delta[:] = torch.tensor([[0.0], [-23.0]])  # -10 part votes back by 6 + 17 nt
        model.sigma_raw.fill_(-1e3)  # sigma = 1
        model.head.weight.fill_(1.0)
        model.head.bias.fill_(0.0)
    return model


def test_hand_set_capsules_separate_by_spacing_and_the_ablation_cannot():
    sequences, labels, _ = synthetic_spacing_set(200, seed=4)
    x = one_hot(sequences)
    with torch.no_grad():
        scores = _hand_set(True)(x).numpy()
        flat = _hand_set(False)(x).numpy()
    assert scores[labels == 1].min() > scores[labels == 0].max()
    assert np.ptp(flat) < 0.05  # both hexamers are always present: no signal without position
