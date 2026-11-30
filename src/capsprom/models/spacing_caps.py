"""Capsules whose pose carries sequence position, and a synthetic spacing benchmark.

Exploratory prototype (not a contract arm). Each part capsule j finds one motif type by a
soft-argmax over positions, giving a soft position p_j and a presence s_j. It votes for
the position of each parent capsule k as p_j + delta_jk, where delta is learned in
nucleotides. Routing clusters the votes in one dimension with a Gaussian kernel of learned
width sigma_k, so a parent fires only when its parts sit at the right relative spacing.

The benchmark plants a -35 hexamer (TTGACA) and a -10 hexamer (TATAAT) in every sequence of
both classes; only the spacer length separates them (15-19 nt positive, outside negative),
so a convolution with global max pooling cannot separate the classes while the spacing
capsules can. No project dataset is read.
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn

MINUS_35, MINUS_10 = "TTGACA", "TATAAT"
POSITIVE_SPACERS = tuple(range(15, 20))
NEGATIVE_SPACERS = (10, 11, 12, 13, 22, 23, 24, 25, 26)
ALPHABET = "ACGT"


def synthetic_spacing_set(n: int, length: int = 81, seed: int = 0, mutation_rate: float = 0.0):
    """Sequences with both hexamers at a random offset; label 1 iff the spacer is 15-19 nt."""
    rng = np.random.default_rng(seed)
    sequences, labels, spacers = [], [], []
    for i in range(n):
        label = i % 2
        spacer = int(rng.choice(POSITIVE_SPACERS if label else NEGATIVE_SPACERS))
        span = 12 + spacer
        start = int(rng.integers(0, length - span + 1))
        chars = list(rng.choice(list(ALPHABET), size=length))
        for offset, motif in ((start, MINUS_35), (start + 6 + spacer, MINUS_10)):
            for k, base in enumerate(motif):
                chars[offset + k] = (
                    str(rng.choice(list(ALPHABET))) if rng.random() < mutation_rate else base
                )
        sequences.append("".join(chars))
        labels.append(label)
        spacers.append(spacer)
    return sequences, np.array(labels), np.array(spacers)


def one_hot(sequences: list[str]) -> torch.Tensor:
    index = {b: i for i, b in enumerate(ALPHABET)}
    out = torch.zeros(len(sequences), 4, len(sequences[0]))
    for row, sequence in enumerate(sequences):
        for col, base in enumerate(sequence):
            out[row, index[base], col] = 1.0
    return out


class SpacingCapsules(nn.Module):
    """Part capsules at every position vote for parent positions t + delta_jk; a parent fires
    where all its part votes coincide (geometric mean of the parts' vote maps).

    Stabilized start (R-346): part 0 votes at offset 0 and the other parts start on a regular
    grid of relative offsets over [-delta_range, delta_range], one grid point per parent, so
    some parent starts within reach of any spacing. Sigma stays in [sigma_min, sigma_max].
    """

    def __init__(self, parts: int = 2, parents: int = 8, kernel: int = 6, use_position: bool = True,
                 sigma: float = 6.0, delta_range: float = 30.0, sigma_min: float = 1.0,
                 sigma_max: float = 15.0):  # fmt: skip
        super().__init__()
        self.detect = nn.Conv1d(4, parts, kernel)
        grid = torch.linspace(-delta_range, delta_range, parents)
        delta = torch.zeros(parts, parents)
        delta[1:] = grid
        self.delta = nn.Parameter(delta)  # nt
        self.sigma_min, self.sigma_max = sigma_min, sigma_max
        start = min(max((sigma - sigma_min) / (sigma_max - sigma_min), 1e-3), 1 - 1e-3)
        self.sigma_raw = nn.Parameter(torch.full((parents,), float(np.log(start / (1 - start)))))
        self.head = nn.Linear(parents, 1)
        self.use_position = use_position

    @property
    def sigma(self) -> torch.Tensor:
        return self.sigma_min + (self.sigma_max - self.sigma_min) * torch.sigmoid(self.sigma_raw)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        presence = torch.sigmoid(self.detect(x))  # (B, P, L')
        if not self.use_position:  # ablation: a part votes everywhere with its best presence
            votes = presence.amax(-1).unsqueeze(-1).expand(-1, -1, self.delta.shape[1])  # (B, P, K)
            return self.head(votes.clamp_min(1e-6).log().mean(1).exp()).squeeze(-1)
        length = presence.shape[-1]
        t = torch.arange(length, dtype=x.dtype, device=x.device)
        # kernel[j, k, u, t] = agreement of a part j at t voting t + delta_jk for a parent at u
        gap = t.view(1, 1, 1, -1) + self.delta.view(*self.delta.shape, 1, 1) - t.view(1, 1, -1, 1)
        kernel = torch.exp(-(gap**2) / (2 * self.sigma.view(1, -1, 1, 1) ** 2))
        vote_maps = (presence.unsqueeze(2).unsqueeze(2) * kernel).amax(-1)  # (B, P, K, U)
        parent_maps = vote_maps.clamp_min(1e-6).log().mean(1).exp()  # (B, K, U): AND over parts
        return self.head(parent_maps.amax(-1)).squeeze(-1)


class PooledCNN(nn.Module):
    """Reference: motif convolution with global max pooling (position discarded)."""

    def __init__(self, filters: int = 8, kernel: int = 6):
        super().__init__()
        self.conv, self.head = nn.Conv1d(4, filters, kernel), nn.Linear(filters, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(torch.relu(self.conv(x)).amax(-1)).squeeze(-1)


def train_and_score(model: nn.Module, train, valid, *, epochs: int = 40, seed: int = 0, lr: float = 0.05,
                    batch_size: int = 128) -> float:  # fmt: skip
    torch.manual_seed(seed)
    x, y = one_hot(train[0]), torch.tensor(train[1], dtype=torch.float32)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    loss = nn.BCEWithLogitsLoss()
    for _ in range(epochs):
        order = torch.randperm(len(y))
        for start in range(0, len(y), batch_size):
            batch = order[start : start + batch_size]
            optimizer.zero_grad()
            loss(model(x[batch]), y[batch]).backward()
            optimizer.step()
    with torch.no_grad():
        predicted = (model(one_hot(valid[0])) > 0).numpy().astype(int)
    return float((predicted == valid[1]).mean())


def strongest_parent_offsets(
    model: SpacingCapsules, minus_35: str = MINUS_35, minus_10: str = MINUS_10
):
    """Learned vote offset between the parts that respond most to each hexamer, in nt."""
    with torch.no_grad():
        response = model.detect(one_hot([minus_35, minus_10])).squeeze(-1)  # (2, P)
        a, b = int(response[0].argmax()), int(response[1].argmax())
        return [float(model.delta[a, k] - model.delta[b, k]) for k in range(model.delta.shape[1])]
