"""Content-dependent pooling arms of SparseCapsProm stage 1 (proposal section 9a; R-616, R-618).

`ContentPoolCapsules` is the T3 class layer (votes shared per primary channel, pooling over the
N input capsules, learned class gain, squash) with the levers of section 9a as options:

- `logit`: "dot", the T3 agreement `u . q / sqrt(d)`; "scaled_dot" (L1b), the same on
  gain-scaled votes; "cosine" (L1a), `tau[j] cos(u, q)`; "cosine_norm" (L1a + L4a),
  `tau[j] cos(u, q) + beta[j] log |u|`.
- `query`: "mean", the mean vote of the class (T3); "learned" (L2b), one learned vector per class.
- `bias`: "position", `b[j, i]` (T3); "channel" (L3a), `b[j, c(i)]`; "none" (L3b).
- `pooling`: "mean", `sum_i c_i u_i` with the gain started at `log(N / J)` (T3); "sum_sqrt_k"
  (L5b), the same times `sqrt(k)`, k the support size, with the gain started at `log(sqrt(N) / J)`
  so that a full support starts at the T3 scale.
- `weights`: "entmax" (T3), "softmax", or "uniform" (`1 / N`, no logit: the plain mean).

With the T3 options it computes what `SelfAttentionRoutingCapsules` computes for `sparsecapsprom`.
`MaxPoolCnn` is the presence reference: the lock stem, global max pooling over positions, and a
linear map to two sigmoid scores read by the same margin loss.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import Tensor, nn

from .capsprom import CapsPromConfig, CapsPromOutput, squash
from .capsprom_efficient import COSINE_INITIAL_TEMPERATURE, EfficientCapsProm, entmax15

LOGITS = ("dot", "scaled_dot", "cosine", "cosine_norm")
QUERIES = ("mean", "learned")
BIASES = ("position", "channel", "none")
POOLINGS = ("mean", "sum_sqrt_k")
WEIGHTS = ("entmax", "softmax", "uniform")
NORM_EPSILON = 1e-8
# Engine model names of the content-pooling stage 2 arms (stage 1 ids R2, C8, C10, C12; R-622).
CONTENT_MODELS = {
    "contentcapsprom_mean": {"weights": "uniform", "bias": "none"},  # no unused bias
    "contentcapsprom_c8": {"logit": "cosine", "pooling": "sum_sqrt_k"},
    "contentcapsprom_c10": {"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"},
    "contentcapsprom_c12": {"logit": "scaled_dot", "bias": "none"},
}


class ContentPoolCapsules(nn.Module):
    def __init__(self, input_capsules: int, input_dim: int, output_capsules: int, output_dim: int, channels: int, *,
                 logit: str = "dot", query: str = "mean", bias: str = "position", pooling: str = "mean",
                 weights: str = "entmax") -> None:  # fmt: skip
        super().__init__()
        for value, allowed in (
            (logit, LOGITS),
            (query, QUERIES),
            (bias, BIASES),
            (pooling, POOLINGS),
            (weights, WEIGHTS),
        ):
            if value not in allowed:
                raise ValueError(f"{value!r} is not one of {allowed}")
        if input_capsules % channels:
            raise ValueError("channels must divide input_capsules")
        if query == "learned" and logit in ("dot", "scaled_dot"):
            raise ValueError("the learned query is paired with a cosine logit (D9, R-618)")
        self.logit, self.query_mode, self.bias_mode, self.pooling, self.weights_mode = (
            logit,
            query,
            bias,
            pooling,
            weights,
        )
        self.channels, self.positions, self.output_dim = (
            channels,
            input_capsules // channels,
            output_dim,
        )
        self.record_weights, self.last_weights = False, None
        self.squash = squash  # an attribute, so pilot Y's norm probe can record the pre-squash norm
        self.weight = nn.Parameter(torch.empty(channels, output_capsules, input_dim, output_dim))
        nn.init.xavier_uniform_(self.weight)
        bias_shape = {
            "position": (output_capsules, input_capsules),
            "channel": (output_capsules, channels),
        }.get(bias)
        self.bias = nn.Parameter(torch.zeros(bias_shape)) if bias_shape else None
        self.query = (
            nn.Parameter(torch.randn(output_capsules, output_dim)) if query == "learned" else None
        )
        cosine = logit in ("cosine", "cosine_norm")
        self.log_temperature = (
            nn.Parameter(torch.full((output_capsules,), math.log(COSINE_INITIAL_TEMPERATURE)))
            if cosine
            else None
        )
        self.norm_weight = (
            nn.Parameter(torch.ones(output_capsules)) if logit == "cosine_norm" else None
        )
        scale = input_capsules if pooling == "mean" else math.sqrt(input_capsules)
        self.log_gain = nn.Parameter(
            torch.full((output_capsules,), math.log(scale / output_capsules))
        )

    def forward(self, inputs: Tensor) -> Tensor:
        batch, capsules, dim = inputs.shape
        grouped = inputs.reshape(
            batch, self.channels, self.positions, dim
        )  # capsule i = channel * positions + position
        votes = torch.einsum("bcpd,cjdo->bjcpo", grouped, self.weight).flatten(
            2, 3
        )  # [B, J, N, d_out]
        gain = self.log_gain.exp().view(1, -1, 1)
        if self.weights_mode == "uniform":
            weights = votes.new_full(votes.shape[:3], 1.0 / capsules)
        else:
            logits = self._logits(votes, gain)
            if self.bias_mode == "position":
                logits = logits + self.bias
            elif self.bias_mode == "channel":
                logits = logits + self.bias.repeat_interleave(self.positions, dim=1)
            weights = (
                entmax15(logits, dim=2) if self.weights_mode == "entmax" else logits.softmax(dim=2)
            )
        if self.record_weights:
            self.last_weights = weights.detach()  # [B, J, N]
        total = (weights.unsqueeze(-1) * votes).sum(dim=2)
        if self.pooling == "sum_sqrt_k":
            total = total * (weights > 0).sum(dim=2, keepdim=True).to(total.dtype).sqrt()
        return self.squash(total * gain)

    def _logits(self, votes: Tensor, gain: Tensor) -> Tensor:
        if self.query is not None:
            query = self.query.view(1, -1, 1, self.output_dim)
        else:
            query = votes.mean(dim=2, keepdim=True)
        if self.logit == "dot":
            return (votes * query).sum(-1) / math.sqrt(self.output_dim)
        if self.logit == "scaled_dot":  # the mean query is gain-scaled with the votes
            return gain.square() * (votes * query).sum(-1) / math.sqrt(self.output_dim)
        logits = F.cosine_similarity(votes, query, dim=-1) * self.log_temperature.exp().view(
            1, -1, 1
        )
        if self.norm_weight is not None:
            logits = (
                logits
                + self.norm_weight.view(1, -1, 1) * votes.norm(dim=-1).add(NORM_EPSILON).log()
            )
        return logits


class ContentCapsProm(EfficientCapsProm):
    """T3 (separable primary capsules) with `ContentPoolCapsules` as its class layer."""

    def __init__(self, capsule: CapsPromConfig, **options: str) -> None:
        super().__init__("sparsecapsprom", capsule)
        cfg = capsule
        self.digit_capsules = ContentPoolCapsules(
            cfg.primary_capsules,
            cfg.primary_dim,
            cfg.output_capsules,
            cfg.output_dim,
            cfg.primary_channels,
            **options,
        )


class MaxPoolCnn(nn.Module):
    """The lock stem, global max pooling over positions, and a linear map to two sigmoid scores."""

    def __init__(self, capsule: CapsPromConfig) -> None:
        super().__init__()
        self.config = capsule
        self.convolution = nn.Conv1d(
            capsule.input_channels, capsule.convolution_filters, capsule.convolution_kernel
        )
        self.classifier = nn.Linear(capsule.convolution_filters, capsule.output_capsules)

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        features = F.relu(self.convolution(one_hot.transpose(1, 2))).amax(
            dim=-1
        )  # one_hot [B, L, 4]
        return CapsPromOutput(torch.sigmoid(self.classifier(features)), None, None)
