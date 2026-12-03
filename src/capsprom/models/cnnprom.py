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

from .residual import check_stem_residual_variant, stem_residual_blocks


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


@dataclass(frozen=True)
class CnnPromLayeredConfig:
    """Any Table 2 row or the usual architecture (`specs/cnnprom_published_architecture_baseline.md`).

    Each layer is (filters, kernel, pool) or (filters, kernel, pool, stride); pool 0 means
    no pooling and stride defaults to 1. A stride-1 layer is stored in the three-value form,
    so earlier state hashes and checkpoint keys stay unchanged. Kept apart from
    `CnnPromConfig` so the E. coli state hashes and checkpoint keys stay unchanged.
    """

    layers: tuple[tuple[int, ...], ...]
    sequence_length: int = 81
    input_channels: int = 4
    dense_units: int = 128
    stem_residual_blocks: int = 0  # R-416; blocks after the first layer's ReLU, before its pool
    stem_residual_variant: str = "post_add"  # R-486

    def __post_init__(self) -> None:
        if self.stem_residual_blocks < 0:
            raise ValueError("stem_residual_blocks must be non-negative")
        check_stem_residual_variant(self.stem_residual_blocks, self.stem_residual_variant)
        if not self.layers:
            raise ValueError("at least one convolutional layer is required")
        normalized = []
        for layer in self.layers:
            values = tuple(int(v) for v in layer)
            if len(values) not in (3, 4) or min(values[:2]) < 1 or values[2] < 0 or (len(values) == 4 and values[3] < 1):
                raise ValueError("each layer must be (filters >= 1, kernel >= 1, pool >= 0[, stride >= 1])")
            normalized.append(values[:3] if len(values) == 4 and values[3] == 1 else values)
        object.__setattr__(self, "layers", tuple(normalized))
        if self.output_positions < 1:
            raise ValueError("sequence_length is too short for the configured layers")

    @staticmethod
    def stride_of(layer: tuple[int, ...]) -> int:
        return layer[3] if len(layer) == 4 else 1

    @property
    def output_positions(self) -> int:
        positions = self.sequence_length
        for layer in self.layers:
            kernel, pool = layer[1], layer[2]
            if positions < kernel:
                return 0
            positions = (positions - kernel) // self.stride_of(layer) + 1
            if pool:
                positions //= pool
        return positions

    @property
    def flattened_features(self) -> int:
        return self.layers[-1][0] * self.output_positions


class CnnPromLayered(nn.Module):
    """Stacked ReLU convolutions with optional max pooling, then the CNNProm head."""

    def __init__(self, config: CnnPromLayeredConfig) -> None:
        super().__init__()
        self.config = config
        blocks: list[nn.Module] = []
        channels = config.input_channels
        for index, layer in enumerate(config.layers):
            filters, kernel, pool = layer[:3]
            blocks += [nn.Conv1d(channels, filters, kernel, stride=config.stride_of(layer)), nn.ReLU()]
            if index == 0:
                blocks += stem_residual_blocks(filters, config.stem_residual_blocks, config.stem_residual_variant)
            if pool:
                blocks.append(nn.MaxPool1d(pool))
            channels = filters
        self.features = nn.Sequential(*blocks)
        self.dense = nn.Linear(config.flattened_features, config.dense_units)
        self.output = nn.Linear(config.dense_units, 2)

    def forward(self, one_hot: Tensor) -> Tensor:
        expected = (self.config.sequence_length, self.config.input_channels)
        if one_hot.ndim != 3 or one_hot.shape[1:] != expected:
            raise ValueError(f"one-hot input must have shape [batch, {expected[0]}, {expected[1]}]")
        features = self.features(one_hot.transpose(1, 2)).flatten(start_dim=1)
        return self.output(F.relu(self.dense(features)))
