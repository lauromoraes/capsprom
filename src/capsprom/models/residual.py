"""Residual stem blocks (`specs/g3_residual_stem_axis_proposal.md`, R-371, R-416)."""

from __future__ import annotations

from torch import Tensor, nn
from torch.nn import functional as F


class StemResidualBlock(nn.Module):
    """h -> ReLU(h + Conv_b(ReLU(Conv_a(h)))), two F -> F convolutions, kernel 3, same length.

    Reads and returns [batch, F, length]; 6F^2 + 2F parameters, no normalization.
    """

    def __init__(self, filters: int) -> None:
        super().__init__()
        self.conv_a = nn.Conv1d(filters, filters, 3, padding=1)
        self.conv_b = nn.Conv1d(filters, filters, 3, padding=1)

    def forward(self, features: Tensor) -> Tensor:
        return F.relu(features + self.conv_b(F.relu(self.conv_a(features))))
