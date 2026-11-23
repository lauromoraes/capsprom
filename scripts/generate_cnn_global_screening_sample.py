"""Generate the Sobol sample of the E16 CNN screening (logs R-263 to R-266).

Prints the 64 CNN configurations as YAML for the successor of
configs/cnn_global_recon_study_v1.yaml (stage 1). A test checks that the successor holds
exactly this output, so the sample cannot drift from its seed and mapping. The mapping is
`capsprom.search_spaces.CnnSearchSpace`, the same one the TPE sampler of stage 2 decodes
(conditional mapping, R-265).
"""

from __future__ import annotations

import yaml
from scipy.stats import qmc

from capsprom.search_spaces import CnnSearchSpace

SEED = 2026112301
LOG2_POINTS = 6  # 64 points
SPACE = CnnSearchSpace()
AXES = SPACE.axes


def map_point(u: list[float]) -> dict[str, object]:
    """Map one point of the unit cube to a valid CNN configuration."""

    return SPACE.decode(u)


def sample() -> list[dict[str, object]]:
    sampler = qmc.Sobol(d=len(AXES), scramble=True, seed=SEED)
    points = sampler.random_base2(m=LOG2_POINTS)
    return [{"id": f"c{index:02d}", **map_point(list(point))} for index, point in enumerate(points)]


if __name__ == "__main__":
    print(yaml.safe_dump({"configurations": sample()}, sort_keys=False, width=200, default_flow_style=None), end="")
