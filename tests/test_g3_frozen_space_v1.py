import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.search_spaces import CapsPromSearchSpace

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_frozen_space_v1.yaml"
AXIS_FIELD = {
    "convolution_filters": "convolution_filters", "convolution_kernel": "convolution_kernels",
    "primary_channels": "primary_channels", "primary_dim": "primary_dims",
    "primary_kernel": "primary_kernels", "primary_stride": "primary_strides",
    "routing_iterations": "routing_iterations", "routing_gradient_mode": "routing_gradient_modes",
    "learning_rate": "learning_rate", "batch_size": "batch_sizes",
}  # fmt: skip
CONTINUOUS = {"convolution_filters", "primary_channels", "learning_rate"}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _inside(space: dict, point: dict) -> bool:
    for axis, field in AXIS_FIELD.items():
        allowed = space[field]
        if axis in CONTINUOUS:
            if not allowed[0] <= point[axis] <= allowed[1]:
                return False
        elif point[axis] not in allowed:
            return False
    return True


def _space() -> dict:
    return _load(CONFIG)["frozen_space"]


@pytest.mark.parametrize("key", ["screening_v1", "screening_v2", "screening_v3", "reference_configuration"])
def test_pins_match(key):
    inherits = _load(CONFIG)["inherits"]
    assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"]


def test_space_builds_and_decodes_inside_itself():
    space = CapsPromSearchSpace(**{k: tuple(v) for k, v in _space().items()})
    for u in ([0.0] * 10, [0.5] * 10, [0.999] * 10):
        assert _inside(_space(), space.decode(u))


def test_space_is_spanned_by_the_rule_a_set_and_the_admitted_stride():
    v3 = {p["id"]: p for p in _load(ROOT / "configs/capsprom_g3_screening_v3.yaml")["configurations"]}
    members = [v3[p] for p in ("s20", "s35", "s47")]
    for axis, field in AXIS_FIELD.items():
        values = sorted({p[axis] for p in members})
        allowed = _space()[field]
        if axis in CONTINUOUS:
            assert allowed == [values[0], values[-1]]
        elif axis == "primary_stride":
            assert allowed == [1, 2]
        elif isinstance(values[0], str) or axis in {"routing_iterations", "batch_size"}:
            assert allowed == values
        else:  # odd kernels and integer dims span the closed range
            step = 2 if "kernel" in axis else 1
            assert allowed == list(range(values[0], values[-1] + 1, step))
    for point_id, point in v3.items():
        assert _inside(_space(), point) == (not point_id.endswith("stride3"))


def test_fixed_axes_equal_the_screening_and_reference_lies_outside_by_learning_rate():
    config = _load(CONFIG)
    screening = _load(ROOT / "configs/capsprom_g3_screening_v3.yaml")
    assert config["fixed_axes"] == screening["sample"]["fixed_axes"]
    reference = _load(ROOT / config["inherits"]["reference_configuration"])
    flat = {**reference["model"]["architecture"], **reference["training"]}
    point = {axis: flat[axis] for axis in AXIS_FIELD}
    assert not _inside(_space(), point)
    assert _inside(_space(), point | {"learning_rate": _space()["learning_rate"][0]})
