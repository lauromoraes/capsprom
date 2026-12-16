"""OrthCaps arms of modeling pilot W (configs/modeling_pilot_w_v1.yaml; R-560 to R-568).

Each arm is a separately named model built on the lock's `CapsProm`, so `CapsProm`, its contracts,
and every existing state hash are unchanged. OrthCaps: Geng et al. 2024 (arXiv 2403.13351v1).

- W1 `capsprom_pruned`: primary capsules pruned during training and evaluation alike. Within each
  type (primary channel), a capsule is zeroed when a capsule of the same type and larger norm in
  the same row has cosine similarity above theta (0.9, R-562); ties in norm go to the earlier
  position. The mask carries no gradient. F1 divides the coupled sum by the square root of the
  capsules kept in that row (R-563), not of the full primary count.
- W2 `capsprom_orthvotes`: every vote matrix W_ij (primary_dim x 16) with orthonormal rows through
  the Householder parametrization, and one learned gain per class on the coupled sum,
  exp(g_j) with g_j starting at 0 (R-567).
- W3 `capsprom_pruned_orthvotes`: W1 and W2 together.
- W4 `capsprom_orthcaps`: the full OrthCaps head (R-566). W3's pruning and orthogonal votes with
  the entmax-1.5 attention pooling of pilot T's T1 in place of dynamic routing: per class j, the
  logit of input i is u_hat_ji . (mean of the kept votes of j) / sqrt(16) + b_ji, pruned inputs
  get weight zero, and s_j = exp(g_j) (sqrt(n_kept) / J) sum_i w_ji u_hat_ji, the F1 sum of the
  kept votes under the uniform coupling 1/J at the start. No vote scaling is set on W4.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import Tensor, nn
from torch.nn.utils.parametrizations import _Orthogonal, _OrthMaps, orthogonal

from .capsprom import CapsProm, CapsPromConfig, DynamicRoutingCapsules, squash
from .capsprom_efficient import entmax15

PRUNING_THRESHOLD = 0.9  # theta, owner answer to pilot W open question 1 (R-562)
MASKED_LOGIT = -1.0e4  # far below the entmax-1.5 threshold (at most 2 logit units under the maximum)
ORTH_MODELS = {  # engine name -> (pruning, orthogonal votes)
    "capsprom_pruned": (True, False),
    "capsprom_orthvotes": (False, True),
    "capsprom_pruned_orthvotes": (True, True),
}
ORTHCAPS_MODEL = "capsprom_orthcaps"


def keep_mask(primary: Tensor, channels: int, theta: float = PRUNING_THRESHOLD) -> Tensor:
    """[B, N] bool, False where a larger capsule of the same type in the row has cosine above theta.

    Capsule i is channel * positions + position, as `CapsProm` lays them out.
    """

    batch, capsules, dim = primary.shape
    u = primary.detach().reshape(batch, channels, capsules // channels, dim)
    norms = torch.linalg.vector_norm(u, dim=-1)
    unit = F.normalize(u, dim=-1)
    cosine = unit @ unit.transpose(-1, -2)  # [B, C, k, i]
    order = torch.arange(u.shape[2], device=u.device)
    larger = (norms.unsqueeze(-1) > norms.unsqueeze(-2)) | (
        (norms.unsqueeze(-1) == norms.unsqueeze(-2)) & (order[:, None] < order[None, :])
    )  # capsule k is larger than capsule i
    return ~(larger & (cosine > theta)).any(dim=-2).reshape(batch, capsules)


class _BatchedHouseholder(_Orthogonal):
    """torch's Householder orthogonal map, with householder_product replaced by k batched reflections.

    torch.linalg.householder_product is about 30 times slower than the lock's whole step on a batch
    of thousands of 8 x 16 matrices on the GTX 1080 (R-573 dry check). This computes the same map,
    Q = base @ (H_1 ... H_k)[:, :k] * sign(diag X), with H_i = I - tau_i v_i v_i^T,
    v_i = e_i + the strictly lower part of column i, tau_i = 2 / ||v_i||^2, as torch does.
    """

    def forward(self, X: Tensor) -> Tensor:
        if self.orthogonal_map != _OrthMaps.householder:
            return super().forward(X)
        transposed = X.size(-2) < X.size(-1)
        if transposed:
            X = X.mT
        n, k = X.size(-2), X.size(-1)
        A = X.tril(diagonal=-1)
        V = A + torch.eye(n, k, dtype=X.dtype, device=X.device)  # columns v_i
        tau = 2.0 / (1.0 + (A * A).sum(dim=-2))  # [..., k]
        Q = torch.eye(n, k, dtype=X.dtype, device=X.device).expand_as(X)
        for i in reversed(range(k)):  # Q = H_1 (H_2 (... (H_k I[:, :k])))
            v = V[..., :, i : i + 1]
            Q = Q - tau[..., i, None, None] * v * (v * Q).sum(dim=-2, keepdim=True)  # no bmm: no Triton
        Q = Q * X.diagonal(dim1=-2, dim2=-1).int().unsqueeze(-2)
        if hasattr(self, "base"):
            Q = self.base @ Q
        return Q.mT if transposed else Q


def orthogonal_householder(module: nn.Module, name: str = "weight") -> nn.Module:
    """torch's orthogonal(orthogonal_map="householder") with the batched forward above."""

    orthogonal(module, name, orthogonal_map="householder")
    module.parametrizations[name][0].__class__ = _BatchedHouseholder
    return module


class OrthRoutingCapsules(DynamicRoutingCapsules):
    """Dynamic routing with the pilot W pruning, the F1 scale over kept capsules, and the class gain."""

    def __init__(self, *args, pruning_channels: int | None = None, gain: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.pruning_channels = pruning_channels
        self.log_gain = nn.Parameter(torch.zeros(self.output_capsules)) if gain else None
        self.last_keep: Tensor | None = None
        self._row_scale: Tensor | None = None

    def forward(self, inputs: Tensor) -> Tensor:
        if self.pruning_channels is not None:
            keep = keep_mask(inputs, self.pruning_channels)
            inputs = inputs * keep.unsqueeze(-1)
            self.last_keep = keep
            self._row_scale = keep.sum(1).clamp_min(1).to(inputs.dtype).rsqrt().view(-1, 1, 1)
        try:
            return super().forward(inputs)
        finally:
            self._row_scale = None

    def _scaled(self, coupled: Tensor) -> Tensor:
        summed = super()._scaled(coupled) if self._row_scale is None else coupled * self._row_scale
        return summed if self.log_gain is None else summed * self.log_gain.exp().view(1, -1, 1)


class OrthCapsHead(nn.Module):
    """W4: pruning, orthogonal votes (applied by the builder), entmax-1.5 attention pooling, class gain."""

    record_routing: bool = False

    def __init__(self, input_capsules: int, input_dim: int, output_capsules: int, output_dim: int,
                 channels: int) -> None:  # fmt: skip
        super().__init__()
        self.pruning_channels = channels
        self.output_capsules = output_capsules
        self.output_dim = output_dim
        self.weight = nn.Parameter(torch.empty(input_capsules, output_capsules, input_dim, output_dim))
        nn.init.xavier_uniform_(self.weight)
        self.bias = nn.Parameter(torch.zeros(output_capsules, input_capsules))
        self.log_gain = nn.Parameter(torch.zeros(output_capsules))
        self.last_keep: Tensor | None = None

    def forward(self, inputs: Tensor) -> Tensor:
        keep = keep_mask(inputs, self.pruning_channels)
        self.last_keep = keep
        votes = torch.einsum("bid,ijdo->bjio", inputs * keep.unsqueeze(-1), self.weight)  # [B, J, I, out]
        kept = keep.sum(1).clamp_min(1).to(votes.dtype).view(-1, 1, 1, 1)
        consensus = votes.sum(dim=2, keepdim=True) / kept
        logits = (votes * consensus).sum(-1) / math.sqrt(self.output_dim) + self.bias
        weights = entmax15(logits.masked_fill(~keep.unsqueeze(1), MASKED_LOGIT), dim=2)
        pooled = (weights.unsqueeze(-1) * votes).sum(dim=2)
        summed = pooled * kept.view(-1, 1, 1).sqrt() / self.output_capsules * self.log_gain.exp().view(1, -1, 1)
        if self.record_routing:
            self.last_routing = (weights, votes, summed)
        return squash(summed)


def build_orth(model_name: str, capsule: CapsPromConfig) -> CapsProm:
    """The lock's CapsProm with its routing layer replaced; the stem draws the same random stream."""

    if capsule.stem_normalization != "none" or capsule.stem_residual_blocks or capsule.stem_dropout:
        raise ValueError("pilot W arms keep the lock's plain stem")
    if capsule.vote_init_gain != 1.0 or capsule.class_bias != "none":
        raise ValueError("pilot W arms keep the lock's vote initialization and no class bias")
    if capsule.primary_normalization != "none":
        raise ValueError("pilot W arms have no primary normalization")
    if capsule.stem_activation != "relu":
        raise ValueError("pilot W arms keep the ReLU stem")
    model = CapsProm(capsule)
    old = model.digit_capsules
    sizes = (capsule.primary_capsules, capsule.primary_dim, capsule.output_capsules, capsule.output_dim)
    if model_name == ORTHCAPS_MODEL:
        if capsule.vote_scaling != "none":
            raise ValueError("W4 scales its pooled sum itself and takes no vote scaling")
        layer: nn.Module = OrthCapsHead(*sizes, channels=capsule.primary_channels)
        prune, orth = True, True
    elif model_name in ORTH_MODELS:
        if capsule.vote_scaling != "inverse_sqrt":
            raise ValueError("W1 to W3 run under F1 (vote_scaling inverse_sqrt)")
        prune, orth = ORTH_MODELS[model_name]
        layer = OrthRoutingCapsules(*sizes, capsule.routing_iterations, routing_mode=capsule.routing_mode,
                                    routing_gradient_mode=capsule.routing_gradient_mode, vote_scale=old.vote_scale,
                                    pruning_channels=capsule.primary_channels if prune else None, gain=orth)  # fmt: skip
    else:
        raise ValueError(f"model_name must be one of {(*ORTH_MODELS, ORTHCAPS_MODEL)}")
    with torch.no_grad():
        layer.weight.copy_(old.weight)  # the lock's initial vote weights at this seed
    if orth:
        orthogonal_householder(layer)
    model.digit_capsules = layer
    return model
