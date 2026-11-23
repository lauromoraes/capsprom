"""Generate the Sobol sample of the E16 CNN screening (logs R-263, R-264).

Prints the 64 CNN configurations as YAML for the successor of
configs/cnn_global_recon_study_v1.yaml (stage 1). A test checks that the successor holds
exactly this output, so the sample cannot drift from its seed and mapping. The space is
the `space` block of that contract; second-layer dimensions apply only to two-layer points.
"""

from __future__ import annotations

from collections.abc import Callable

import math

import yaml
from scipy.stats import qmc

SEED = 2026112301
LOG2_POINTS = 6  # 64 points
AXES = (
    "layers",
    "filters_1",
    "kernel_1",
    "pool_1",
    "stride_1",
    "filters_2",
    "kernel_2",
    "pool_2",
    "stride_2",
    "dense_units",
    "learning_rate",
    "batch_size",
)
KERNELS = tuple(range(5, 22, 2))
POOLS = (0, 2, 4, 8, 12)
STRIDES = (1, 2, 3)


def _log_uniform(u: float, low: float, high: float) -> float:
    return math.exp(math.log(low) + u * (math.log(high) - math.log(low)))


def _log_integer(u: float, low: int, high: int) -> int:
    return min(max(round(_log_uniform(u, low, high)), low), high)


def _choice(u: float, values: tuple) -> object:
    return values[min(int(u * len(values)), len(values) - 1)]


def _after(positions: int, kernel: int, stride: int, pool: int) -> int:
    positions = (positions - kernel) // stride + 1
    return positions // pool if pool else positions


def valid_layer_values(positions: int, room: int) -> tuple[tuple[int, ...], Callable[[int, int], tuple[int, ...]]]:
    """Kernels that fit `positions`, and a function giving the pools valid for (kernel, stride).

    `room` is the number of positions the layer must leave: the smallest kernel of the next
    layer, or 1 for the last layer. Conditional mapping of R-265: only combinations with no
    output are excluded; the axes and ranges of the approved space are unchanged.
    """

    kernels = tuple(k for k in KERNELS if positions - k + 1 >= room)

    def pools(kernel: int, stride: int) -> tuple[int, ...]:
        return tuple(p for p in POOLS if _after(positions, kernel, stride, p) >= room)

    return kernels, pools


def map_point(u: list[float], sequence_length: int = 81) -> dict[str, object]:
    """Map one point of the unit cube to a valid CNN configuration (conditional mapping, R-265)."""

    count = _choice(u[0], (1, 2))
    layers, positions = [], sequence_length
    for i in range(count):
        room = min(KERNELS) if i + 1 < count else 1
        kernels, pools = valid_layer_values(positions, room)
        kernel = _choice(u[2 + 4 * i], kernels)
        stride = _choice(u[4 + 4 * i], tuple(s for s in STRIDES if pools(kernel, s)))
        pool = _choice(u[3 + 4 * i], pools(kernel, stride))
        layers.append([_log_integer(u[1 + 4 * i], 32, 512), kernel, pool, stride])
        positions = _after(positions, kernel, stride, pool)
    return {
        "layers": layers,
        "dense_units": _log_integer(u[9], 16, 256),
        "learning_rate": float(f"{_log_uniform(u[10], 1e-5, 1e-3):.3e}"),
        "batch_size": _choice(u[11], (16, 32, 64, 128)),
    }


def sample() -> list[dict[str, object]]:
    sampler = qmc.Sobol(d=len(AXES), scramble=True, seed=SEED)
    points = sampler.random_base2(m=LOG2_POINTS)
    return [{"id": f"c{index:02d}", **map_point(list(point))} for index, point in enumerate(points)]


if __name__ == "__main__":
    print(yaml.safe_dump({"configurations": sample()}, sort_keys=False, width=200, default_flow_style=None), end="")
