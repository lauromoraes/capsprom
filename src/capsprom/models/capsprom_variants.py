"""CapsProm variants of modeling pilot P (specs/modeling_methodology.md, Part 2; R-226).

Each arm is a separately named model (M-10); `CapsProm` and its contracts are unchanged.

- A1 `capsprom_embed_k1`: base tokens, embedding `4 x d`, the A0 trunk on 81 positions.
- A2 `capsprom_embed_k2`: overlapping dinucleotide tokens, embedding `16 x d`, 80 positions.
- A2 fast `capsprom_embed_k2_fast`: A2 with its first convolution computed as a 1D convolution
  over the 16 embedding channels, which is the same function. Same parameters and initialization
  as A2; outputs and gradients agree up to the summation order of the convolution algorithms. Under deterministic cuDNN the input gradient of the 2D convolution with a
  kernel of height 16 is about 100 times slower per step; A2 is the only arm that needs that gradient.
  A separate name, because pilot P ran A2 (R-227).
- A3 `capsprom_physchem_dinuc`: dinucleotide tokens through a frozen `16 x P` property table.
- A4 `capsprom_branch_capsule`: A0 primary capsules plus vector-branch capsules, routed together.
- A5 `capsprom_branch_decision`: A0 class capsules and the vector branch fused before a linear head.
- A6 `capsprom_branch_capsule_permuted`: A4 with the vector input permuted across records.

Token models derive their tokens from the one-hot tensor inside `forward`. The branch models
read a packed tensor `[batch, 81 * 4 + V]` (one-hot, then the standardized vector), which
`pack_branch_inputs` builds once per fold from training statistics only.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import NamedTuple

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

TOKEN_MODELS = ("capsprom_embed_k1", "capsprom_embed_k2", "capsprom_physchem_dinuc", "capsprom_embed_k2_fast")
BRANCH_MODELS = ("capsprom_branch_capsule", "capsprom_branch_decision", "capsprom_branch_capsule_permuted")
VARIANT_MODELS = TOKEN_MODELS + BRANCH_MODELS
LOCK_TOKEN_MODELS = TOKEN_MODELS  # F1 and SB2 live in the trunk's digit capsules, which the fast A2 stem also calls
# Pilot K (K1, K2): the A4 branch on the whole CapsProm of a G3 lock, F1 and SB2 included.
LOCK_BRANCH_MODELS = ("capsprom_lock_branch", "capsprom_lock_branch_permuted")
VECTOR_BLOCKS = (
    {"name": "kmer_frequency_3", "encoding": "kmer_frequency", "k": 3, "normalize": True},
    {"name": "gc_content_skew", "encoding": "gc_content_skew", "include_global": True, "include_skew": True},
)


@dataclass(frozen=True)
class CapsPromVariantConfig:
    """Architecture of one pilot P arm; the trunk comes from the `capsule` block of the run."""

    embedding_dim: int | None = None  # A1, A2
    property_table: tuple[tuple[float, ...], ...] | None = None  # A3, rows in AA, AC, ..., TT order
    vector_size: int | None = None  # A4 to A6: length of the packed vector input
    vector_hidden: int = 64
    vector_capsules: int = 8
    permutation_seed: int | None = None  # A6

    def __post_init__(self) -> None:
        if self.embedding_dim is not None and self.embedding_dim < 1:
            raise ValueError("embedding_dim must be positive")
        if self.property_table is not None:
            if len(self.property_table) != 16 or len({len(row) for row in self.property_table}) != 1:
                raise ValueError("property_table must have 16 rows of equal length")
        if min(self.vector_hidden, self.vector_capsules) < 1:
            raise ValueError("vector branch sizes must be positive")


def check_variant(model_name: str, variant: CapsPromVariantConfig | None, capsule: CapsPromConfig) -> None:
    """Fail early when the variant block does not fit the named arm."""

    if model_name in LOCK_BRANCH_MODELS:
        if variant is None or variant.vector_size is None:
            raise ValueError(f"{model_name} requires a capsprom_variant with vector_size")
        if (model_name == "capsprom_lock_branch_permuted") != (variant.permutation_seed is not None):
            raise ValueError("permutation_seed belongs to capsprom_lock_branch_permuted only")
        if capsule.decoder_mode != "disabled" or capsule.sequence_length != 81 or capsule.input_channels != 4:
            raise ValueError("the lock branch models read 81 nt one-hot input and train without the decoder")
        return
    if (model_name in VARIANT_MODELS) != (variant is not None):
        raise ValueError("capsprom_variant belongs to the pilot P variant models only")
    if variant is None:
        return
    if capsule.stem_residual_blocks:
        raise ValueError("the pilot P variants have no residual stem blocks")
    if model_name in LOCK_TOKEN_MODELS:  # E9 at the v3 locks: the CapsProm trunk applies F1 and SB2 itself
        capsule = replace(capsule, vote_scaling="none", class_bias="none")
    require_original_stem_and_votes(capsule, "the pilot P variants")
    if capsule.decoder_mode != "disabled":
        raise ValueError("pilot P variants train without the decoder")
    if model_name in ("capsprom_embed_k1", "capsprom_embed_k2", "capsprom_embed_k2_fast") and variant.embedding_dim is None:
        raise ValueError(f"{model_name} requires embedding_dim")
    if model_name == "capsprom_physchem_dinuc" and variant.property_table is None:
        raise ValueError("capsprom_physchem_dinuc requires property_table")
    if model_name in BRANCH_MODELS and variant.vector_size is None:
        raise ValueError(f"{model_name} requires vector_size")
    if (model_name == "capsprom_branch_capsule_permuted") != (variant.permutation_seed is not None):
        raise ValueError("permutation_seed belongs to capsprom_branch_capsule_permuted only")
    if capsule.sequence_length != 81 or capsule.input_channels != 4:
        raise ValueError("pilot P variants read 81 nt one-hot input")


def _trunk_config(capsule: CapsPromConfig, length: int, channels: int) -> CapsPromConfig:
    return CapsPromConfig(**{**capsule.__dict__, "sequence_length": length, "input_channels": channels,
                             "decoder_mode": "disabled"})


def dinucleotide_tokens(one_hot: Tensor) -> Tensor:
    """Overlapping dinucleotide indices `4 * first + second` in lexicographic order, `[B, L-1]`."""

    bases = one_hot.argmax(dim=-1)
    return 4 * bases[:, :-1] + bases[:, 1:]


class TokenCapsProm(nn.Module):
    """A1 to A3: tokens from the one-hot input, a table, then the unchanged A0 trunk."""

    def __init__(self, model_name: str, capsule: CapsPromConfig, variant: CapsPromVariantConfig) -> None:
        super().__init__()
        self.model_name = model_name
        if model_name == "capsprom_physchem_dinuc":
            table = torch.tensor(variant.property_table, dtype=torch.float32)
            self.register_buffer("table", table)  # frozen: a buffer, never a parameter
            self.embedding = None
            length, channels = capsule.sequence_length - 1, table.shape[1]
        else:
            vocabulary = 4 if model_name == "capsprom_embed_k1" else 16
            assert variant.embedding_dim is not None
            self.embedding = nn.Embedding(vocabulary, variant.embedding_dim)
            length = capsule.sequence_length - (0 if vocabulary == 4 else 1)
            channels = variant.embedding_dim
        self.trunk = CapsProm(_trunk_config(capsule, length, channels))

    def forward(self, one_hot: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        if self.model_name == "capsprom_embed_k1":
            inputs = self.embedding(one_hot.argmax(dim=-1))
        else:
            tokens = dinucleotide_tokens(one_hot)
            inputs = self.embedding(tokens) if self.embedding is not None else self.table[tokens]
        if self.model_name == "capsprom_embed_k2_fast":
            return _trunk_with_conv1d_stem(self.trunk, inputs)
        return self.trunk(inputs, labels=labels)


def _trunk_with_conv1d_stem(trunk: CapsProm, inputs: Tensor) -> CapsPromOutput:
    """The CapsProm trunk on `[B, L, C]` with its stem as `conv1d`; the trunk's own weights are used.

    `Conv2d(1, F, (C, k))` on `[B, 1, C, L]` equals `conv1d` with `C` input channels on `[B, C, L]`.
    """

    cfg = trunk.config
    weight = trunk.convolution.weight[:, 0]  # [F, C, k]
    features = F.relu(F.conv1d(inputs.transpose(1, 2), weight, trunk.convolution.bias)).unsqueeze(2)
    primary = trunk.primary_convolution(features)
    batch = primary.shape[0]
    primary = primary.reshape(batch, cfg.primary_channels, cfg.primary_dim, cfg.primary_positions)
    primary = squash(primary.permute(0, 1, 3, 2).reshape(batch, cfg.primary_capsules, cfg.primary_dim))
    capsules = trunk.digit_capsules(primary)
    return CapsPromOutput(torch.linalg.vector_norm(capsules, dim=-1), None, capsules)


class DecisionOutput(NamedTuple):
    logits: Tensor
    capsules: Tensor


class BranchCapsProm(nn.Module):
    """A4 to A6 (capsule-set fusion) and A5 (decision-level fusion)."""

    def __init__(self, model_name: str, capsule: CapsPromConfig, variant: CapsPromVariantConfig) -> None:
        super().__init__()
        self.decision = model_name == "capsprom_branch_decision"
        self.capsule = _trunk_config(capsule, capsule.sequence_length, capsule.input_channels)
        self.variant = variant
        assert variant.vector_size is not None
        self.sequence = CapsProm(self.capsule)
        self.vector_hidden = nn.Linear(variant.vector_size, variant.vector_hidden)
        cfg = self.capsule
        if self.decision:
            self.head = nn.Linear(cfg.output_capsules * cfg.output_dim + variant.vector_hidden, 2)
        else:
            self.vector_capsules = nn.Linear(variant.vector_hidden, variant.vector_capsules * cfg.primary_dim)
            # The A0 routing layer, widened by the vector capsules; A0's own layer is unused.
            self.sequence.digit_capsules = DynamicRoutingCapsules(
                input_capsules=cfg.primary_capsules + variant.vector_capsules,
                input_dim=cfg.primary_dim,
                output_capsules=cfg.output_capsules,
                output_dim=cfg.output_dim,
                routing_iterations=cfg.routing_iterations,
                routing_mode=cfg.routing_mode,
                routing_gradient_mode=cfg.routing_gradient_mode,
            )

    def split(self, packed: Tensor) -> tuple[Tensor, Tensor]:
        cfg = self.capsule
        width = cfg.sequence_length * cfg.input_channels
        if packed.ndim != 2 or packed.shape[1] != width + self.variant.vector_size:
            raise ValueError("branch models read packed [batch, one-hot + vector] input")
        return packed[:, :width].reshape(-1, cfg.sequence_length, cfg.input_channels), packed[:, width:]

    def forward(self, packed: Tensor, labels: Tensor | None = None):
        one_hot, vector = self.split(packed)
        hidden = F.relu(self.vector_hidden(vector))
        if self.decision:
            capsules = self.sequence(one_hot).capsules
            return DecisionOutput(self.head(torch.cat([capsules.flatten(1), hidden], dim=1)), capsules)
        primary = self._primary_capsules(one_hot)
        cfg = self.capsule
        extra = squash(self.vector_capsules(hidden).reshape(-1, self.variant.vector_capsules, cfg.primary_dim))
        capsules = self.sequence.digit_capsules(torch.cat([primary, extra], dim=1))
        return CapsPromOutput(torch.linalg.vector_norm(capsules, dim=-1), None, capsules)

    def _primary_capsules(self, one_hot: Tensor) -> Tensor:
        cfg, trunk = self.capsule, self.sequence
        features = F.relu(trunk.convolution(trunk._channels_first(one_hot)))
        primary = trunk.primary_convolution(features)
        batch = primary.shape[0]
        primary = primary.reshape(batch, cfg.primary_channels, cfg.primary_dim, cfg.primary_positions)
        primary = primary.permute(0, 1, 3, 2).reshape(batch, cfg.primary_capsules, cfg.primary_dim)
        return squash(primary)


class LockBranchCapsProm(CapsProm):
    """Pilot K (K1, K2): A4's vector capsules routed with the primary capsules of the whole CapsProm.

    The stem, F1 vote scaling and SB2 class bias of the lock apply; F1 divides by the square root of
    the widened input count. Reads the packed input of `pack_branch_inputs`.
    """

    def __init__(self, capsule: CapsPromConfig, variant: CapsPromVariantConfig) -> None:
        super().__init__(capsule)
        cfg = self.config
        assert variant.vector_size is not None
        self.variant = variant
        inputs = cfg.primary_capsules + variant.vector_capsules
        bias = self.digit_capsules._parameters.get("class_bias")
        self.vector_hidden = nn.Linear(variant.vector_size, variant.vector_hidden)
        self.vector_capsules = nn.Linear(variant.vector_hidden, variant.vector_capsules * cfg.primary_dim)
        self.digit_capsules = DynamicRoutingCapsules(
            input_capsules=inputs,
            input_dim=cfg.primary_dim,
            output_capsules=cfg.output_capsules,
            output_dim=cfg.output_dim,
            routing_iterations=cfg.routing_iterations,
            routing_mode=cfg.routing_mode,
            routing_gradient_mode=cfg.routing_gradient_mode,
            vote_scale=inputs**-0.5 if cfg.vote_scaling == "inverse_sqrt" else 1.0,
            vote_init_gain=cfg.vote_init_gain,
        )
        if bias is not None:
            self.digit_capsules.class_bias = bias

    def forward(self, packed: Tensor, labels: Tensor | None = None) -> CapsPromOutput:
        cfg = self.config
        width = cfg.sequence_length * cfg.input_channels
        if packed.ndim != 2 or packed.shape[1] != width + self.variant.vector_size:
            raise ValueError("lock branch models read packed [batch, one-hot + vector] input")
        one_hot = packed[:, :width].reshape(-1, cfg.sequence_length, cfg.input_channels)
        hidden = F.relu(self.vector_hidden(packed[:, width:]))
        extra = squash(self.vector_capsules(hidden).reshape(-1, self.variant.vector_capsules, cfg.primary_dim))
        capsules = self.digit_capsules(torch.cat([self.primary_capsules(one_hot), extra], dim=1))
        return CapsPromOutput(torch.linalg.vector_norm(capsules, dim=-1), None, capsules)


def build_variant(model_name: str, capsule: CapsPromConfig, variant: CapsPromVariantConfig) -> nn.Module:
    check_variant(model_name, variant, capsule)
    if model_name in LOCK_BRANCH_MODELS:
        return LockBranchCapsProm(capsule, variant)
    if model_name in TOKEN_MODELS:
        return TokenCapsProm(model_name, capsule, variant)
    return BranchCapsProm(model_name, capsule, variant)


def decision_loss(output: DecisionOutput, labels: Tensor) -> Tensor:
    return F.cross_entropy(output.logits, labels.to(device=output.logits.device, dtype=torch.long))


def decision_scores(output: DecisionOutput) -> Tensor:
    """Softmax probability of the positive class (A5)."""

    return output.logits.softmax(dim=1)[:, 1]


def pack_branch_inputs(
    train_one_hot: Tensor,
    validation_one_hot: Tensor,
    *,
    permutation_seed: int | None = None,
) -> tuple[Tensor, Tensor]:
    """Pack one-hot and the standardized R4 vector for one fold.

    The vector is the G0 feature set (`VECTOR_BLOCKS`). Mean and SD come from the training
    rows only (a zero SD becomes 1). With `permutation_seed` (A6), the vector rows of the
    training set and of the validation set are each permuted once, separately.
    """

    train_vector = _r4_vectors(train_one_hot)
    validation_vector = _r4_vectors(validation_one_hot)
    mean = train_vector.mean(dim=0)
    sd = train_vector.std(dim=0, unbiased=False)
    sd = torch.where(sd > 0, sd, torch.ones_like(sd))
    train_vector = (train_vector - mean) / sd
    validation_vector = (validation_vector - mean) / sd
    if permutation_seed is not None:
        generator = torch.Generator().manual_seed(permutation_seed)
        train_vector = train_vector[torch.randperm(len(train_vector), generator=generator)]
        validation_vector = validation_vector[torch.randperm(len(validation_vector), generator=generator)]
    return (torch.cat([train_one_hot.flatten(1), train_vector], dim=1),
            torch.cat([validation_one_hot.flatten(1), validation_vector], dim=1))


def vector_size() -> int:
    return int(_r4_vectors(F.one_hot(torch.zeros(1, 81, dtype=torch.long), 4).float()).shape[1])


def _r4_vectors(one_hot: Tensor) -> Tensor:
    from ..features.builder import build_feature_set_from_mapping, encode_sequences_as_vectors

    feature_set = build_feature_set_from_mapping({"combination_mode": "concatenate", "blocks": list(VECTOR_BLOCKS)})
    sequences = ["".join("ACGT"[i] for i in row) for row in one_hot.argmax(dim=-1).tolist()]
    return torch.tensor(encode_sequences_as_vectors(sequences, feature_set), dtype=torch.float32)
