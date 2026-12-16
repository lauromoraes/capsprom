"""PyTorch reproduction of the original one-hot CapsProm architecture.

The module reproduces the model topology without reproducing the original
test-set-based checkpoint selection. Training orchestration is intentionally
kept outside this module so it can enforce the canonical evaluation protocol.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from .residual import check_stem_residual_variant, stem_residual_blocks


def squash(vectors: Tensor, dim: int = -1, epsilon: float = 1e-8) -> Tensor:
    """Capsule squash nonlinearity with a finite zero-vector result."""

    squared_norm = vectors.square().sum(dim=dim, keepdim=True)
    scale = squared_norm / (1.0 + squared_norm)
    return scale * vectors / torch.sqrt(squared_norm + epsilon)


class DynamicRoutingCapsules(nn.Module):
    """Fully connected capsule layer using routing-by-agreement."""

    # Added to the final sum only, after routing (pilot U, R-535); None keeps the original layer.
    readout_bias: Tensor | None = None
    # When true, forward keeps (coupling, votes, final sum before readout_bias) for analysis.
    record_routing: bool = False

    def __init__(
        self,
        input_capsules: int,
        input_dim: int,
        output_capsules: int,
        output_dim: int,
        routing_iterations: int,
        routing_mode: str = "dynamic",
        routing_gradient_mode: str = "full",
        vote_scale: float = 1.0,
        vote_init_gain: float = 1.0,
    ) -> None:
        super().__init__()
        if min(input_capsules, input_dim, output_capsules, output_dim, routing_iterations) < 1:
            raise ValueError("capsule dimensions and routing iterations must be positive")
        self.output_capsules = output_capsules
        self.routing_iterations = routing_iterations
        if routing_mode not in {"dynamic", "uniform"}:
            raise ValueError("routing_mode must be 'dynamic' or 'uniform'")
        self.routing_mode = routing_mode
        if routing_gradient_mode not in {"full", "final_iteration"}:
            raise ValueError("routing_gradient_mode must be 'full' or 'final_iteration'")
        self.routing_gradient_mode = routing_gradient_mode
        if vote_scale <= 0.0:
            raise ValueError("vote_scale must be positive")
        self.vote_scale = vote_scale
        self.weight = nn.Parameter(
            torch.empty(input_capsules, output_capsules, input_dim, output_dim)
        )
        nn.init.xavier_uniform_(self.weight, gain=vote_init_gain)

    def forward(self, inputs: Tensor) -> Tensor:
        if inputs.ndim != 3:
            raise ValueError("capsule inputs must have shape [batch, capsules, dimensions]")
        votes = torch.einsum("bid,ijdo->bijo", inputs, self.weight)
        routing_votes = (
            votes.detach() if self.routing_gradient_mode == "final_iteration" else votes
        )
        logits = inputs.new_zeros(inputs.shape[0], inputs.shape[1], self.output_capsules)
        iterations = 1 if self.routing_mode == "uniform" else self.routing_iterations
        for iteration in range(iterations):
            coupling = logits.softmax(dim=2)
            active_votes = votes if iteration + 1 == iterations else routing_votes
            coupled = (coupling.unsqueeze(-1) * active_votes).sum(dim=1)
            summed = self._scaled(coupled)
            if iteration + 1 == iterations:
                if self.record_routing:
                    self.last_routing = (coupling, active_votes, summed)
                if self.readout_bias is not None:
                    summed = summed + self.readout_bias
                class_bias = self._parameters.get("class_bias")  # SB2 (R-578); absent otherwise
                if class_bias is not None:
                    summed = summed + class_bias
            outputs = squash(summed)
            if iteration + 1 < iterations:
                logits = logits + (routing_votes * outputs.unsqueeze(1)).sum(dim=-1)
        return outputs

    def _scaled(self, coupled: Tensor) -> Tensor:
        # 1.0 leaves the original sum untouched (bit for bit); pilot W arms override this.
        return coupled if self.vote_scale == 1.0 else coupled * self.vote_scale


STEM_NORMALIZATIONS = ("none", "batch_fixed")
VOTE_SCALINGS = ("none", "inverse_sqrt")
CLASS_BIASES = ("none", "learned")
PRIMARY_NORMALIZATIONS = ("none", "batch")  # R-706; "batch" bounds the primary pre-squash norm
STEM_ACTIVATIONS = ("relu", "exp")  # pilot K (K4, Koo and Ploenzke 2021); "exp" replaces the stem ReLU
CLASS_BIAS_INIT_STD = 0.1  # SB2 of the symmetry pilot (R-578)


def require_original_stem_and_votes(capsule: "CapsPromConfig", model: str) -> None:
    """Refuse N0 and F1 in a model that builds its own stem or vote sum and does not apply them."""

    if capsule.stem_normalization != "none" or capsule.vote_scaling != "none":
        raise ValueError(f"{model} has no stem normalization or vote scaling")
    if capsule.stem_dropout:
        raise ValueError(f"{model} has no stem dropout")
    if capsule.vote_init_gain != 1.0 or capsule.class_bias != "none":
        raise ValueError(f"{model} has no vote init gain or class bias")
    if capsule.primary_normalization != "none":
        raise ValueError(f"{model} has no primary normalization")
    if capsule.stem_activation != "relu":
        raise ValueError(f"{model} has no stem activation other than ReLU")


@dataclass(frozen=True)
class CapsPromConfig:
    sequence_length: int = 81
    input_channels: int = 4
    convolution_filters: int = 256
    convolution_kernel: int = 9
    primary_channels: int = 32
    primary_dim: int = 8
    primary_kernel: int = 9
    primary_stride: int = 2
    output_capsules: int = 2
    output_dim: int = 16
    routing_iterations: int = 3
    routing_mode: str = "dynamic"
    routing_gradient_mode: str = "final_iteration"
    decoder_mode: str = "masked_flatten"
    decoder_hidden: tuple[int, int] = (512, 1024)
    stem_residual_blocks: int = 0  # R-416; 0 is the original model, bit for bit
    stem_residual_variant: str = "post_add"  # R-486; the block of R-417, the only one at B = 0
    stem_normalization: str = "none"  # R-443, R-444; "batch_fixed" is N0
    vote_scaling: str = "none"  # F1 of R-436; "inverse_sqrt" divides the coupled sum by sqrt(N)
    stem_dropout: float = 0.0  # R-525; Dropout2d on the stem output, 0.0 is the original model
    vote_init_gain: float = 1.0  # R-578 (SB1); the xavier_uniform_ gain of the vote transforms
    class_bias: str = "none"  # R-578 (SB2); "learned" adds a per-class bias to the coupled sum
    primary_normalization: str = "none"  # R-706; "batch" is a BatchNorm on the primary output before the squash
    stem_activation: str = "relu"  # pilot K (K4); "exp" is an exponential after the first convolution

    def __post_init__(self) -> None:
        positive = (
            self.sequence_length,
            self.input_channels,
            self.convolution_filters,
            self.convolution_kernel,
            self.primary_channels,
            self.primary_dim,
            self.primary_kernel,
            self.primary_stride,
            self.output_capsules,
            self.output_dim,
            self.routing_iterations,
        )
        if min(positive) < 1:
            raise ValueError("all CapsProm dimensions must be positive")
        if self.stem_residual_blocks < 0:
            raise ValueError("stem_residual_blocks must be non-negative")
        check_stem_residual_variant(self.stem_residual_blocks, self.stem_residual_variant)
        if self.routing_mode not in {"dynamic", "uniform"}:
            raise ValueError("routing_mode must be 'dynamic' or 'uniform'")
        if self.routing_gradient_mode not in {"full", "final_iteration"}:
            raise ValueError("routing_gradient_mode must be 'full' or 'final_iteration'")
        if self.stem_normalization not in STEM_NORMALIZATIONS:
            raise ValueError(f"stem_normalization must be one of {STEM_NORMALIZATIONS}")
        if self.vote_scaling not in VOTE_SCALINGS:
            raise ValueError(f"vote_scaling must be one of {VOTE_SCALINGS}")
        if not 0.0 <= self.stem_dropout < 1.0:
            raise ValueError("stem_dropout must be in [0, 1)")
        if self.vote_init_gain <= 0.0:
            raise ValueError("vote_init_gain must be positive")
        if self.class_bias not in CLASS_BIASES:
            raise ValueError(f"class_bias must be one of {CLASS_BIASES}")
        if self.primary_normalization not in PRIMARY_NORMALIZATIONS:
            raise ValueError(f"primary_normalization must be one of {PRIMARY_NORMALIZATIONS}")
        if self.stem_activation not in STEM_ACTIVATIONS:
            raise ValueError(f"stem_activation must be one of {STEM_ACTIVATIONS}")
        if self.decoder_mode not in {"selected_vector", "masked_flatten", "disabled"}:
            raise ValueError(
                "decoder_mode must be 'selected_vector', 'masked_flatten', or 'disabled'"
            )
        if self.primary_positions < 1:
            raise ValueError("sequence_length is too short for the configured convolutions")

    @property
    def primary_positions(self) -> int:
        after_first = self.sequence_length - self.convolution_kernel + 1
        return (after_first - self.primary_kernel) // self.primary_stride + 1

    @property
    def primary_capsules(self) -> int:
        return self.primary_channels * self.primary_positions


class CapsPromOutput(NamedTuple):
    scores: Tensor
    reconstruction: Tensor | None
    capsules: Tensor


def relative_capsule_scores(scores: Tensor) -> Tensor:
    """Normalize non-negative capsule lengths without claiming calibration."""

    if scores.ndim != 2 or scores.shape[1] < 2:
        raise ValueError("relative capsule scores require [batch, at least two classes]")
    if not torch.isfinite(scores).all() or torch.any(scores < 0.0):
        raise ValueError("capsule scores must be finite and non-negative")
    totals = scores.sum(dim=1, keepdim=True)
    uniform = torch.full_like(scores, 1.0 / scores.shape[1])
    return torch.where(totals > 0.0, scores / totals.clamp_min(torch.finfo(scores.dtype).tiny), uniform)


def binary_capsule_predictions(scores: Tensor) -> tuple[Tensor, Tensor]:
    """Return the relative positive-class score and argmax prediction."""

    if scores.ndim != 2 or scores.shape[1] != 2:
        raise ValueError("binary capsule prediction requires exactly two class scores")
    relative = relative_capsule_scores(scores)
    return relative[:, 1], scores.argmax(dim=1)


class CapsProm(nn.Module):
    """One-hot CapsProm with convolutional primary capsules and a decoder."""

    def __init__(self, config: CapsPromConfig | None = None) -> None:
        super().__init__()
        self.config = config or CapsPromConfig()
        cfg = self.config
        self.convolution = nn.Conv2d(
            1,
            cfg.convolution_filters,
            kernel_size=(cfg.input_channels, cfg.convolution_kernel),
        )
        # Parameter-free, so the random stream of the other layers is unchanged (N0, R-444).
        if cfg.stem_normalization == "batch_fixed":
            self.stem_normalization = nn.BatchNorm2d(cfg.convolution_filters, affine=False)
        # Built only when B > 0, so a B = 0 model draws the same random stream as before.
        if cfg.stem_residual_blocks:
            self.stem_blocks = nn.Sequential(
                *stem_residual_blocks(cfg.convolution_filters, cfg.stem_residual_blocks, cfg.stem_residual_variant)
            )
        self.primary_convolution = nn.Conv2d(
            cfg.convolution_filters,
            cfg.primary_channels * cfg.primary_dim,
            kernel_size=(1, cfg.primary_kernel),
            stride=(1, cfg.primary_stride),
        )
        # Weight 1 and bias 0 at start, no random draw, so the other layers keep their stream.
        if cfg.primary_normalization == "batch":
            self.primary_normalization = nn.BatchNorm2d(cfg.primary_channels * cfg.primary_dim)
        self.digit_capsules = DynamicRoutingCapsules(
            input_capsules=cfg.primary_capsules,
            input_dim=cfg.primary_dim,
            output_capsules=cfg.output_capsules,
            output_dim=cfg.output_dim,
            routing_iterations=cfg.routing_iterations,
            routing_mode=cfg.routing_mode,
            routing_gradient_mode=cfg.routing_gradient_mode,
            vote_scale=cfg.primary_capsules**-0.5 if cfg.vote_scaling == "inverse_sqrt" else 1.0,
            vote_init_gain=cfg.vote_init_gain,
        )
        self.decoder: nn.Sequential | None = None
        if cfg.decoder_mode != "disabled":
            decoder_input = (
                cfg.output_dim * cfg.output_capsules
                if cfg.decoder_mode == "masked_flatten"
                else cfg.output_dim
            )
            reconstruction_size = cfg.sequence_length * cfg.input_channels
            self.decoder = nn.Sequential(
                nn.Linear(decoder_input, cfg.decoder_hidden[0]),
                nn.ReLU(),
                nn.Linear(cfg.decoder_hidden[0], cfg.decoder_hidden[1]),
                nn.ReLU(),
                nn.Linear(cfg.decoder_hidden[1], reconstruction_size),
                nn.Sigmoid(),
            )

        if cfg.class_bias == "learned":  # drawn last, so the other layers keep the stream of SB0
            self.digit_capsules.class_bias = nn.Parameter(
                torch.randn(cfg.output_capsules, cfg.output_dim) * CLASS_BIAS_INIT_STD
            )

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        primary = self.primary_capsules(one_hot)
        batch = primary.shape[0]
        capsules = self.digit_capsules(primary)
        scores = torch.linalg.vector_norm(capsules, dim=-1)
        reconstruction = None
        if self.decoder is not None:
            decoder_capsule = self._mask_decoder_capsules(capsules, scores, labels)
            reconstruction = self.decoder(decoder_capsule).reshape(
                batch, self.config.sequence_length, self.config.input_channels
            )
        return CapsPromOutput(scores=scores, reconstruction=reconstruction, capsules=capsules)

    def stem_activation(self, features: Tensor) -> Tensor:
        """ReLU, or the exponential of pilot K (K4)."""

        return torch.exp(features) if self.config.stem_activation == "exp" else F.relu(features)

    def primary_capsules(self, one_hot: Tensor) -> Tensor:
        """Squashed primary capsules `[batch, primary_capsules, primary_dim]`."""

        x = self._channels_first(one_hot)
        features = self.convolution(x)
        if self.config.stem_normalization == "batch_fixed":
            features = self.stem_normalization(features)
        features = self.stem_activation(features)
        if self.config.stem_residual_blocks:
            features = self.stem_blocks(features.squeeze(2)).unsqueeze(2)
        if self.config.stem_dropout:  # (batch, filters, 1, length): whole filter maps are dropped
            features = F.dropout2d(features, self.config.stem_dropout, self.training)
        primary = self.primary_convolution(features)
        if self.config.primary_normalization == "batch":
            primary = self.primary_normalization(primary)
        batch = primary.shape[0]
        primary = primary.reshape(
            batch,
            self.config.primary_channels,
            self.config.primary_dim,
            self.config.primary_positions,
        )
        primary = primary.permute(0, 1, 3, 2).reshape(
            batch, self.config.primary_capsules, self.config.primary_dim
        )
        return squash(primary)

    def _mask_decoder_capsules(
        self, capsules: Tensor, scores: Tensor, labels: Tensor | None
    ) -> Tensor:
        if self.config.output_capsules == 1:
            return capsules[:, 0]
        if labels is None:
            selected = scores.argmax(dim=1)
        else:
            selected = labels.to(device=capsules.device, dtype=torch.long).reshape(-1)
            if torch.any((selected < 0) | (selected >= self.config.output_capsules)):
                raise ValueError("decoder labels are outside the output-capsule range")
        rows = torch.arange(capsules.shape[0], device=capsules.device)
        if self.config.decoder_mode == "selected_vector":
            return capsules[rows, selected]
        mask = F.one_hot(selected, num_classes=self.config.output_capsules).unsqueeze(-1)
        return (capsules * mask).reshape(capsules.shape[0], -1)

    def _channels_first(self, one_hot: Tensor) -> Tensor:
        cfg = self.config
        if one_hot.ndim != 3:
            raise ValueError("one-hot input must have shape [batch, length, channels]")
        if one_hot.shape[1:] != (cfg.sequence_length, cfg.input_channels):
            raise ValueError(
                "one-hot input shape mismatch: expected "
                f"[batch, {cfg.sequence_length}, {cfg.input_channels}]"
            )
        return one_hot.transpose(1, 2).unsqueeze(1)


def margin_loss(
    labels: Tensor,
    scores: Tensor,
    positive_margin: float = 0.9,
    negative_margin: float = 0.1,
    negative_weight: float = 0.5,
    sample_weights: Tensor | None = None,
) -> Tensor:
    """Binary form of the margin loss used by the original implementation; with `sample_weights`,
    the weighted mean over rows."""

    per_row = margin_loss_rows(labels, scores, positive_margin, negative_margin, negative_weight)
    if sample_weights is None:
        return per_row.mean()
    return (sample_weights * per_row).sum() / sample_weights.sum()


def margin_loss_rows(
    labels: Tensor,
    scores: Tensor,
    positive_margin: float = 0.9,
    negative_margin: float = 0.1,
    negative_weight: float = 0.5,
) -> Tensor:
    """Per-row margin loss of `margin_loss`, shape [batch]."""

    if scores.ndim != 2:
        raise ValueError("capsule scores must have shape [batch, classes]")
    if scores.shape[1] == 1:
        targets = labels.to(device=scores.device, dtype=scores.dtype).reshape_as(scores)
    else:
        targets = F.one_hot(
            labels.to(device=scores.device, dtype=torch.long).reshape(-1),
            num_classes=scores.shape[1],
        ).to(dtype=scores.dtype)
    positive = targets * F.relu(positive_margin - scores).square()
    negative = negative_weight * (1.0 - targets) * F.relu(scores - negative_margin).square()
    return (positive + negative).sum(dim=1)


def capsprom_loss(
    output: CapsPromOutput,
    labels: Tensor,
    one_hot: Tensor,
    reconstruction_weight: float = 0.0005,
    reconstruction_reduction: str = "sum_per_sample",
) -> Tensor:
    """Original margin-plus-reconstruction objective."""

    if reconstruction_weight < 0:
        raise ValueError("reconstruction_weight must be non-negative")
    classification_loss = margin_loss(labels, output.scores)
    if reconstruction_weight == 0.0:
        return classification_loss
    if output.reconstruction is None:
        raise ValueError("reconstruction_weight must be zero when the decoder is disabled")
    if reconstruction_reduction == "mean":
        reconstruction_loss = F.mse_loss(output.reconstruction, one_hot)
    elif reconstruction_reduction == "sum_per_sample":
        reconstruction_loss = (
            (output.reconstruction - one_hot).square().flatten(start_dim=1).sum(dim=1).mean()
        )
    else:
        raise ValueError("reconstruction_reduction must be 'mean' or 'sum_per_sample'")
    return classification_loss + reconstruction_weight * reconstruction_loss


@dataclass(frozen=True)
class LegacyCapsProm1CConfig(CapsPromConfig):
    """Frozen defaults for reproducing the historical one-capsule implementation."""

    output_capsules: int = 1
    routing_gradient_mode: str = "full"
    decoder_mode: str = "selected_vector"
