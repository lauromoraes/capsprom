"""PGCaps synthetic stage v2 arms (configs/pgcaps_synthetic_stage_v2.yaml, R-702 to R-705).

`PGCapsNetV2` is the v1 `PGCapsNet` with the three agreement-layer corrections:
C1 the kernel-weighted vote sum is divided by sqrt(N), N = motif positions x types (folded into
the kernel, so the v1 forward is reused unchanged); C2 delta = 40 d and sigma = 1 + 10 softplus(r);
C3 sigma starts at 8 nt. `pgcaps.py` stays byte-identical to the v1 run.
"""

from __future__ import annotations

import math

import torch
from torch import Tensor, nn

from capsprom.models.pgcaps import PGCapsNet

DELTA_SCALE, SIGMA_SCALE, INITIAL_SIGMA = 40.0, 10.0, 8.0


class PGCapsNetV2(PGCapsNet):
    def __init__(self, agreement: str, *, length: int = 81):
        super().__init__(agreement, length=length, initial_sigma=INITIAL_SIGMA, reach=DELTA_SCALE)
        start_delta, motifs = self._parameters.pop("delta").detach(), self.motif_weight.shape[2]
        del self._parameters["rho"]
        self.delta_unit = nn.Parameter(start_delta / DELTA_SCALE)  # the v1 grid, in units of 40 nt
        self.sigma_unit = nn.Parameter(
            torch.full((motifs,), math.log(math.expm1((INITIAL_SIGMA - 1) / SIGMA_SCALE)))
        )
        self.votes = self.centre.numel() * motifs  # N of C1

    @property
    def delta(self) -> Tensor:
        return DELTA_SCALE * self.delta_unit

    def sigma(self) -> Tensor:
        return 1 + SIGMA_SCALE * nn.functional.softplus(self.sigma_unit)

    def kernel(self) -> Tensor:  # C1: the vote sum over sqrt(N), applied through the kernel
        return super().kernel() / math.sqrt(self.votes)


def build_arm_v2(arm: str) -> nn.Module:
    return PGCapsNetV2({"PG2v2": "length", "PG2pv2": "presence"}[arm])
