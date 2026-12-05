"""Promoter-grammar capsule network (PGCaps), synthetic stage (configs/pgcaps_synthetic_stage_v1.yaml).

- `sigma70_tss_set`: generator v2, sigma70-like boxes with a known TSS, wrong-spacer, one-box and
  background negatives, and lone decoy boxes.
- `PGCapsNet`: the R-644 motif-capsule layer, then the pose-agreement layer (motif capsules vote
  for a TSS position through a Gaussian kernel), then the C10 class head over the promoter
  capsules. `agreement="length"` is PG2 (presence is the squashed length); `"presence"` is PG2p
  (sigmoid presence and LayerNorm pose, from the unsquashed routed sum).

New code beside the pinned `motif_caps.py`, `content_pool.py` and `spacing_caps.py`, which stay
unchanged so that PG1 is the R-644 model.
"""

from __future__ import annotations

import math

import numpy as np
import torch
from torch import Tensor, nn

from capsprom.models.capsprom import squash
from capsprom.models.content_pool import ContentPoolCapsules
from capsprom.models.motif_caps import MotifCapsNet
from capsprom.models.spacing_caps import (
    ALPHABET,
    MINUS_10,
    MINUS_35,
    NEGATIVE_SPACERS,
    POSITIVE_SPACERS,
)

BOX = 6
TSS_AFTER_MINUS_10 = 7  # TSS = end of the -10 box + 7 nt
NEGATIVE_KINDS = ("wrong_spacer", "one_box", "background")
C10 = {"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"}
R644 = {
    "motif_layer": True,
    "sparse": False,
    "position": False,
    "window": 9,
    "dilation": 4,
    "head": C10,
}


def _pairs_valid(minus_35: list[int], minus_10: list[int]) -> bool:
    """Whether any -35 / -10 pair has a positive spacer (15 to 19)."""
    return any(b - (a + BOX) in POSITIVE_SPACERS for a in minus_35 for b in minus_10)


def sigma70_tss_set(n: int, length: int = 81, seed: int = 0, mutation_rate: float = 0.1,
                    decoy_rate: float = 0.3) -> tuple[list[str], np.ndarray, dict[str, np.ndarray]]:  # fmt: skip
    """Rows alternate label 0 / 1; negatives cycle wrong_spacer, one_box, background.

    Records hold -1 where a field does not apply. A decoy is a lone box placed off every other box
    and never forming a positive spacer with an opposite box, so it cannot change the label.
    """
    rng = np.random.default_rng(seed)
    letters = list(ALPHABET)
    sequences, labels = [], []
    fields = (
        "kind",
        "spacer",
        "minus_35_start",
        "minus_10_start",
        "tss",
        "decoy_start",
        "decoy_box",
    )
    records = {key: [] for key in fields}
    for i in range(n):
        label = i % 2
        kind = "positive" if label else NEGATIVE_KINDS[(i // 2) % 3]
        chars = list(rng.choice(letters, size=length))
        boxes: list[tuple[int, str]] = []
        spacer = tss = -1
        if kind in ("positive", "wrong_spacer"):
            spacer = int(rng.choice(POSITIVE_SPACERS if label else NEGATIVE_SPACERS))
            reach = BOX + spacer + BOX + (TSS_AFTER_MINUS_10 if label else 0)
            start = int(rng.integers(0, length - reach + 1))
            boxes = [(start, MINUS_35), (start + BOX + spacer, MINUS_10)]
            if label:
                tss = start + BOX + spacer + BOX - 1 + TSS_AFTER_MINUS_10
        elif kind == "one_box":
            boxes = [
                (
                    int(rng.integers(0, length - BOX + 1)),
                    MINUS_35 if rng.random() < 0.5 else MINUS_10,
                )
            ]
        decoy_start, decoy_box = -1, ""
        if rng.random() < decoy_rate:
            decoy_box = MINUS_35 if rng.random() < 0.5 else MINUS_10
            allowed = []
            for p in range(length - BOX + 1):
                if any(abs(p - q) < BOX for q, _ in boxes):
                    continue
                m35 = [q for q, b in boxes if b == MINUS_35] + (
                    [p] if decoy_box == MINUS_35 else []
                )
                m10 = [q for q, b in boxes if b == MINUS_10] + (
                    [p] if decoy_box == MINUS_10 else []
                )
                if _pairs_valid(m35, m10) != bool(label):
                    continue
                if (
                    label
                    and len(m35) * len(m10) > 1
                    and sum(b - (a + BOX) in POSITIVE_SPACERS for a in m35 for b in m10) > 1
                ):
                    continue  # a second valid pair would make the TSS ambiguous
                allowed.append(p)
            if allowed:
                decoy_start = int(rng.choice(allowed))
                boxes.append((decoy_start, decoy_box))
            else:
                decoy_box = ""
        for offset, motif in boxes:
            for k, base in enumerate(motif):
                chars[offset + k] = (
                    str(rng.choice(letters)) if rng.random() < mutation_rate else base
                )
        m35 = next((q for q, b in boxes[:2] if b == MINUS_35 and q != decoy_start), -1)
        m10 = next((q for q, b in boxes[:2] if b == MINUS_10 and q != decoy_start), -1)
        sequences.append("".join(chars))
        labels.append(label)
        for key, value in zip(fields, (kind, spacer, m35, m10, tss, decoy_start, decoy_box)):
            records[key].append(value)
    return sequences, np.array(labels), {key: np.array(value) for key, value in records.items()}


class PGCapsNet(MotifCapsNet):
    """PG2 (`agreement="length"`) or PG2p (`agreement="presence"`) on the R-644 settings."""

    def __init__(
        self, agreement: str, *, length: int = 81, initial_sigma: float = 4.0, reach: float = 40.0
    ):
        if agreement not in ("length", "presence"):
            raise ValueError(f"{agreement!r} is not 'length' or 'presence'")
        options = {key: value for key, value in R644.items() if key != "head"}
        super().__init__(**options, length=length)
        del self.class_weight, self.bias, self.log_gain  # the built-in class layer is not used
        self.agreement, self.length = agreement, length
        kernel = self.stem.kernel_size[0]
        span = (self.window - 1) * self.dilation + 1
        motifs, motif_dim = self.motif_weight.shape[2], self.motif_weight.shape[4]
        # motif position q sits at the centre of its receptive field, x_q = q + 18.5 for R-644
        self.register_buffer(
            "centre", torch.arange(length - kernel - span + 2) + (kernel - 1) / 2 + (span - 1) / 2
        )
        self.register_buffer("candidates", torch.arange(length, dtype=torch.float32))
        self.delta = nn.Parameter(torch.linspace(-reach, reach, motifs))
        self.rho = nn.Parameter(torch.full((motifs,), math.log(math.expm1(initial_sigma - 1))))
        self.pose_weight = nn.Parameter(torch.randn(motifs, motif_dim, motif_dim) * 0.1)
        if agreement == "presence":
            self.presence_weight = nn.Parameter(torch.randn(motifs, motif_dim) * 0.1)
            self.presence_bias = nn.Parameter(torch.zeros(motifs))
            self.pose_norm = nn.LayerNorm(motif_dim)
        self.head = ContentPoolCapsules(length, motif_dim, 2, 8, 1, **C10)
        self.last_tss = self.last_presence = None

    def sigma(self) -> Tensor:
        return 1 + nn.functional.softplus(self.rho)

    def kernel(self) -> Tensor:  # [M, Q, T]
        predicted = self.centre.view(1, -1, 1) + self.delta.view(-1, 1, 1)
        distance = self.candidates.view(1, 1, -1) - predicted
        return torch.exp(-distance.square() / (2 * self.sigma().view(-1, 1, 1).square()))

    def _motif_sums(
        self, primary: Tensor
    ) -> tuple[Tensor, Tensor]:  # the routing of MotifCapsNet._motifs
        span = (self.window - 1) * self.dilation + 1
        windows = primary.unfold(1, span, 1)[..., :: self.dilation].permute(0, 1, 4, 2, 3)
        votes = torch.einsum("bqwcd,wcmde->bqwcme", windows, self.motif_weight).flatten(2, 3)
        logits = votes.new_zeros(votes.shape[:-1])
        for iteration in range(self.routing_iterations):
            sums = (logits.softmax(-1).unsqueeze(-1) * votes).sum(2)  # [B, Q, M, e]
            outputs = self.squash(sums)
            if iteration + 1 < self.routing_iterations:
                logits = logits + (votes * outputs.unsqueeze(2)).sum(-1)
        return sums, outputs

    def forward(self, x: Tensor) -> Tensor:
        h = self.primary(torch.relu(self.stem(x)))
        h = self.squash(h.view(h.shape[0], self.channels, self.primary_dim, -1).permute(0, 3, 1, 2))
        sums, outputs = self._motif_sums(h)
        if self.agreement == "length":
            content = outputs
        else:
            presence = torch.sigmoid(
                (sums * self.presence_weight).sum(-1) + self.presence_bias
            )  # [B, Q, M]
            self.last_presence = presence.detach()
            content = presence.unsqueeze(-1) * self.pose_norm(sums)
        votes = torch.einsum("bqme,mef->bqmf", content, self.pose_weight)
        promoters = squash(torch.einsum("mqt,bqmf->btf", self.kernel(), votes))  # [B, T, e]
        self.last_tss = promoters.norm(dim=-1).argmax(dim=1).detach()
        self.head.record_weights = True
        lengths = self.head(promoters).norm(dim=-1)
        self.last_support = (self.head.last_weights > 0).sum(2).float().mean().item()
        return self.log_scale.exp() * (lengths[:, 1] - lengths[:, 0])


def build_arm(arm: str) -> nn.Module:
    """PG1 is the R-644 model; PG2 and PG2p add the pose-agreement layer."""
    if arm == "PG1":
        return MotifCapsNet(**R644)
    return PGCapsNet({"PG2": "length", "PG2p": "presence"}[arm])
