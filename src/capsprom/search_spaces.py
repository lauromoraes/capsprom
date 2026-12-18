"""Search spaces on the unit cube (R-266).

A space maps a point of [0, 1]^d to a configuration (`decode`) and a configuration back to
a point that decodes to it (`encode`). Screening samples and the TPE sampler of a study
draw on the cube, so both use one mapping, and starting trials enter as encoded points.
Choices are equal bins; log-scaled integers are rounded. The CNN space uses the
conditional mapping of R-265: a layer only takes values that leave room for the next.

Both spaces may carry the residual stem axis of R-416 (`stem_residual_blocks`). It exists
only when its values differ from the default (0,), so a space without it has the same
dimensions and decodes the same configurations as before. The capsule space may carry the
class-capsule dimension as a last axis the same way (`output_dims`, empty by default): the
dense-base dimension search was the first to search it (R-643), the G3 frozen space v2 the
second (R-1062).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence


def log_uniform(u: float, low: float, high: float) -> float:
    return math.exp(math.log(low) + u * (math.log(high) - math.log(low)))


def log_integer(u: float, low: int, high: int) -> int:
    return min(max(round(log_uniform(u, low, high)), low), high)


def choice(u: float, values: Sequence[Any]) -> Any:
    return values[min(int(u * len(values)), len(values) - 1)]


def choice_point(value: Any, values: Sequence[Any]) -> float:
    """The centre of the bin of `value`."""

    return (list(values).index(value) + 0.5) / len(values)


def log_point(value: float, low: float, high: float) -> float:
    if not low <= value <= high:
        raise ValueError(f"{value} is outside [{low}, {high}]")
    if low == high:
        return 0.5
    return (math.log(value) - math.log(low)) / (math.log(high) - math.log(low))


def three_significant(value: float) -> float:
    return float(f"{value:.3e}")


RESIDUAL_AXIS = "stem_residual_blocks"


def _residual_axes(values: tuple[int, ...]) -> tuple[str, ...]:
    return () if values == (0,) else (RESIDUAL_AXIS,)


def check_round_trip(space: Any, config: dict[str, Any]) -> list[float]:
    point = space.encode(config)
    if space.decode(point) != config:
        raise ValueError(f"{config} is not reachable in this space")
    return point


@dataclass(frozen=True)
class CnnSearchSpace:
    """The E16 CNN space (configs/cnn_global_recon_study_v1.yaml); defaults are the approved ranges."""

    layer_counts: tuple[int, ...] = (1, 2)
    filters: tuple[int, int] = (32, 512)
    kernels: tuple[int, ...] = tuple(range(5, 22, 2))
    pools: tuple[int, ...] = (0, 2, 4, 8, 12)
    strides: tuple[int, ...] = (1, 2, 3)
    dense_units: tuple[int, int] = (16, 256)
    learning_rate: tuple[float, float] = (1e-5, 1e-3)
    batch_sizes: tuple[int, ...] = (16, 32, 64, 128)
    sequence_length: int = 81
    stem_residual_blocks: tuple[int, ...] = (0,)

    base_axes = (
        "layers",
        "filters_1", "kernel_1", "pool_1", "stride_1",
        "filters_2", "kernel_2", "pool_2", "stride_2",
        "dense_units", "learning_rate", "batch_size",
    )  # fmt: skip

    @property
    def axes(self) -> tuple[str, ...]:
        return self.base_axes + _residual_axes(self.stem_residual_blocks)

    @property
    def dimensions(self) -> int:
        return len(self.axes)

    @staticmethod
    def after(positions: int, kernel: int, stride: int, pool: int) -> int:
        positions = (positions - kernel) // stride + 1
        return positions // pool if pool else positions

    def _options(self, positions: int, room: int) -> tuple[tuple[int, ...], Any, Any]:
        kernels = tuple(k for k in self.kernels if positions - k + 1 >= room)

        def pools(kernel: int, stride: int) -> tuple[int, ...]:
            return tuple(p for p in self.pools if self.after(positions, kernel, stride, p) >= room)

        def strides(kernel: int) -> tuple[int, ...]:
            return tuple(s for s in self.strides if pools(kernel, s))

        return kernels, strides, pools

    def decode(self, u: Sequence[float]) -> dict[str, Any]:
        count = choice(u[0], self.layer_counts)
        layers, positions = [], self.sequence_length
        for i in range(count):
            room = min(self.kernels) if i + 1 < count else 1
            kernels, strides, pools = self._options(positions, room)
            kernel = choice(u[2 + 4 * i], kernels)
            stride = choice(u[4 + 4 * i], strides(kernel))
            pool = choice(u[3 + 4 * i], pools(kernel, stride))
            layers.append([log_integer(u[1 + 4 * i], *self.filters), kernel, pool, stride])
            positions = self.after(positions, kernel, stride, pool)
        config = {
            "layers": layers,
            "dense_units": log_integer(u[9], *self.dense_units),
            "learning_rate": three_significant(log_uniform(u[10], *self.learning_rate)),
            "batch_size": choice(u[11], self.batch_sizes),
        }
        if len(self.axes) > 12:
            config[RESIDUAL_AXIS] = choice(u[12], self.stem_residual_blocks)
        return config

    def encode(self, config: dict[str, Any]) -> list[float]:
        layers = config["layers"]
        point = [0.5] * self.dimensions
        point[0] = choice_point(len(layers), self.layer_counts)
        positions = self.sequence_length
        for i, (filters, kernel, pool, stride) in enumerate(layers):
            room = min(self.kernels) if i + 1 < len(layers) else 1
            kernels, strides, pools = self._options(positions, room)
            point[1 + 4 * i] = log_point(filters, *self.filters)
            point[2 + 4 * i] = choice_point(kernel, kernels)
            point[4 + 4 * i] = choice_point(stride, strides(kernel))
            point[3 + 4 * i] = choice_point(pool, pools(kernel, stride))
            positions = self.after(positions, kernel, stride, pool)
        point[9] = log_point(config["dense_units"], *self.dense_units)
        point[10] = log_point(config["learning_rate"], *self.learning_rate)
        point[11] = choice_point(config["batch_size"], self.batch_sizes)
        if len(self.axes) > 12:
            point[12] = choice_point(config[RESIDUAL_AXIS], self.stem_residual_blocks)
        return point

    def parameter_count(self, config: dict[str, Any]) -> int:
        from .models.cnnprom import CnnPromLayered, CnnPromLayeredConfig

        model = CnnPromLayered(
            CnnPromLayeredConfig(
                layers=tuple(tuple(layer) for layer in config["layers"]),
                sequence_length=self.sequence_length,
                dense_units=config["dense_units"],
                stem_residual_blocks=config.get(RESIDUAL_AXIS, 0),
            )
        )
        return sum(p.numel() for p in model.parameters() if p.requires_grad)


@dataclass(frozen=True)
class CapsPromSearchSpace:
    """The G3 screening space (configs/capsprom_g3_screening_v1.yaml); a frozen space narrows it."""

    convolution_filters: tuple[int, int] = (64, 512)  # log scale, multiples of 32
    convolution_kernels: tuple[int, ...] = tuple(range(5, 22, 2))
    primary_channels: tuple[int, int] = (8, 64)
    primary_dims: tuple[int, ...] = tuple(range(4, 17))
    primary_kernels: tuple[int, ...] = tuple(range(5, 16, 2))
    primary_strides: tuple[int, ...] = (1, 2, 3)
    routing_iterations: tuple[int, ...] = (1, 2, 3, 4, 5)
    routing_gradient_modes: tuple[str, ...] = ("final_iteration", "full")
    learning_rate: tuple[float, float] = (1e-5, 1e-3)
    batch_sizes: tuple[int, ...] = (16, 32, 64, 128)
    output_dims: tuple[int, ...] = ()  # empty: output_dim stays at its fixed value, as in v1
    fixed_axes: tuple[tuple[str, Any], ...] = (
        ("output_capsules", 2),
        ("output_dim", 16),
        ("routing_mode", "dynamic"),
        ("decoder_mode", "disabled"),
    )
    sequence_length: int = 81
    stem_residual_blocks: tuple[int, ...] = (0,)

    base_axes = (
        "convolution_filters", "convolution_kernel", "primary_channels", "primary_dim",
        "primary_kernel", "primary_stride", "routing_iterations", "routing_gradient_mode",
        "learning_rate", "batch_size",
    )  # fmt: skip

    @property
    def axes(self) -> tuple[str, ...]:
        return (
            self.base_axes
            + _residual_axes(self.stem_residual_blocks)
            + (("output_dim",) if self.output_dims else ())
        )

    @property
    def dimensions(self) -> int:
        return len(self.axes)

    def decode(self, u: Sequence[float]) -> dict[str, Any]:
        low, high = self.convolution_filters
        filters = 32 * round(log_uniform(u[0], low, high) / 32)
        config = {
            "convolution_filters": min(max(filters, low), high),
            "convolution_kernel": choice(u[1], self.convolution_kernels),
            "primary_channels": log_integer(u[2], *self.primary_channels),
            "primary_dim": choice(u[3], self.primary_dims),
            "primary_kernel": choice(u[4], self.primary_kernels),
            "primary_stride": choice(u[5], self.primary_strides),
            "routing_iterations": choice(u[6], self.routing_iterations),
            "routing_gradient_mode": choice(u[7], self.routing_gradient_modes),
            "learning_rate": three_significant(log_uniform(u[8], *self.learning_rate)),
            "batch_size": choice(u[9], self.batch_sizes),
        }
        if RESIDUAL_AXIS in self.axes:
            config[RESIDUAL_AXIS] = choice(u[10], self.stem_residual_blocks)
        if self.output_dims:
            config["output_dim"] = choice(u[len(self.axes) - 1], self.output_dims)
        return config

    def encode(self, config: dict[str, Any]) -> list[float]:
        point = [
            log_point(config["convolution_filters"], *self.convolution_filters),
            choice_point(config["convolution_kernel"], self.convolution_kernels),
            log_point(config["primary_channels"], *self.primary_channels),
            choice_point(config["primary_dim"], self.primary_dims),
            choice_point(config["primary_kernel"], self.primary_kernels),
            choice_point(config["primary_stride"], self.primary_strides),
            choice_point(config["routing_iterations"], self.routing_iterations),
            choice_point(config["routing_gradient_mode"], self.routing_gradient_modes),
            log_point(config["learning_rate"], *self.learning_rate),
            choice_point(config["batch_size"], self.batch_sizes),
        ]
        if RESIDUAL_AXIS in self.axes:
            point.append(choice_point(config[RESIDUAL_AXIS], self.stem_residual_blocks))
        if self.output_dims:
            point.append(choice_point(config["output_dim"], self.output_dims))
        return point

    def parameter_count(self, config: dict[str, Any]) -> int:
        from .models.capsprom import CapsProm, CapsPromConfig

        fixed = dict(self.fixed_axes)
        architecture = {axis: config[axis] for axis in self.base_axes[:8]}
        model = CapsProm(
            CapsPromConfig(
                sequence_length=self.sequence_length,
                output_capsules=fixed["output_capsules"],
                output_dim=config.get("output_dim", fixed["output_dim"]),
                routing_mode=fixed["routing_mode"],
                decoder_mode=fixed["decoder_mode"],
                stem_residual_blocks=config.get(RESIDUAL_AXIS, 0),
                **architecture,
            )
        )
        return sum(p.numel() for p in model.parameters() if p.requires_grad)
