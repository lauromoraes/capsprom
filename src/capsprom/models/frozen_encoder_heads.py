"""Heads of the frozen-encoder capsule head pilot (configs/frozen_encoder_capsule_head_pilot_v1.yaml).

All three read frozen DNABERT-6 token embeddings, [batch, 76, 768]. `cnn_head` and `capsule_head`
share the primary convolution (768 -> 256 channels, kernel 9, stride 2, 34 positions), built first
so that the same seed gives both the same initial weights; they differ only in what follows it.
`capsule_head` is CapsPromConfig's defaults without stem and decoder, with F1 (R-807).
"""

from __future__ import annotations

import torch
from torch import Tensor, nn

from .capsprom import DynamicRoutingCapsules, binary_capsule_predictions, margin_loss, squash

TOKENS, HIDDEN = 76, 768
PRIMARY_CHANNELS, PRIMARY_DIM, PRIMARY_KERNEL, PRIMARY_STRIDE = 32, 8, 9, 2
PRIMARY_POSITIONS = (TOKENS - PRIMARY_KERNEL) // PRIMARY_STRIDE + 1  # 34
PRIMARY_CAPSULES = PRIMARY_CHANNELS * PRIMARY_POSITIONS  # 1,088
CLASS_DIM, ROUTING_ITERATIONS, CNN_HIDDEN = 16, 3, 1024
ARMS = ("linear_probe", "cnn_head", "capsule_head")


def _primary_convolution() -> nn.Conv1d:
    return nn.Conv1d(HIDDEN, PRIMARY_CHANNELS * PRIMARY_DIM, PRIMARY_KERNEL, stride=PRIMARY_STRIDE)


class LinearProbe(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.linear = nn.Linear(HIDDEN, 1)

    def forward(self, tokens: Tensor) -> Tensor:
        return self.linear(tokens.mean(dim=1)).squeeze(-1)


class CnnHead(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.primary_convolution = _primary_convolution()
        self.hidden = nn.Linear(PRIMARY_CHANNELS * PRIMARY_DIM, CNN_HIDDEN)
        self.output = nn.Linear(CNN_HIDDEN, 1)

    def forward(self, tokens: Tensor) -> Tensor:
        features = torch.relu(self.primary_convolution(tokens.transpose(1, 2))).amax(dim=2)
        return self.output(torch.relu(self.hidden(features))).squeeze(-1)


class CapsuleHead(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.primary_convolution = _primary_convolution()
        self.digit_capsules = DynamicRoutingCapsules(
            input_capsules=PRIMARY_CAPSULES, input_dim=PRIMARY_DIM, output_capsules=2, output_dim=CLASS_DIM,
            routing_iterations=ROUTING_ITERATIONS, routing_gradient_mode="final_iteration",
            vote_scale=PRIMARY_CAPSULES**-0.5,
        )  # fmt: skip

    def primary(self, tokens: Tensor) -> Tensor:
        """Primary capsules before the squash, [batch, 1088, 8], ordered as in CapsProm."""

        out = self.primary_convolution(tokens.transpose(1, 2))
        out = out.reshape(out.shape[0], PRIMARY_CHANNELS, PRIMARY_DIM, PRIMARY_POSITIONS)
        return out.permute(0, 1, 3, 2).reshape(out.shape[0], PRIMARY_CAPSULES, PRIMARY_DIM)

    def forward(self, tokens: Tensor) -> Tensor:
        """Class-capsule lengths, [batch, 2]."""

        return torch.linalg.vector_norm(self.digit_capsules(squash(self.primary(tokens))), dim=-1)


def build_head(arm: str, seed: int) -> nn.Module:
    torch.manual_seed(seed)
    if arm == "linear_probe":
        return LinearProbe()
    if arm == "cnn_head":
        return CnnHead()
    if arm == "capsule_head":
        return CapsuleHead()
    raise ValueError(f"unknown arm {arm}")


def loss(arm: str, output: Tensor, labels: Tensor) -> Tensor:
    """Binary cross-entropy for the probe and the CNN; the margin loss alone for the capsules."""

    if arm == "capsule_head":
        return margin_loss(labels, output)
    return nn.functional.binary_cross_entropy_with_logits(output, labels.float())


def predict(arm: str, output: Tensor) -> Tensor:
    """0/1 at threshold 0.5: logit > 0, or the longer class capsule."""

    if arm == "capsule_head":
        return binary_capsule_predictions(output)[1]
    return (output > 0).long()
