"""Residual stem blocks (`specs/g3_residual_stem_axis_proposal.md`, R-371, R-416) and the
variants of the revised block (`specs/residual_stem_block_v2_proposal.md`, R-465 to R-486)."""

from __future__ import annotations

from torch import Tensor, nn
from torch.nn import functional as F

STEM_RESIDUAL_VARIANTS = ("post_add", "identity_start", "bottleneck", "dilated", "bn_branch")


def check_stem_residual_variant(blocks: int, variant: str) -> None:
    """A variant other than post_add needs B > 0, so a model that refuses B > 0 refuses it too."""

    if variant not in STEM_RESIDUAL_VARIANTS:
        raise ValueError(f"stem_residual_variant must be one of {STEM_RESIDUAL_VARIANTS}")
    if variant != "post_add" and not blocks:
        raise ValueError("a stem_residual_variant other than post_add needs stem_residual_blocks > 0")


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


class IdentityStartBlock(nn.Module):
    """h -> h + Conv_b(ReLU(Conv_a(h))), Conv_b zero at start; `identity_start`, or `dilated`
    when dilation > 1. 6F^2 + 2F parameters."""

    def __init__(self, filters: int, dilation: int = 1) -> None:
        super().__init__()
        self.conv_a = nn.Conv1d(filters, filters, 3, padding=dilation, dilation=dilation)
        self.conv_b = nn.Conv1d(filters, filters, 3, padding=dilation, dilation=dilation)
        nn.init.zeros_(self.conv_b.weight)
        nn.init.zeros_(self.conv_b.bias)

    def forward(self, features: Tensor) -> Tensor:
        return features + self.conv_b(F.relu(self.conv_a(features)))


class BottleneckBlock(nn.Module):
    """h -> h + Up(ReLU(Mid(ReLU(Down(h))))); F -> F/4 -> F/4 -> F, Up zero at start."""

    def __init__(self, filters: int) -> None:
        super().__init__()
        if filters % 4:
            raise ValueError("the bottleneck block needs convolution_filters divisible by 4")
        inner = filters // 4
        self.down = nn.Conv1d(filters, inner, 1)
        self.mid = nn.Conv1d(inner, inner, 3, padding=1)
        self.up = nn.Conv1d(inner, filters, 1)
        nn.init.zeros_(self.up.weight)
        nn.init.zeros_(self.up.bias)

    def forward(self, features: Tensor) -> Tensor:
        return features + self.up(F.relu(self.mid(F.relu(self.down(features)))))


class BatchNormBranchBlock(nn.Module):
    """h -> h + BN_b(Conv_b(ReLU(BN_a(Conv_a(h))))), BN_b gamma zero at start. 6F^2 + 6F."""

    def __init__(self, filters: int) -> None:
        super().__init__()
        self.conv_a = nn.Conv1d(filters, filters, 3, padding=1)
        self.norm_a = nn.BatchNorm1d(filters)
        self.conv_b = nn.Conv1d(filters, filters, 3, padding=1)
        self.norm_b = nn.BatchNorm1d(filters)
        nn.init.zeros_(self.norm_b.weight)

    def forward(self, features: Tensor) -> Tensor:
        return features + self.norm_b(self.conv_b(F.relu(self.norm_a(self.conv_a(features)))))


def stem_residual_blocks(filters: int, count: int, variant: str = "post_add") -> list[nn.Module]:
    """The `count` blocks of `variant`; block i of `dilated` has dilation 2^(i-1)."""

    if variant == "post_add":
        return [StemResidualBlock(filters) for _ in range(count)]
    if variant == "identity_start":
        return [IdentityStartBlock(filters) for _ in range(count)]
    if variant == "dilated":
        return [IdentityStartBlock(filters, 2**i) for i in range(count)]
    if variant == "bottleneck":
        return [BottleneckBlock(filters) for _ in range(count)]
    if variant == "bn_branch":
        return [BatchNormBranchBlock(filters) for _ in range(count)]
    raise ValueError(f"stem_residual_variant must be one of {STEM_RESIDUAL_VARIANTS}")
