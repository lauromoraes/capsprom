"""Efficient-CapsNet arms of modeling pilot Q (Mazzia et al. 2021; owner approval in the log).

Each arm is a separately named model (M-10); `CapsProm` and its contracts are unchanged. Every
arm takes the stem of a locked G3 configuration (one unpadded convolution and ReLU, from the
`capsule` block of the run) and keeps two class capsules of dimension 16, the margin loss, the
disabled decoder, and the capsule-length score.

- Q1 `capsprom_effcaps_routing`: the lock with self-attention routing in place of dynamic routing.
- Q2 `capsprom_effcaps_primary`: the lock with depthwise-separable primary capsules (depthwise
  convolution with the lock's primary kernel and stride, then a pointwise convolution to
  `primary_channels * primary_dim`, no activation between them) and the lock's dynamic routing.
- Q3 `capsprom_effcaps`: Q1 and Q2 together. Q3m is this model with `primary_channels` widened by
  `matched_primary_channels`, so its size is within 5% of the lock.
- Q4 `capsprom_effcaps_faithful`: the reference code's form on the lock stem. A depthwise
  convolution whose kernel spans the whole feature map turns each stem channel into one value;
  consecutive groups of 8 channels form `F / 8` capsules of dimension 8. Both capsule layers use
  the exponential squash, and the routing weights use the Keras `he_normal` initialization.

Q1 to Q3 keep the squash of Hinton et al. and the routing-weight initialization of the lock, so
each changes one named component. Self-attention routing has no iterations, so
`routing_iterations`, `routing_mode`, and `routing_gradient_mode` are not read by Q1, Q3, and Q4.

Self-attention routing, as in `FCCaps` of the reference code (EscVM/Efficient-CapsNet,
utils/layers.py): votes `u[j, i] = W[i, j] x[i]`; agreement `a[j, i] = u[j, i] . sum_k u[j, k]`
divided by `sqrt(output_dim)`; coupling `softmax over classes j` plus a learned bias `b[j, i]`
initialized at zero; `s[j] = sum_i c[j, i] u[j, i]`; one pass.

Pilot S arms (R-397, R-398) correct the two faults that R-397 found at the lock's scale of
hundreds to thousands of primary capsules: the unnormalized vote sum, which saturates the squash,
and couplings that stay at 1/2 because the agreement never moves them.

- S1 `capsprom_effcaps_mean`: Q3 with the sum scaled by `output_capsules / input_capsules`, so
  uniform couplings give the mean vote. The coupling is that of the reference.
- S2 `capsprom_effcaps_pool`: Q3 with attention pooling over the inputs: logits
  `u[j, i] . mean_k u[j, k] / sqrt(output_dim) + b[j, i]`, softmax over inputs `i`, so
  `s[j]` is a convex combination of the votes of class `j`.
- S2L `capsprom_effcaps_routing_pool`: the pooling of S2 on the lock's primary capsules (Q1 form).

Pilot S v2 arms (R-401, R-402) keep that bound but restore the scale: S1 and S2 put `s[j]` on
the scale of one vote, so with Adam at the lock's learning rate the class capsules moved about
`N / J` times more slowly than in Q3 and underfit (R-401). Each adds a learned gain per class,
`exp(g[j])` with `g[j]` initialized at `log(N / J)`, on `s[j]` before the squash. At
initialization each arm equals Q3; the gain is in log form so that Adam steps change it by a
ratio, and training can lower it if the sum saturates.

- S1g `capsprom_effcaps_mean_gain`: S1 with the gain.
- S2g `capsprom_effcaps_pool_gain`: S2 with the gain.

Pilot S v3 arm (R-411, R-412). In S2g the pooling stays uniform: with vote norms near 0.005 the
dot-product logit is near 1e-5, while the votes' directions do vary with the window (R-411).

- S2c `capsprom_effcaps_pool_cos`: S2g with the scale-free logit
  `tau[j] * cos(u[j, i], mean_k u[j, k]) + b[j, i]`, `tau[j] = exp(t[j])` learned per class
  with `t[j]` initialized at `log(10)`, the initial logit scale of the scaled cosine attention
  of Swin Transformer V2 (Liu et al. 2022). At `tau = 1` the weights stay near uniform (R-411),
  and moving `t` from 0 to `log(10)` at the locks' learning rates (about 6e-4 to 7e-4) takes
  over 3,000 Adam steps, more than a fit reaches its best epoch in (R-408).

SparseCapsProm pilot T arms (`specs/sparse_capsprom_proposal.md`; proposal, no contract yet).
Each changes S2g in one or both factors of a 2 x 2 factorial:

- T1 `capsprom_effcaps_entmax`: S2g with entmax-1.5 (Peters et al. 2019) in place of the
  softmax over inputs, so the pooling weights still sum to 1 but can be exactly zero.
- T2 `capsprom_effcaps_shared`: S2g with one vote matrix per primary channel, shared over its
  positions; position information stays in the bias `b[j, i]` and in the pooling weights.
- T3 `sparsecapsprom`: T1 and T2 together.
- T5 `capsprom_effcaps_rank2` and T4 `sparsecapsprom_rank2`: T2 and T3 with a rank-2 positional
  correction of each shared vote matrix, `W[i, j] = W[c(i), j] + U[i, j] V[c(i), j]^T`, with
  `U` initialized at zero so that each starts as its shared-vote arm. They test whether the
  shared votes lose a position-specific transformation that a low-rank term recovers.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import Tensor, nn

from .capsprom import (
    CapsProm,
    CapsPromConfig,
    CapsPromOutput,
    DynamicRoutingCapsules,
    require_original_stem_and_votes,
    squash,
)

EFFICIENT_MODELS = (
    "capsprom_effcaps_routing",
    "capsprom_effcaps_primary",
    "capsprom_effcaps",
    "capsprom_effcaps_faithful",
    "capsprom_effcaps_mean",
    "capsprom_effcaps_pool",
    "capsprom_effcaps_routing_pool",
    "capsprom_effcaps_mean_gain",
    "capsprom_effcaps_pool_gain",
    "capsprom_effcaps_pool_cos",
    "capsprom_effcaps_entmax",
    "capsprom_effcaps_shared",
    "sparsecapsprom",
    "capsprom_effcaps_rank2",
    "sparsecapsprom_rank2",
)
SPARSE_ARMS = (
    "capsprom_effcaps_entmax",
    "capsprom_effcaps_shared",
    "sparsecapsprom",
    "capsprom_effcaps_rank2",
    "sparsecapsprom_rank2",
)
ENTMAX_MODELS = ("capsprom_effcaps_entmax", "sparsecapsprom", "sparsecapsprom_rank2")
SHARED_VOTE_MODELS = ("capsprom_effcaps_shared", "sparsecapsprom", "capsprom_effcaps_rank2", "sparsecapsprom_rank2")
LOW_RANK_MODELS = ("capsprom_effcaps_rank2", "sparsecapsprom_rank2")
POSITIONAL_RANK = 2
SELF_ATTENTION_MODELS = (
    "capsprom_effcaps_routing",
    "capsprom_effcaps",
    "capsprom_effcaps_faithful",
    "capsprom_effcaps_mean",
    "capsprom_effcaps_pool",
    "capsprom_effcaps_routing_pool",
    "capsprom_effcaps_mean_gain",
    "capsprom_effcaps_pool_gain",
    "capsprom_effcaps_pool_cos",
    *SPARSE_ARMS,
)
SEPARABLE_MODELS = (
    "capsprom_effcaps_primary",
    "capsprom_effcaps",
    "capsprom_effcaps_mean",
    "capsprom_effcaps_pool",
    "capsprom_effcaps_mean_gain",
    "capsprom_effcaps_pool_gain",
    "capsprom_effcaps_pool_cos",
    *SPARSE_ARMS,
)
AGGREGATIONS = {
    "capsprom_effcaps_mean": "mean",
    "capsprom_effcaps_pool": "pool",
    "capsprom_effcaps_routing_pool": "pool",
    "capsprom_effcaps_mean_gain": "mean",
    "capsprom_effcaps_pool_gain": "pool",
    "capsprom_effcaps_pool_cos": "pool",
    **{name: "pool" for name in SPARSE_ARMS},
}
GAIN_MODELS = ("capsprom_effcaps_mean_gain", "capsprom_effcaps_pool_gain", "capsprom_effcaps_pool_cos", *SPARSE_ARMS)
COSINE_MODELS = ("capsprom_effcaps_pool_cos",)
COSINE_INITIAL_TEMPERATURE = 10.0  # Swin Transformer V2 initial logit scale
FAITHFUL_CAPSULE_DIM = 8
EXP_SQUASH_EPSILON = 1e-20  # `eps=10e-21` of the reference code


def exp_squash(vectors: Tensor, dim: int = -1, epsilon: float = EXP_SQUASH_EPSILON) -> Tensor:
    """The squash of Efficient-CapsNet: `(1 - 1 / (exp(n) + eps)) * s / (n + eps)`, `n = |s|`."""

    norm = torch.linalg.vector_norm(vectors, dim=dim, keepdim=True)
    return (1.0 - 1.0 / (torch.exp(norm) + epsilon)) * vectors / (norm + epsilon)


def keras_he_normal_(weight: Tensor) -> Tensor:
    """Keras `he_normal` on a weight of shape `[n_in, n_out, d_in, d_out]`.

    Keras reads the reference shape `[n_out, n_in, d_in, d_out]` with fan-in
    `d_in * n_out * n_in` and draws a normal truncated at two standard deviations, with the
    standard deviation corrected by 0.87962566 for the truncation.
    """

    n_in, n_out, d_in, _ = weight.shape
    std = math.sqrt(2.0 / (d_in * n_out * n_in)) / 0.87962566103423978
    return nn.init.trunc_normal_(weight, std=std, a=-2.0 * std, b=2.0 * std)


def entmax15(logits: Tensor, dim: int = -1) -> Tensor:
    """Exact entmax-1.5 by sorting (Peters et al. 2019, algorithm 2): non-negative, sums to 1."""

    z = logits.transpose(dim, -1) / 2
    z = z - z.max(dim=-1, keepdim=True).values
    ordered = z.sort(dim=-1, descending=True).values
    rho = torch.arange(1, z.shape[-1] + 1, device=z.device, dtype=z.dtype)
    mean = ordered.cumsum(-1) / rho
    mean_square = (ordered**2).cumsum(-1) / rho
    delta = (1 - rho * (mean_square - mean**2)) / rho
    positive = delta > 0
    # sqrt only where delta > 0: at delta == 0 the sqrt backward is 0/0 = NaN (pilot W, R-588)
    tau = mean - torch.where(positive, delta.where(positive, 1).sqrt(), 0)
    support = (tau <= ordered).sum(dim=-1, keepdim=True)
    tau_star = tau.gather(-1, support - 1)
    return ((z - tau_star).clamp(min=0) ** 2).transpose(dim, -1)


class SelfAttentionRoutingCapsules(nn.Module):
    """Fully connected capsule layer with the non-iterative self-attention routing."""

    def __init__(
        self,
        input_capsules: int,
        input_dim: int,
        output_capsules: int,
        output_dim: int,
        *,
        faithful: bool = False,
        aggregation: str = "reference",
        gain: bool = False,
        cosine: bool = False,
        entmax: bool = False,
        shared_channels: int | None = None,
        positional_rank: int = 0,
    ) -> None:
        super().__init__()
        if min(input_capsules, input_dim, output_capsules, output_dim) < 1:
            raise ValueError("capsule dimensions must be positive")
        if aggregation not in ("reference", "mean", "pool"):
            raise ValueError("aggregation must be 'reference', 'mean', or 'pool'")
        if gain and aggregation == "reference":
            raise ValueError("the learned gain belongs to the 'mean' and 'pool' aggregations")
        if cosine and aggregation != "pool":
            raise ValueError("the cosine logit belongs to the 'pool' aggregation")
        if entmax and aggregation != "pool":
            raise ValueError("entmax pooling belongs to the 'pool' aggregation")
        if shared_channels is not None and (shared_channels < 1 or input_capsules % shared_channels):
            raise ValueError("shared_channels must divide input_capsules")
        if positional_rank and shared_channels is None:
            raise ValueError("the positional correction belongs to shared votes")
        self.entmax = entmax
        self.record_weights, self.last_weights = False, None  # pilot T support measurement reads the pooling weights
        self.shared_channels = shared_channels
        self.output_dim = output_dim
        self.aggregation = aggregation
        self.squash = exp_squash if faithful else squash
        # The layout and, unless faithful, the initialization of DynamicRoutingCapsules.
        vote_matrices = input_capsules if shared_channels is None else shared_channels
        self.weight = nn.Parameter(torch.empty(vote_matrices, output_capsules, input_dim, output_dim))
        if faithful:
            keras_he_normal_(self.weight)
        else:
            nn.init.xavier_uniform_(self.weight)
        self.bias = nn.Parameter(torch.zeros(output_capsules, input_capsules))
        self.position_u = self.position_v = None
        if positional_rank:
            self.position_u = nn.Parameter(torch.zeros(input_capsules, output_capsules, input_dim, positional_rank))
            self.position_v = nn.Parameter(torch.empty(vote_matrices, output_capsules, output_dim, positional_rank))
            nn.init.xavier_uniform_(self.position_v)
        self.log_gain = (
            nn.Parameter(torch.full((output_capsules,), math.log(input_capsules / output_capsules))) if gain else None
        )
        self.log_temperature = (
            nn.Parameter(torch.full((output_capsules,), math.log(COSINE_INITIAL_TEMPERATURE))) if cosine else None
        )

    def forward(self, inputs: Tensor) -> Tensor:
        if inputs.ndim != 3:
            raise ValueError("capsule inputs must have shape [batch, capsules, dimensions]")
        if self.shared_channels is None:
            votes = torch.einsum("bid,ijdo->bjio", inputs, self.weight)  # [B, out, in, out_dim]
        else:  # capsule i = channel * positions + position (EfficientCapsProm.primary_capsules)
            batch, capsules, dim = inputs.shape
            grouped = inputs.reshape(batch, self.shared_channels, capsules // self.shared_channels, dim)
            votes = torch.einsum("bcpd,cjdo->bjcpo", grouped, self.weight)
            if self.position_u is not None:
                projected = torch.einsum("bid,ijdr->bjir", inputs, self.position_u)
                projected = projected.reshape(batch, -1, self.shared_channels, capsules // self.shared_channels,
                                              projected.shape[-1])
                votes = votes + torch.einsum("bjcpr,cjor->bjcpo", projected, self.position_v)
            votes = votes.flatten(2, 3)
        if self.aggregation == "pool":
            if self.log_temperature is None:
                logits = (votes * votes.mean(dim=2, keepdim=True)).sum(dim=-1) / math.sqrt(self.output_dim)
            else:
                cosine = F.cosine_similarity(votes, votes.mean(dim=2, keepdim=True), dim=-1)
                logits = cosine * self.log_temperature.exp().view(1, -1, 1)
            logits = logits + self.bias
            weights = entmax15(logits, dim=2) if self.entmax else logits.softmax(dim=2)
            if self.record_weights:
                self.last_weights = weights.detach()  # [B, J, N]
            total = (weights.unsqueeze(-1) * votes).sum(dim=2)
        else:
            agreement = (votes * votes.sum(dim=2, keepdim=True)).sum(dim=-1) / math.sqrt(self.output_dim)
            coupling = agreement.softmax(dim=1) + self.bias
            total = (coupling.unsqueeze(-1) * votes).sum(dim=2)
            if self.aggregation == "mean":
                total = total * (votes.shape[1] / votes.shape[2])
        if self.log_gain is not None:
            total = total * self.log_gain.exp().unsqueeze(-1)
        return self.squash(total)


def check_efficient(model_name: str, capsule: CapsPromConfig) -> None:
    if model_name not in EFFICIENT_MODELS:
        raise ValueError(f"model_name must be one of {EFFICIENT_MODELS}")
    if capsule.decoder_mode != "disabled":
        raise ValueError("pilot Q arms train without the decoder")
    if capsule.sequence_length != 81 or capsule.input_channels != 4:
        raise ValueError("pilot Q arms read 81 nt one-hot input")
    if capsule.output_capsules != 2:
        raise ValueError("pilot Q arms have two class capsules")
    if capsule.stem_residual_blocks:
        raise ValueError("pilot Q arms have no residual stem blocks")
    require_original_stem_and_votes(capsule, "pilot Q arms")
    if model_name == "capsprom_effcaps_faithful" and capsule.convolution_filters % FAITHFUL_CAPSULE_DIM:
        raise ValueError(f"the faithful arm needs convolution_filters divisible by {FAITHFUL_CAPSULE_DIM}")


class EfficientCapsProm(nn.Module):
    """Q1 to Q4 on the stem of a locked configuration."""

    def __init__(self, model_name: str, capsule: CapsPromConfig) -> None:
        super().__init__()
        check_efficient(model_name, capsule)
        self.model_name = model_name
        self.config = cfg = capsule
        self.faithful = model_name == "capsprom_effcaps_faithful"
        self.convolution = nn.Conv2d(1, cfg.convolution_filters, kernel_size=(cfg.input_channels, cfg.convolution_kernel))
        stem_positions = cfg.sequence_length - cfg.convolution_kernel + 1
        filters = cfg.convolution_filters
        if self.faithful:
            self.depthwise = nn.Conv2d(filters, filters, kernel_size=(1, stem_positions), groups=filters)
            self.pointwise = None
            input_capsules, input_dim = filters // FAITHFUL_CAPSULE_DIM, FAITHFUL_CAPSULE_DIM
        elif model_name in SEPARABLE_MODELS:
            self.depthwise = nn.Conv2d(
                filters, filters, kernel_size=(1, cfg.primary_kernel), stride=(1, cfg.primary_stride), groups=filters
            )
            self.pointwise = nn.Conv2d(filters, cfg.primary_channels * cfg.primary_dim, kernel_size=1)
            input_capsules, input_dim = cfg.primary_capsules, cfg.primary_dim
        else:  # the lock's full primary convolution
            self.pointwise = None
            self.primary_convolution = nn.Conv2d(
                filters,
                cfg.primary_channels * cfg.primary_dim,
                kernel_size=(1, cfg.primary_kernel),
                stride=(1, cfg.primary_stride),
            )
            input_capsules, input_dim = cfg.primary_capsules, cfg.primary_dim
        if model_name in SELF_ATTENTION_MODELS:
            self.digit_capsules: nn.Module = SelfAttentionRoutingCapsules(
                input_capsules,
                input_dim,
                cfg.output_capsules,
                cfg.output_dim,
                faithful=self.faithful,
                aggregation=AGGREGATIONS.get(model_name, "reference"),
                gain=model_name in GAIN_MODELS,
                cosine=model_name in COSINE_MODELS,
                entmax=model_name in ENTMAX_MODELS,
                shared_channels=cfg.primary_channels if model_name in SHARED_VOTE_MODELS else None,
                positional_rank=POSITIONAL_RANK if model_name in LOW_RANK_MODELS else 0,
            )
        else:
            self.digit_capsules = DynamicRoutingCapsules(
                input_capsules=input_capsules,
                input_dim=input_dim,
                output_capsules=cfg.output_capsules,
                output_dim=cfg.output_dim,
                routing_iterations=cfg.routing_iterations,
                routing_mode=cfg.routing_mode,
                routing_gradient_mode=cfg.routing_gradient_mode,
            )

    def primary_capsules(self, one_hot: Tensor) -> Tensor:
        cfg = self.config
        features = F.relu(self.convolution(CapsProm._channels_first(self, one_hot)))  # [B, F, 1, L']
        batch = features.shape[0]
        if self.faithful:
            values = self.depthwise(features).reshape(batch, -1, FAITHFUL_CAPSULE_DIM)  # 8 consecutive channels
            return exp_squash(values)
        if self.model_name in SEPARABLE_MODELS:
            primary = self.pointwise(self.depthwise(features))
        else:
            primary = self.primary_convolution(features)
        primary = primary.reshape(batch, cfg.primary_channels, cfg.primary_dim, cfg.primary_positions)
        return squash(primary.permute(0, 1, 3, 2).reshape(batch, cfg.primary_capsules, cfg.primary_dim))

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        capsules = self.digit_capsules(self.primary_capsules(one_hot))
        return CapsPromOutput(torch.linalg.vector_norm(capsules, dim=-1), None, capsules)


def build_efficient(model_name: str, capsule: CapsPromConfig) -> nn.Module:
    return EfficientCapsProm(model_name, capsule)


def lock_parameter_count(capsule: CapsPromConfig) -> int:
    """Trainable parameters of `CapsProm` with the decoder disabled (the G3 lock)."""

    cfg = capsule
    stem = cfg.convolution_filters * (cfg.input_channels * cfg.convolution_kernel + 1)
    primary = cfg.primary_channels * cfg.primary_dim * (cfg.convolution_filters * cfg.primary_kernel + 1)
    routing = cfg.primary_capsules * cfg.output_capsules * cfg.primary_dim * cfg.output_dim
    return stem + primary + routing


def efficient_parameter_count(model_name: str, capsule: CapsPromConfig) -> int:
    """Trainable parameters of one pilot Q or pilot S arm, without building it."""

    check_efficient(model_name, capsule)
    cfg = capsule
    filters = cfg.convolution_filters
    stem = filters * (cfg.input_channels * cfg.convolution_kernel + 1)
    if model_name == "capsprom_effcaps_faithful":
        capsules = filters // FAITHFUL_CAPSULE_DIM
        depthwise = filters * (cfg.sequence_length - cfg.convolution_kernel + 1) + filters
        routing = capsules * cfg.output_capsules * (FAITHFUL_CAPSULE_DIM * cfg.output_dim + 1)
        return stem + depthwise + routing
    capsules = cfg.primary_capsules
    if model_name in SEPARABLE_MODELS:
        primary = filters * (cfg.primary_kernel + 1) + cfg.primary_channels * cfg.primary_dim * (filters + 1)
    else:
        primary = cfg.primary_channels * cfg.primary_dim * (filters * cfg.primary_kernel + 1)
    vote_matrices = cfg.primary_channels if model_name in SHARED_VOTE_MODELS else capsules
    routing = vote_matrices * cfg.output_capsules * cfg.primary_dim * cfg.output_dim
    if model_name in LOW_RANK_MODELS:
        routing += POSITIONAL_RANK * cfg.output_capsules * (capsules * cfg.primary_dim + vote_matrices * cfg.output_dim)
    if model_name in SELF_ATTENTION_MODELS:
        routing += capsules * cfg.output_capsules
    if model_name in GAIN_MODELS:
        routing += cfg.output_capsules
    if model_name in COSINE_MODELS:
        routing += cfg.output_capsules
    return stem + primary + routing


def matched_primary_channels(capsule: CapsPromConfig, tolerance: float = 0.05) -> int:
    """Q3m: the smallest `primary_channels` at or above the lock's that brings Q3 within the tolerance.

    Raises if the first count at or above `(1 - tolerance)` of the lock exceeds `(1 + tolerance)`.
    """

    if not 0.0 < tolerance < 1.0:
        raise ValueError("tolerance must be in (0, 1)")
    target = lock_parameter_count(capsule)
    channels = capsule.primary_channels
    while True:
        widened = CapsPromConfig(**{**capsule.__dict__, "primary_channels": channels})
        count = efficient_parameter_count("capsprom_effcaps", widened)
        if count >= (1.0 - tolerance) * target:
            if count > (1.0 + tolerance) * target:
                raise ValueError(f"no primary_channels brings capsprom_effcaps within {tolerance} of {target}")
            return channels
        channels += 1
