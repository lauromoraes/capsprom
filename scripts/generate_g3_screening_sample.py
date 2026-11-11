"""Generate the Sobol sample of the G3 screening (logs R-151, R-152).

Prints the 64 CapsProm configurations as YAML for
configs/capsprom_g3_screening_v1.yaml. tests/test_g3_screening_config.py checks that the
config holds exactly this output, so the sample cannot drift from its seed and mapping.
"""

from __future__ import annotations

import math

import yaml
from scipy.stats import qmc

SEED = 2026111002
LOG2_POINTS = 6  # 64 points
AXES = (
    "convolution_filters",
    "convolution_kernel",
    "primary_channels",
    "primary_dim",
    "primary_kernel",
    "primary_stride",
    "routing_iterations",
    "routing_gradient_mode",
    "learning_rate",
    "batch_size",
)


def _log_uniform(u: float, low: float, high: float) -> float:
    return math.exp(math.log(low) + u * (math.log(high) - math.log(low)))


def _choice(u: float, values: tuple) -> object:
    return values[min(int(u * len(values)), len(values) - 1)]


def map_point(u: list[float]) -> dict[str, object]:
    """Map one point of the unit cube to a CapsProm configuration."""

    filters = 32 * round(_log_uniform(u[0], 64, 512) / 32)
    return {
        "convolution_filters": min(max(filters, 64), 512),
        "convolution_kernel": _choice(u[1], tuple(range(5, 22, 2))),
        "primary_channels": min(max(round(_log_uniform(u[2], 8, 64)), 8), 64),
        "primary_dim": _choice(u[3], tuple(range(4, 17))),
        "primary_kernel": _choice(u[4], tuple(range(5, 16, 2))),
        "primary_stride": _choice(u[5], (1, 2, 3)),
        "routing_iterations": _choice(u[6], (1, 2, 3, 4, 5)),
        "routing_gradient_mode": _choice(u[7], ("final_iteration", "full")),
        "learning_rate": float(f"{_log_uniform(u[8], 1e-5, 1e-3):.3e}"),
        "batch_size": _choice(u[9], (16, 32, 64, 128)),
    }


def sample() -> list[dict[str, object]]:
    sampler = qmc.Sobol(d=len(AXES), scramble=True, seed=SEED)
    points = sampler.random_base2(m=LOG2_POINTS)
    return [{"id": f"s{index:02d}", **map_point(list(point))} for index, point in enumerate(points)]


if __name__ == "__main__":
    print(yaml.safe_dump({"configurations": sample()}, sort_keys=False, width=200), end="")
