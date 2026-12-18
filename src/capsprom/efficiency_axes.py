"""Hardware-independent cost axes of the neural models: multiply-accumulate operations per example.

Counting convention, fixed here so the thesis states what the code counts:

- one forward pass of one example, weights times activations only;
- a convolution costs output_positions x output_channels x input_channels x kernel;
- a dense layer costs inputs x outputs;
- the capsule votes cost input_capsules x output_capsules x input_dim x output_dim;
- one routing iteration costs input_capsules x output_capsules x output_dim for the coupled sum,
  and every iteration but the last costs the same again for the agreement update of the logits;
  uniform coupling is one iteration and no update;
- biases, ReLU, pooling, squash, softmax, the vote scaling and the capsule length are not counted;
- the decoder is counted only when the configuration builds it.

Trainable parameters are not computed here: the callers count them on the built model.
"""

from __future__ import annotations

from .models.capsprom import CapsPromConfig
from .models.cnnprom import CnnPromLayeredConfig


def capsprom_macs(config: CapsPromConfig) -> dict[str, int]:
    """MACs per example of a CapsProm, by part; `total` is their sum."""

    if config.stem_residual_blocks or config.stem_normalization != "none" or config.primary_normalization != "none":
        raise ValueError("the count covers the plain stem only")
    stem_positions = config.sequence_length - config.convolution_kernel + 1
    primary_outputs = config.primary_channels * config.primary_dim
    pairs = config.primary_capsules * config.output_capsules
    iterations = 1 if config.routing_mode == "uniform" else config.routing_iterations
    parts = {
        "stem_convolution": stem_positions * config.convolution_filters * config.input_channels * config.convolution_kernel,
        "primary_convolution": config.primary_positions * primary_outputs * config.convolution_filters * config.primary_kernel,
        "votes": pairs * config.primary_dim * config.output_dim,
        "routing": (2 * iterations - 1) * pairs * config.output_dim,
        "decoder": 0,
    }
    if config.decoder_mode != "disabled":
        first = config.output_dim * (config.output_capsules if config.decoder_mode == "masked_flatten" else 1)
        widths = (first, *config.decoder_hidden, config.sequence_length * config.input_channels)
        parts["decoder"] = sum(a * b for a, b in zip(widths, widths[1:]))
    return parts | {"total": sum(parts.values())}


def layered_cnn_macs(config: CnnPromLayeredConfig) -> dict[str, int]:
    """MACs per example of a layered CNN (CNNProm or the matched CNN), by part."""

    if config.stem_residual_blocks:
        raise ValueError("the count covers the plain stem only")
    positions, channels, convolutions = config.sequence_length, config.input_channels, 0
    for layer in config.layers:
        filters, kernel, pool = layer[:3]
        positions = (positions - kernel) // config.stride_of(layer) + 1
        convolutions += positions * filters * channels * kernel
        if pool:
            positions //= pool
        channels = filters
    parts = {
        "convolutions": convolutions,
        "dense": config.flattened_features * config.dense_units,
        "output": config.dense_units * 2,
    }
    return parts | {"total": sum(parts.values())}
