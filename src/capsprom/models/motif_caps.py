"""Motif-capsule layer with local routing and sparse class pooling (SparseCapsProm option D).

Exploratory prototype on the synthetic spacing benchmark of `spacing_caps.py`; not a contract
arm, and no project dataset is read. Three factors:

- motif layer: primary capsules route to M motif capsules per position, each from a local
  window of w positions only (weights shared over positions, dynamic routing over M); or the
  primary capsules feed the class layer directly ("flat");
- class pooling map over the input capsules: softmax (the S2g attention pooling) or sparsemax;
- position: whether the pose fed to the class layer carries its position, scaled by the
  capsule length so absent capsules add none.

Class votes are shared over positions (one matrix per capsule type), so without the position
factor nothing in the votes says where a capsule sits; only the per-input bias does.

Second start (R-617 diagnosis; defaults keep the R-608 model): `dilation` spreads the motif
window over (window - 1) * dilation + 1 positions, `nonlinearity="exp"` uses the
Efficient-CapsNet squash (output norm ~ input norm near zero, so no quadratic dead zone), and
`gain_init` replaces the S2g log-gain start log(N / 2).

`head` (R-621 follow-up): options of `ContentPoolCapsules` (the stage 1 content-pooling class
layer, R-619) used as the class layer over the motif capsules in place of the built-in one;
motif capsule types are its channels. The position factor appends the scaled position to the
pose before the head, as it does for the built-in class layer.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor, nn

from capsprom.models.capsprom import squash
from capsprom.models.capsprom_efficient import exp_squash
from capsprom.models.content_pool import ContentPoolCapsules


def sparsemax(logits: Tensor, dim: int = -1) -> Tensor:
    """Euclidean projection on the simplex (Martins and Astudillo 2016): exact zeros, sums to 1."""
    z = logits.movedim(dim, -1)
    sorted_z, _ = z.sort(dim=-1, descending=True)
    k = torch.arange(1, z.shape[-1] + 1, device=z.device, dtype=z.dtype)
    cumulative = sorted_z.cumsum(-1)
    support = (1 + k * sorted_z) > cumulative
    size = support.sum(-1, keepdim=True)
    tau = (cumulative.gather(-1, size - 1) - 1) / size.to(z.dtype)
    return (z - tau).clamp_min(0).movedim(-1, dim)


class MotifCapsNet(nn.Module):
    def __init__(self, *, motif_layer: bool, sparse: bool, position: bool, filters: int = 16,
                 kernel: int = 6, channels: int = 8, primary_dim: int = 4, motifs: int = 4,
                 motif_dim: int = 8, window: int = 5, class_dim: int = 8, length: int = 81,
                 routing_iterations: int = 3, dilation: int = 1, nonlinearity: str = "squash",
                 gain_init: float | None = None, head: dict[str, str] | None = None):  # fmt: skip
        super().__init__()
        if head is not None and not motif_layer:
            raise ValueError("the content head sits on the motif layer")
        self.motif_layer, self.sparse, self.position = motif_layer, sparse, position
        self.channels, self.primary_dim, self.window = channels, primary_dim, window
        self.routing_iterations, self.dilation = routing_iterations, dilation
        self.squash = {"squash": squash, "exp": exp_squash}[nonlinearity]
        span = (window - 1) * dilation + 1
        self.stem = nn.Conv1d(4, filters, kernel)
        self.primary = nn.Conv1d(filters, channels * primary_dim, 1)
        positions = length - kernel + 1
        if motif_layer:
            self.motif_weight = nn.Parameter(torch.randn(window, channels, motifs, primary_dim, motif_dim) * 0.1)
            positions, types, pose_dim = positions - span + 1, motifs, motif_dim
        else:
            types, pose_dim = channels, primary_dim
        inputs = positions * types
        self.class_weight = nn.Parameter(torch.randn(types, 2, pose_dim + int(position), class_dim) * 0.1)
        self.bias = nn.Parameter(torch.zeros(2, inputs))
        self.log_gain = nn.Parameter(torch.full((2,), math.log(inputs / 2) if gain_init is None else gain_init))
        self.log_scale = nn.Parameter(torch.tensor(math.log(10.0)))
        self.head = (
            None if head is None else ContentPoolCapsules(inputs, pose_dim + int(position), 2, class_dim, types, **head)
        )
        self.last_support = self.last_presquash = None

    def _motifs(self, primary: Tensor) -> Tensor:  # [B, P, C, d] -> [B, Q, M, e]
        span = (self.window - 1) * self.dilation + 1
        windows = primary.unfold(1, span, 1)[..., :: self.dilation].permute(0, 1, 4, 2, 3)  # [B, Q, w, C, d]
        votes = torch.einsum("bqwcd,wcmde->bqwcme", windows, self.motif_weight).flatten(2, 3)
        logits = votes.new_zeros(votes.shape[:-1])  # [B, Q, n, M]
        for iteration in range(self.routing_iterations):
            outputs = self.squash((logits.softmax(-1).unsqueeze(-1) * votes).sum(2))  # [B, Q, M, e]
            if iteration + 1 < self.routing_iterations:
                logits = logits + (votes * outputs.unsqueeze(2)).sum(-1)
        return outputs

    def forward(self, x: Tensor) -> Tensor:
        h = self.primary(torch.relu(self.stem(x)))  # [B, C*d, P]
        h = self.squash(h.view(h.shape[0], self.channels, self.primary_dim, -1).permute(0, 3, 1, 2))
        if self.motif_layer:
            h = self._motifs(h)
        if self.position:
            where = torch.linspace(0, 1, h.shape[1], device=h.device).view(1, -1, 1, 1)
            h = torch.cat([h, h.norm(dim=-1, keepdim=True) * where], dim=-1)
        if self.head is not None:  # [B, Q, M, e] -> [B, M * Q, e], capsule i = motif * Q + position
            self.head.record_weights = True
            lengths = self.head(h.transpose(1, 2).flatten(1, 2)).norm(dim=-1)
            self.last_support = (self.head.last_weights > 0).sum(2).float().mean().item()
            return self.log_scale.exp() * (lengths[:, 1] - lengths[:, 0])
        votes = torch.einsum("bpte,tjeo->bjpto", h, self.class_weight).flatten(2, 3)  # [B, J, N, o]
        logits = (votes * votes.mean(2, keepdim=True)).sum(-1) / math.sqrt(votes.shape[-1]) + self.bias
        weights = sparsemax(logits, dim=2) if self.sparse else logits.softmax(dim=2)
        total = (weights.unsqueeze(-1) * votes).sum(2) * self.log_gain.exp().unsqueeze(-1)
        self.last_support = (weights > 0).sum(2).float().mean().item()
        self.last_presquash = total.norm(dim=-1).median().item()
        lengths = self.squash(total).norm(dim=-1)
        return self.log_scale.exp() * (lengths[:, 1] - lengths[:, 0])
