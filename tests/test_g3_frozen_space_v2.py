"""The frozen space v2 of the local G3 study: its pins, its axes and what it adds to v1 (R-1062).

v2 differs from v1 on two axes only: `output_dim` becomes a search axis and `primary_dims`
extends downward to the floor stage S1 measured (R-1045). Everything else is v1's.
"""

import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.models.capsprom import CapsPromConfig
from capsprom.search_spaces import CapsPromSearchSpace, check_round_trip

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_frozen_space_v2.yaml"
V1 = ROOT / "configs" / "capsprom_g3_frozen_space_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _space(path: Path = CONFIG) -> dict:
    return _load(path)["frozen_space"]


def _built(path: Path = CONFIG) -> CapsPromSearchSpace:
    return CapsPromSearchSpace(**{k: tuple(v) for k, v in _space(path).items()})


@pytest.mark.parametrize("key", ["frozen_space_v1", "dimension_screening"])
def test_pins_match(key):
    inherits = _load(CONFIG)["inherits"]
    assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"]


def test_only_the_two_screened_axes_differ_from_v1():
    v2, v1 = _space(), _space(V1)
    assert set(v2) - set(v1) == {"output_dims"}
    assert {axis for axis in v1 if v1[axis] != v2.get(axis)} == {"primary_dims"}
    assert v2["output_dims"] == [8, 16, 32]  # the three values S1 measured, no interpolation
    assert v2["primary_dims"] == list(range(4, 12))
    assert set(v1["primary_dims"]) <= set(v2["primary_dims"])  # the v1 locks stay reachable


def test_output_dim_is_the_last_axis_and_the_space_round_trips():
    space = _built()
    assert space.axes[-1] == "output_dim"
    assert space.dimensions == len(CapsPromSearchSpace.base_axes) + 1
    for u in ([0.0] * 11, [0.5] * 11, [0.999] * 11):
        config = space.decode(u)
        assert config["output_dim"] in _space()["output_dims"]
        assert config["primary_dim"] in _space()["primary_dims"]
        check_round_trip(space, config)


def test_the_space_without_the_axis_is_v1_unchanged():
    """`output_dims` empty leaves the dimensions and the decoding of every earlier space alone."""

    assert "output_dim" not in _built(V1).axes
    assert _built(V1).dimensions == len(CapsPromSearchSpace.base_axes)
    assert _built(V1).decode([0.5] * 10) == CapsPromSearchSpace(
        **{k: tuple(v) for k, v in _space(V1).items()}
    ).decode([0.5] * 10)


def test_the_axis_reaches_the_parameter_count():
    space = _built()
    config = space.decode([0.5] * 11)
    small = space.parameter_count({**config, "output_dim": 8})
    assert small < space.parameter_count({**config, "output_dim": 32})


def test_a_non_positive_primary_length_is_refused():
    """The guard the contract asks for: no point of this space may build a model with no capsules."""

    space = _built()
    config = space.decode([0.5] * 11)
    with pytest.raises(ValueError, match="too short"):
        CapsPromConfig(
            sequence_length=15,
            output_capsules=2,
            output_dim=config["output_dim"],
            **{axis: config[axis] for axis in CapsPromSearchSpace.base_axes[:8]},
        )
