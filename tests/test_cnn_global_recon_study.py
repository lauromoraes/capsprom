import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig

ROOT = Path(__file__).resolve().parents[1]
STUDY = "configs/cnn_global_recon_study_v1.yaml"


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def _parameters(layers: list[list[int]], dense: int, length: int = 81) -> int:
    """Trainable parameters of a stacked CNN with per-layer stride (filters, kernel, pool, stride)."""
    channels, positions, total = 4, length, 0
    for filters, kernel, pool, stride in layers:
        total += channels * kernel * filters + filters
        positions = (positions - kernel) // stride + 1
        if pool:
            positions //= pool
        channels = filters
    return total + channels * positions * dense + dense + dense * 2 + 2


def test_study_pins_its_inputs_and_keeps_every_gate_closed() -> None:
    study = _load(STUDY)
    inherits = study["inherits"]
    for key in ("e15_study", "training_contract"):
        assert _sha(inherits[key]) == inherits[f"{key}_sha256"]
    assert (study["study"]["status"], study["study"]["approval_log"]) == ("design_approved_execution_blocked", "R-264")
    gates = dict(study["execution_gates"])
    assert gates.pop("owner_study_approval") is True
    assert gates and not any(gates.values())
    e15 = _load(inherits["e15_study"])
    assert study["stage_2_search"]["trials_k"] == e15["stage_2_search"]["trials_k"]
    assert study["stage_1_screening"]["planned_fits"] == e15["stage_1_screening"]["planned_fits"]


@pytest.mark.parametrize("trial", _load(STUDY)["starting_trials"]["trials"][:4], ids=lambda t: t["id"])
def test_starting_trials_lie_inside_the_space(trial: dict) -> None:
    space = _load(STUDY)["space"]
    per_layer = space["per_layer"]
    assert len(trial["layers"]) in space["layers"]
    for filters, kernel, pool, stride in trial["layers"]:
        assert 32 <= filters <= 512 and kernel % 2 == 1 and 5 <= kernel <= 21
        assert pool in per_layer["pool"] and stride in per_layer["stride"]
    assert 16 <= trial["dense_units"] <= 256 and trial["batch_size"] in space["batch_size"]
    assert 1e-5 <= trial["learning_rate"] <= 1e-3


def test_parameter_formula_matches_the_layered_class_at_stride_one() -> None:
    for trial in _load(STUDY)["starting_trials"]["trials"][:3]:
        config = CnnPromLayeredConfig(layers=tuple(tuple(layer[:3]) for layer in trial["layers"]), dense_units=trial["dense_units"])
        expected = sum(p.numel() for p in CnnPromLayered(config).parameters())
        assert _parameters(trial["layers"], trial["dense_units"]) == expected


def test_matched_reference_is_within_five_percent_of_the_reference_capsprom() -> None:
    matched = _load(STUDY)["starting_trials"]["trials"][3]
    assert matched["id"] == "matched_reference"
    count = _parameters(matched["layers"], matched["dense_units"])
    assert count == 869_986
    assert abs(count - 869_888) / 869_888 <= 0.05
    assert all(abs(_parameters(matched["layers"], d) - 869_888) >= abs(count - 869_888) for d in range(16, 257))
