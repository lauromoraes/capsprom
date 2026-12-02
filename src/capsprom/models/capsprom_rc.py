"""Reverse-complement (RC) equivariant CapsProm (a draft ablation; not yet a registered model).

The one-hot alphabet is A, C, G, T, so the RC of an input `x[b, position, channel]` is
`x.flip(1).flip(2)`. Weights are shared between the two strands by RC parameter sharing
(Shrikumar et al. 2017):

- Stem: `convolution_filters / 2` filters `W`; each also runs as `RC(W)` (channels and kernel
  reversed), giving `convolution_filters` feature maps `h = [h+, h-]`. Under an RC of the input
  the halves swap and the position axis flips.
- Primary capsules: `primary_channels / 2` capsule types from one convolution `V` over `h`; each
  also runs as `RC(V)` (input halves swapped, kernel reversed). The primary capsule set is then
  permuted by an RC of the input, `(+, c, t) <-> (-, c, T - 1 - t)`, and each pose vector is
  unchanged. Exactness needs a symmetric position grid, `(stem length - primary_kernel)`
  divisible by `primary_stride`; the config refuses other combinations.
- Class capsules, by `head`:
  - `oriented` (default): an ordinary dynamic-routing layer. It sees which strand each primary
    capsule came from, so the score depends on orientation, as promoter windows oriented on the
    TSS require (specs/capsprom_reproduction.md, DNA-specific extension boundary).
  - `invariant`: routing weights tied across the permutation, `W[(-, c, t)] = W[(+, c, T-1-t)]`,
    so votes, routing, class capsules, and scores are identical for a sequence and its RC. This
    is the strand-invariant ablation that the boundary admits only with a dataset-specific
    justification.

With the same widths as a `CapsProm` lock, the stem and the primary convolution have half the
weights, and the `invariant` head halves the routing weights too. The decoder is not supported.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from .capsprom import CapsPromConfig, CapsPromOutput, DynamicRoutingCapsules, require_original_stem_and_votes, squash

RC_HEADS = ("oriented", "invariant")


def reverse_complement_one_hot(one_hot: Tensor) -> Tensor:
    """RC of a `[batch, length, 4]` one-hot tensor in A, C, G, T order."""

    return one_hot.flip(1).flip(2)


@dataclass(frozen=True)
class CapsPromRCConfig(CapsPromConfig):
    decoder_mode: str = "disabled"
    head: str = "oriented"

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.decoder_mode != "disabled":
            raise ValueError("the RC-equivariant CapsProm trains without the decoder")
        if self.input_channels != 4:
            raise ValueError("the RC-equivariant CapsProm reads 4-channel A, C, G, T one-hot input")
        if self.convolution_filters % 2 or self.primary_channels % 2:
            raise ValueError("convolution_filters and primary_channels must be even (one half per strand)")
        if self.stem_residual_blocks:
            raise ValueError("the RC-equivariant CapsProm has no residual stem blocks")
        require_original_stem_and_votes(self, "the RC-equivariant CapsProm")
        if self.head not in RC_HEADS:
            raise ValueError(f"head must be one of {RC_HEADS}")
        stem_length = self.sequence_length - self.convolution_kernel + 1
        if (stem_length - self.primary_kernel) % self.primary_stride:
            raise ValueError(
                "the primary position grid is not RC-symmetric: "
                "(sequence_length - convolution_kernel + 1 - primary_kernel) must be divisible by primary_stride"
            )


class TiedRCRoutingCapsules(DynamicRoutingCapsules):
    """Dynamic routing whose weights for `-` capsules are those of the mirrored `+` capsules."""

    def __init__(self, types: int, positions: int, input_dim: int, output_capsules: int, output_dim: int,
                 routing_iterations: int, routing_mode: str, routing_gradient_mode: str) -> None:  # fmt: skip
        super().__init__(2 * types * positions, input_dim, output_capsules, output_dim, routing_iterations,
                         routing_mode, routing_gradient_mode)  # fmt: skip
        del self.weight
        self.types, self.positions = types, positions
        self.half_weight = nn.Parameter(torch.empty(types * positions, output_capsules, input_dim, output_dim))
        nn.init.xavier_uniform_(self.half_weight)

    @property
    def weight(self) -> Tensor:  # type: ignore[override]
        mirrored = self.half_weight.reshape(self.types, self.positions, *self.half_weight.shape[1:]).flip(1)
        return torch.cat([self.half_weight, mirrored.reshape_as(self.half_weight)], dim=0)


class CapsPromRC(nn.Module):
    def __init__(self, config: CapsPromRCConfig) -> None:
        super().__init__()
        self.config = cfg = config
        self.stem = nn.Conv1d(cfg.input_channels, cfg.convolution_filters // 2, cfg.convolution_kernel)
        self.primary = nn.Conv1d(cfg.convolution_filters, cfg.primary_channels // 2 * cfg.primary_dim,
                                 cfg.primary_kernel, stride=cfg.primary_stride)  # fmt: skip
        routing = (cfg.output_capsules, cfg.output_dim, cfg.routing_iterations, cfg.routing_mode, cfg.routing_gradient_mode)
        if cfg.head == "invariant":
            self.digit_capsules = TiedRCRoutingCapsules(cfg.primary_channels // 2, cfg.primary_positions,
                                                        cfg.primary_dim, *routing)  # fmt: skip
        else:
            self.digit_capsules = DynamicRoutingCapsules(cfg.primary_capsules, cfg.primary_dim, *routing)

    @staticmethod
    def _rc_stem_weight(weight: Tensor) -> Tensor:
        return weight.flip(1).flip(2)

    @staticmethod
    def _rc_primary_weight(weight: Tensor) -> Tensor:
        plus, minus = weight.chunk(2, dim=1)
        return torch.cat([minus, plus], dim=1).flip(2)

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        cfg = self.config
        if one_hot.ndim != 3 or one_hot.shape[1:] != (cfg.sequence_length, cfg.input_channels):
            raise ValueError(f"one-hot input must have shape [batch, {cfg.sequence_length}, {cfg.input_channels}]")
        x = one_hot.transpose(1, 2)
        w, b = self.stem.weight, self.stem.bias
        h = F.relu(torch.cat([F.conv1d(x, w, b), F.conv1d(x, self._rc_stem_weight(w), b)], dim=1))
        v, c, stride = self.primary.weight, self.primary.bias, cfg.primary_stride
        halves = [F.conv1d(h, v, c, stride=stride), F.conv1d(h, self._rc_primary_weight(v), c, stride=stride)]
        batch, types, positions = x.shape[0], cfg.primary_channels // 2, cfg.primary_positions
        # [B, types * D, T] -> [B, types, T, D]; capsule order (strand, type, position).
        primary = torch.cat(
            [p.reshape(batch, types, cfg.primary_dim, positions).permute(0, 1, 3, 2) for p in halves], dim=1
        )
        capsules = self.digit_capsules(squash(primary.reshape(batch, cfg.primary_capsules, cfg.primary_dim)))
        scores = torch.linalg.vector_norm(capsules, dim=-1)
        return CapsPromOutput(scores=scores, reconstruction=None, capsules=capsules)

    def primary_capsules(self, one_hot: Tensor) -> Tensor:
        """The squashed primary capsules `[batch, 2, types, positions, dim]` (for tests and analysis)."""

        cfg = self.config
        captured: dict[str, Tensor] = {}
        handle = self.digit_capsules.register_forward_pre_hook(lambda _m, args: captured.setdefault("x", args[0]))
        try:
            self.forward(one_hot)
        finally:
            handle.remove()
        return captured["x"].reshape(one_hot.shape[0], 2, cfg.primary_channels // 2, cfg.primary_positions,
                                     cfg.primary_dim)  # fmt: skip


class RCAugmented(nn.Module):
    """Wraps a model so that each training row is read in RC orientation with probability 0.5.

    The draw uses the CPU torch generator, which the engine seeds with the unit seed and saves in
    every checkpoint, so a resumed fit continues the same draws. Evaluation mode reads rows as
    given; the wrapped model's weights are those of the unaugmented arm.
    """

    def __init__(self, model: nn.Module, probability: float = 0.5) -> None:
        super().__init__()
        self.model, self.probability = model, probability

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        if self.training:
            flip = (torch.rand(one_hot.shape[0]) < self.probability).to(one_hot.device).view(-1, 1, 1)
            one_hot = torch.where(flip, reverse_complement_one_hot(one_hot), one_hot)
        return self.model(one_hot, labels=labels)
