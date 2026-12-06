"""PGCaps synthetic stage v3 arms (configs/pgcaps_synthetic_stage_v3.yaml, R-710 to R-717).

`PGCapsNetV3` is `PGCapsNetV2` with C4: the promoter vote sum is divided by one scalar r, the
root-mean-square promoter norm over the batch and every candidate t (training) or the square root
of a running mean of r^2 (evaluation, momentum 0.1), before the Sabour squash. `max_head=True` is
PG2v3m: the C10 head is replaced by max_t |P_t| and a two-parameter linear logit (proposal 3.7).
`pgcaps.py` and `pgcaps_v2.py` stay byte-identical.
"""

from __future__ import annotations

import torch
from torch import Tensor, nn

from capsprom.models import pgcaps
from capsprom.models.pgcaps_v2 import PGCapsNetV2

MOMENTUM, EPSILON = 0.1, 1e-6


class PGCapsNetV3(PGCapsNetV2):
    def __init__(self, agreement: str, *, max_head: bool = False, length: int = 81):
        super().__init__(agreement, length=length)
        # negative until the first training batch, which sets it (BatchNorm starts at 1, which is
        # about 6e4 times the r^2 that D0 measured and would take about 100 steps to forget)
        self.register_buffer("running_square", torch.tensor(-1.0))
        self.max_head = max_head
        if max_head:
            del self.head, self.log_scale
            self.max_linear = nn.Linear(1, 1)
        self.last_lengths = self.last_raw_norm = self.last_scale = None

    def normalise(self, sums: Tensor) -> Tensor:  # C4
        if self.training:
            square = sums.square().sum(-1).mean()
            with torch.no_grad():
                if self.running_square < 0:
                    self.running_square.copy_(square)
                else:
                    self.running_square.lerp_(square, MOMENTUM)
        else:
            square = self.running_square.clamp(min=0)
        scale = torch.sqrt(square + EPSILON)
        self.last_raw_norm, self.last_scale = sums.norm(dim=-1).detach(), scale.detach()
        return sums / scale

    def forward(self, x: Tensor) -> Tensor:  # the v1 forward with C4 before the promoter squash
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
        summed = torch.einsum("mqt,bqmf->btf", self.kernel(), votes)
        promoters = pgcaps.squash(self.normalise(summed))  # module lookup: D0 wraps pgcaps.squash
        lengths = promoters.norm(dim=-1)
        self.last_tss, self.last_lengths = lengths.argmax(dim=1).detach(), lengths.detach()
        if self.max_head:
            return self.max_linear(lengths.max(dim=1).values.unsqueeze(-1)).squeeze(-1)
        self.head.record_weights = True
        classes = self.head(promoters).norm(dim=-1)
        self.last_support = (self.head.last_weights > 0).sum(2).float().mean().item()
        return self.log_scale.exp() * (classes[:, 1] - classes[:, 0])


def build_arm_v3(arm: str) -> nn.Module:
    agreement = {"PG2v3": "length", "PG2pv3": "presence", "PG2v3m": "length"}[arm]
    return PGCapsNetV3(agreement, max_head=arm == "PG2v3m")
