"""CNNProm E. coli architecture of Umarov and Solovyev (2017), Table 2.

Table 2 gives `100,7,0 / 150,21,12`: two stacked convolutions, no pooling after
the first, and max pooling of size 12 after the second. Sources and every choice
the article leaves open are in `specs/cnnprom_baseline_pilot.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
from torch import Tensor, nn
from torch.nn import functional as F


@dataclass(frozen=True)
class CnnPromConfig:
    sequence_length: int = 81
    input_channels: int = 4
    first_filters: int = 100
    first_kernel: int = 7
    second_filters: int = 150
    second_kernel: int = 21
    second_pool: int = 12
    dense_units: int = 128

    def __post_init__(self) -> None:
        if self.pooled_positions < 1:
            raise ValueError("sequence_length is too short for the configured layers")

    @property
    def pooled_positions(self) -> int:
        after_convolutions = self.sequence_length - self.first_kernel - self.second_kernel + 2
        return after_convolutions // self.second_pool


class CnnProm(nn.Module):
    """Return one raw output per class, in the order non-promoter, promoter."""

    def __init__(self, config: CnnPromConfig | None = None) -> None:
        super().__init__()
        self.config = config or CnnPromConfig()
        cfg = self.config
        self.first_convolution = nn.Conv1d(cfg.input_channels, cfg.first_filters, cfg.first_kernel)
        self.second_convolution = nn.Conv1d(cfg.first_filters, cfg.second_filters, cfg.second_kernel)
        self.pool = nn.MaxPool1d(cfg.second_pool)
        self.dense = nn.Linear(cfg.second_filters * cfg.pooled_positions, cfg.dense_units)
        self.output = nn.Linear(cfg.dense_units, 2)

    def forward(self, one_hot: Tensor) -> Tensor:
        expected = (self.config.sequence_length, self.config.input_channels)
        if one_hot.ndim != 3 or one_hot.shape[1:] != expected:
            raise ValueError(f"one-hot input must have shape [batch, {expected[0]}, {expected[1]}]")
        features = F.relu(self.first_convolution(one_hot.transpose(1, 2)))
        features = F.relu(self.second_convolution(features))
        return self.output(F.relu(self.dense(self.pool(features).flatten(start_dim=1))))


def cnnprom_log_probabilities(outputs: Tensor) -> Tensor:
    """Log of sigmoid outputs scaled to sum to one, as Keras 1.1 did for this loss."""

    log_sigmoid = F.logsigmoid(outputs)
    return log_sigmoid - torch.logsumexp(log_sigmoid, dim=1, keepdim=True)


def cnnprom_loss(outputs: Tensor, labels: Tensor) -> Tensor:
    """Categorical cross-entropy over two sigmoid outputs."""

    return F.nll_loss(cnnprom_log_probabilities(outputs), labels)
