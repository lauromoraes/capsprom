"""Rule D3: the matched CNN (G2a) of a CapsProm configuration X.

`configs/cnn_global_recon_study_v3.yaml`, `matched_cnn_rule_d3` (R-263, R-264, R-431):

- Layer 1 is X's stem (convolution_filters, convolution_kernel, stride 1, no pooling),
  followed by X's residual stem blocks (`stem_residual_blocks`).
- Layer 2 is X's primary-capsule convolution as a plain ReLU convolution with
  primary_channels x primary_dim filters, primary_kernel, and primary_stride, no pooling.
- The routing and the output capsules become the CNNProm head: one ReLU dense layer and a
  two-way output.

The primary reading takes the integer dense width whose total trainable parameters are
closest to X's (ties to the smaller width); the pair is matched when that total is within 5%
of X's. The sensitivity uses dense 128. Training settings are X's and are not built here.
"""

from __future__ import annotations

from dataclasses import dataclass

from .capsprom import CapsProm, CapsPromConfig
from .cnnprom import CnnPromLayered, CnnPromLayeredConfig

TOLERANCE = 0.05
SENSITIVITY_DENSE_UNITS = 128


def _count(model) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def _require_plain_stem(capsule: CapsPromConfig) -> None:
    """Refuse stem changes the CNN does not build. The capsule-side changes (F1 vote scaling,
    vote init gain, the learned class bias SB2) stay with the capsules and are dropped (R-730)."""

    if capsule.stem_normalization != "none":
        raise ValueError("the D3 matched CNN has no stem normalization")
    if capsule.stem_dropout:
        raise ValueError("the D3 matched CNN has no stem dropout")
    if capsule.primary_normalization != "none":
        raise ValueError("the D3 matched CNN has no primary normalization")
    if capsule.stem_activation != "relu":
        raise ValueError("the D3 matched CNN has no stem activation other than ReLU")


def d3_config(capsule: CapsPromConfig, dense_units: int) -> CnnPromLayeredConfig:
    """The D3 architecture of `capsule` with the given dense width."""

    _require_plain_stem(capsule)

    return CnnPromLayeredConfig(
        layers=(
            (capsule.convolution_filters, capsule.convolution_kernel, 0, 1),
            (capsule.primary_channels * capsule.primary_dim, capsule.primary_kernel, 0, capsule.primary_stride),
        ),
        sequence_length=capsule.sequence_length,
        input_channels=capsule.input_channels,
        dense_units=dense_units,
        stem_residual_blocks=capsule.stem_residual_blocks,
        stem_residual_variant=capsule.stem_residual_variant,
    )


@dataclass(frozen=True)
class MatchedCnn:
    config: CnnPromLayeredConfig
    parameters: int
    capsule_parameters: int

    @property
    def relative_difference(self) -> float:
        return (self.parameters - self.capsule_parameters) / self.capsule_parameters

    @property
    def matched(self) -> bool:
        """False means E15-3 or E4 for this pair is descriptive (D3 primary_matching)."""

        return abs(self.relative_difference) <= TOLERANCE


def matched_cnn(capsule: CapsPromConfig) -> MatchedCnn:
    """The primary D3 reading: the dense width closest in total parameters to X."""

    target = _count(CapsProm(capsule))
    one = _count(CnnPromLayered(d3_config(capsule, 1)))
    per_unit = d3_config(capsule, 1).flattened_features + 1 + 2  # dense weights and bias, output weights
    estimate = max(1, round((target - one) / per_unit) + 1)
    candidates = []
    for width in {max(1, estimate - 1), estimate, estimate + 1}:
        config = d3_config(capsule, width)
        candidates.append((abs(_count(CnnPromLayered(config)) - target), width, config))
    _, _, config = min(candidates, key=lambda c: (c[0], c[1]))
    return MatchedCnn(config, _count(CnnPromLayered(config)), target)


def sensitivity_cnn(capsule: CapsPromConfig) -> MatchedCnn:
    """The predeclared D3 sensitivity: the same architecture with dense 128."""

    config = d3_config(capsule, SENSITIVITY_DENSE_UNITS)
    return MatchedCnn(config, _count(CnnPromLayered(config)), _count(CapsProm(capsule)))

