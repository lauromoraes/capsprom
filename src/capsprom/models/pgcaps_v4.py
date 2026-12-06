"""PGCaps synthetic stage v4 arms (configs/pgcaps_synthetic_stage_v4.yaml, R-723 to R-725).

`PGCapsNetV4` is `PGCapsNetV3` with two corrections:
C5 the C10 class sum enters its squash divided by one batch scalar over both classes (running
mean in evaluation), applied through the head's `squash` attribute so `content_pool.py` is unchanged;
C6 the promoter capsule takes the direction of the summed vote and, as its length, the second
largest of the four per-type vote lengths at t, so one motif type alone cannot make it long.
C4 (the promoter batch scalar of v3) is kept. `max_head=True` is PG2v4m (C6, no C10, so no C5).
`pgcaps.py`, `pgcaps_v2.py` and `pgcaps_v3.py` stay byte-identical.
"""

from __future__ import annotations

import torch
from torch import Tensor, nn

from capsprom.models import pgcaps
from capsprom.models.pgcaps_v3 import EPSILON, MOMENTUM, PGCapsNetV3

AGREEMENT_FACTOR = 2.0  # readout: the top two type lengths within this factor


class BatchScale(nn.Module):
    """Divide by sqrt(mean |s|^2 + eps): the batch value in training, a running mean in evaluation.

    The running mean starts from the first training batch, as C4 of v3 (R-718).
    """

    def __init__(self) -> None:
        super().__init__()
        self.register_buffer("running_square", torch.tensor(-1.0))
        self.last_raw_norm = self.last_scale = self.last_batch_scale = None

    def forward(self, sums: Tensor) -> Tensor:
        batch_square = sums.square().sum(-1).mean()
        if self.training:
            with torch.no_grad():
                if self.running_square < 0:
                    self.running_square.copy_(batch_square)
                else:
                    self.running_square.lerp_(batch_square, MOMENTUM)
            square = batch_square
        else:
            square = self.running_square.clamp(min=0)
        scale = torch.sqrt(square + EPSILON)
        self.last_raw_norm, self.last_scale = sums.norm(dim=-1).detach(), scale.detach()
        self.last_batch_scale = torch.sqrt(batch_square + EPSILON).detach()
        return sums / scale


class PGCapsNetV4(PGCapsNetV3):
    def __init__(self, agreement: str, *, max_head: bool = False, length: int = 81):
        super().__init__(agreement, max_head=max_head, length=length)
        del self._buffers["running_square"]  # C4 now runs through promoter_scale
        self.promoter_scale = BatchScale()
        if not max_head:  # C5
            self.class_scale = BatchScale()
            self.head.squash = lambda sums: pgcaps.squash(self.class_scale(sums))
        self.last_agreement = None

    def normalise(self, sums: Tensor) -> Tensor:  # C4, as v3
        normalised = self.promoter_scale(sums)
        self.last_raw_norm, self.last_scale = (
            self.promoter_scale.last_raw_norm,
            self.promoter_scale.last_scale,
        )
        return normalised

    def forward(self, x: Tensor) -> Tensor:  # the v3 forward with C6 in the vote sum
        h = self.primary(torch.relu(self.stem(x)))
        h = self.squash(h.view(h.shape[0], self.channels, self.primary_dim, -1).permute(0, 3, 1, 2))
        sums, outputs = self._motif_sums(h)
        if self.agreement == "length":
            content = outputs
        else:
            presence = torch.sigmoid((sums * self.presence_weight).sum(-1) + self.presence_bias)
            self.last_presence = presence.detach()
            content = presence.unsqueeze(-1) * self.pose_norm(sums)
        votes = torch.einsum("bqme,mef->bqmf", content, self.pose_weight)
        by_type = torch.einsum("mqt,bqmf->btmf", self.kernel(), votes)  # [B, T, M, e]
        total = by_type.sum(2)
        top = by_type.norm(dim=-1).topk(2, dim=-1).values  # [B, T, 2]
        self.last_agreement = (top[..., 0] <= AGREEMENT_FACTOR * top[..., 1]).float().mean().item()
        summed = total / (total.norm(dim=-1, keepdim=True) + EPSILON) * top[..., 1:]  # C6
        promoters = pgcaps.squash(self.normalise(summed))
        lengths = promoters.norm(dim=-1)
        self.last_tss, self.last_lengths = lengths.argmax(dim=1).detach(), lengths.detach()
        if self.max_head:
            return self.max_linear(lengths.max(dim=1).values.unsqueeze(-1)).squeeze(-1)
        self.head.record_weights = True
        classes = self.head(promoters).norm(dim=-1)
        self.last_support = (self.head.last_weights > 0).sum(2).float().mean().item()
        return self.log_scale.exp() * (classes[:, 1] - classes[:, 0])


def build_arm_v4(arm: str) -> nn.Module:
    agreement = {"PG2v4": "length", "PG2pv4": "presence", "PG2v4m": "length"}[arm]
    return PGCapsNetV4(agreement, max_head=arm == "PG2v4m")
