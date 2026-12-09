"""Clean-room reconstruction of iPro2L-Kresidual stage 1 (Li et al. 2025, Genes 16:1412).

Written from the article text only; the authors' unlicensed code was not used. Every choice the
article leaves open is listed in `specs/ipro2l_kresidual_reconstruction.md`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
from torch import Tensor, nn
from torch.nn import functional as F

ONE_HOT = {"A": (1, 0, 0, 0), "T": (0, 1, 0, 0), "C": (0, 0, 1, 0), "G": (0, 0, 0, 1)}
NCP = {"A": (1, 1, 1), "C": (0, 1, 0), "G": (1, 0, 0), "T": (0, 0, 1)}  # purine, amino, weak H-bond


def encode_hybrid(sequences: list[str]) -> Tensor:
    """One-hot (4) and NCP (3) concatenated: [batch, 7, length]; unknown bases are all zero."""
    rows = [[ONE_HOT.get(b, (0,) * 4) + NCP.get(b, (0,) * 3) for b in s.upper()] for s in sequences]
    return torch.tensor(rows, dtype=torch.float32).transpose(1, 2)


@dataclass(frozen=True)
class IPro2LKresidualConfig:
    input_channels: int = 7
    branch_filters: int = 32
    branch_kernels: tuple[int, ...] = (3, 5, 7, 9)
    width: int = 128
    pool: int = 2
    kresidual_blocks: int = 4
    grid_size: int = 5
    spline_order: int = 3
    gru_hidden: int = 64
    heads: int = 4
    encoder_blocks: int = 4
    encoder_dropout: float = 0.1
    head_dropout: float = 0.3


class KANLinear(nn.Module):
    """KAN layer: SiLU base linear map plus a learned B-spline per input-output pair, fixed grid."""

    def __init__(self, inputs: int, outputs: int, grid_size: int = 5, order: int = 3):
        super().__init__()
        step = 2.0 / grid_size
        grid = torch.arange(-order, grid_size + order + 1, dtype=torch.float32) * step - 1.0
        self.register_buffer("grid", grid)
        self.order = order
        self.base = nn.Linear(inputs, outputs)
        self.spline_weight = nn.Parameter(
            torch.randn(outputs, inputs, grid_size + order) * 0.1 / math.sqrt(inputs)
        )

    def bases(self, x: Tensor) -> Tensor:  # [..., in] -> [..., in, grid_size + order], Cox-de Boor
        g, x = self.grid, x.unsqueeze(-1)
        b = ((x >= g[:-1]) & (x < g[1:])).to(x.dtype)
        for k in range(1, self.order + 1):
            b = (x - g[: -(k + 1)]) / (g[k:-1] - g[: -(k + 1)]) * b[..., :-1] + (g[k + 1 :] - x) / (
                g[k + 1 :] - g[1:-k]
            ) * b[..., 1:]
        return b

    def forward(self, x: Tensor) -> Tensor:
        spline = torch.einsum("...ik,oik->...o", self.bases(x), self.spline_weight)
        return self.base(F.silu(x)) + spline


class KresidualBlock(nn.Module):
    """Conv-BN-ReLU-KAN main path plus a 1x1 conv-BN shortcut, summed and passed through ReLU."""

    def __init__(self, width: int, grid_size: int, order: int):
        super().__init__()
        self.conv, self.norm = nn.Conv1d(width, width, 3, padding=1), nn.BatchNorm1d(width)
        self.kan = KANLinear(width, width, grid_size, order)
        self.shortcut = nn.Sequential(nn.Conv1d(width, width, 1), nn.BatchNorm1d(width))

    def forward(self, x: Tensor) -> Tensor:  # [B, C, L]
        main = self.kan(F.relu(self.norm(self.conv(x))).transpose(1, 2)).transpose(1, 2)
        return F.relu(main + self.shortcut(x))


class GruProjection(nn.Module):
    """Bidirectional GRU over positions, directions combined linearly (Algorithm 1)."""

    def __init__(self, width: int, hidden: int):
        super().__init__()
        self.gru = nn.GRU(width, hidden, batch_first=True, bidirectional=True)
        self.combine = nn.Linear(2 * hidden, width)

    def forward(self, x: Tensor) -> Tensor:  # [B, L, C]
        return self.combine(self.gru(x)[0])


class GruEncoderBlock(nn.Module):
    def __init__(self, width: int, hidden: int, heads: int, dropout: float):
        super().__init__()
        self.q, self.k, self.v = (GruProjection(width, hidden) for _ in range(3))
        self.heads, self.out = heads, nn.Linear(width, width)
        self.conv1, self.conv3 = nn.Conv1d(width, width, 1), nn.Conv1d(width, width, 3, padding=1)
        self.ffn = nn.Linear(width, width)
        self.norm1, self.norm2, self.drop = (
            nn.LayerNorm(width),
            nn.LayerNorm(width),
            nn.Dropout(dropout),
        )

    def forward(self, x: Tensor) -> Tensor:  # [B, L, C]
        b, length, width = x.shape

        def split(t: Tensor) -> Tensor:
            return t.view(b, length, self.heads, width // self.heads).transpose(1, 2)

        attended = F.scaled_dot_product_attention(
            split(self.q(x)), split(self.k(x)), split(self.v(x))
        )
        x = self.norm1(x + self.drop(self.out(attended.transpose(1, 2).reshape(b, length, width))))
        c = x.transpose(1, 2)
        ff = self.ffn(F.relu(self.conv1(c) + self.conv3(c)).transpose(1, 2))
        return self.norm2(x + self.drop(ff))


class IPro2LKresidual(nn.Module):
    """Stage-1 promoter classifier; returns one logit per sequence."""

    def __init__(self, config: IPro2LKresidualConfig = IPro2LKresidualConfig()):
        super().__init__()
        c = config
        if c.width % c.heads or c.branch_filters * len(c.branch_kernels) < 1:
            raise ValueError(
                "width must divide by heads, and there must be at least one branch filter"
            )
        self.branches = nn.ModuleList(
            nn.Conv1d(c.input_channels, c.branch_filters, k, padding="same")
            for k in c.branch_kernels
        )
        merged = c.branch_filters * len(c.branch_kernels)
        self.merge = nn.Sequential(
            nn.BatchNorm1d(merged),
            nn.MaxPool1d(c.pool),
            nn.Conv1d(merged, c.width, 3, padding=1),
            nn.ReLU(),
        )
        self.kresidual = nn.Sequential(
            *(
                KresidualBlock(c.width, c.grid_size, c.spline_order)
                for _ in range(c.kresidual_blocks)
            )
        )
        self.encoder = nn.Sequential(
            *(
                GruEncoderBlock(c.width, c.gru_hidden, c.heads, c.encoder_dropout)
                for _ in range(c.encoder_blocks)
            )
        )
        self.head = nn.Sequential(
            nn.Dropout(c.head_dropout), nn.Linear(2 * c.width, 64), nn.ReLU(), nn.Linear(64, 1)
        )

    def forward(self, x: Tensor) -> Tensor:  # [B, 7, L] -> [B]
        h = self.merge(torch.cat([branch(x) for branch in self.branches], 1))
        h = self.encoder(self.kresidual(h).transpose(1, 2))
        return self.head(torch.cat([h.mean(1), h.amax(1)], -1)).squeeze(-1)


def regularized_smooth_bce(
    logits: Tensor, labels: Tensor, epsilon: float = 0.1, lam: float = 1e-4
) -> Tensor:
    """Label-smoothed binary cross-entropy plus lam * mean squared predicted probability (Eqs. 11-12)."""
    target = labels.float() * (1 - epsilon) + (1 - labels.float()) * epsilon
    return (
        F.binary_cross_entropy_with_logits(logits, target)
        + lam * torch.sigmoid(logits).pow(2).mean()
    )
