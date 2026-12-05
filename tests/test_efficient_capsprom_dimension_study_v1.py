"""Contract of the capsule-dimension search of S2g (T0): pins and parity with the Efficient study (R-629, R-642)."""

from pathlib import Path

import pytest
import torch
import yaml

from capsprom.canonical_neural import _canonical_training_config
from capsprom.data.loading import sha256_file
from capsprom.efficient_local import load_efficient_study
from capsprom.g3_local import boundary_axes
from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.capsprom_efficient import build_efficient
from capsprom.recon_global import RUNNER_CONTRACT_VERSION, model_contract
from capsprom.search_spaces import CapsPromSearchSpace, check_round_trip

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "configs" / "efficient_capsprom_dimension_study_v1.yaml"
EFFICIENT = ROOT / "configs" / "efficient_capsprom_local_study_v1.yaml"
PILOT_Y = ROOT / "configs" / "modeling_pilot_y_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_inherited_files_match_their_pins() -> None:
    inherits = _load(STUDY)["inherits"]
    for key, path in inherits.items():
        if not key.endswith("_sha256"):
            assert sha256_file(ROOT / path) == inherits[f"{key}_sha256"], key


def test_everything_but_the_two_dimension_axes_equals_the_efficient_study() -> None:
    study, efficient = _load(STUDY), _load(EFFICIENT)
    for key in efficient["search"]:
        if key not in ("space", "space_note", "core"):
            assert study["search"][key] == efficient["search"][key], key
    for block in ("training", "data"):
        for key in efficient[block]:
            if key != "regulondb_limit":
                assert study[block][key] == efficient[block][key], (block, key)
    assert study["model"]["name"] == efficient["model"]["name"]
    assert study["lock"]["rule"].startswith("rule B of M-17")

    space, old = study["search"]["space"], efficient["search"]["space"]
    assert set(space) - set(old) == {"output_dims"} and set(old) <= set(space)
    assert {key for key in old if space[key] != old[key]} == {"primary_dims"}
    assert space["primary_dims"] == list(range(4, 17)) and set(old["primary_dims"]) < set(space["primary_dims"])


def test_the_dimension_ranges_cover_the_pilot_y_grid() -> None:
    space, grid = _load(STUDY)["search"]["space"], _load(PILOT_Y)["parameter_counts"]
    cells = next(iter(grid.values()))["T0"]
    assert set(cells) <= set(space["primary_dims"])
    assert space["output_dims"] == [4, 8, 16, 32]


def test_the_approval_opens_no_execution() -> None:
    study = _load(STUDY)
    assert study["study"]["status"] == "design_approved_execution_blocked"
    assert study["study"]["approval_log"] == "R-642"
    assert study["execution_gates"] == {"owner_study_approval": True, "search_enabled": False,
                                        "test_evaluation_enabled": False}
    assert study["execution"]["output_root"] == f"outputs/{STUDY.stem}"


# The output_dims axis (R-642): decoding, counts at the corners, the fit, and the loader guard.

LARGEST_N = {1: 0.0, 2: 1.0, 4: 0.0, 5: 0.0}  # smallest kernels, stride 1, most channels


@pytest.mark.parametrize(("u_in", "u_out"), [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 1.0)])
def test_the_corners_build_count_as_built_and_score_finite(u_in: float, u_out: float) -> None:
    space = load_efficient_study(STUDY, ROOT).space()
    assert space.axes[-1] == "output_dim" and space.dimensions == 11
    point = [1.0] * space.dimensions
    for index, value in {**LARGEST_N, 3: u_in, space.dimensions - 1: u_out}.items():
        point[index] = value
    config = space.decode(point)
    assert (config["primary_dim"], config["output_dim"]) == ((4, 16)[int(u_in)], (4, 32)[int(u_out)])
    check_round_trip(space, config)
    capsule = CapsPromConfig(output_capsules=2, output_dim=config["output_dim"], decoder_mode="disabled",
                             **{axis: config[axis] for axis in space.base_axes[:8]})
    model = build_efficient(space.model_name, capsule)
    assert space.parameter_count(config) == sum(p.numel() for p in model.parameters() if p.requires_grad)
    with torch.no_grad():
        scores = model(torch.nn.functional.one_hot(torch.randint(0, 4, (2, 81)), 4).float()).scores
    assert scores.shape == (2, 2) and torch.isfinite(scores).all()


def test_the_efficient_study_v1_space_decodes_as_before() -> None:
    space = load_efficient_study(EFFICIENT, ROOT).space()
    base = CapsPromSearchSpace(**{name: tuple(value) for name, value in _load(EFFICIENT)["search"]["space"].items()})
    assert space.axes == base.axes and space.output_dims == ()
    for u in (0.0, 0.3, 0.7, 1.0):
        assert space.decode([u] * space.dimensions) == base.decode([u] * base.dimensions)


def test_the_fit_builds_the_trial_output_dim(tmp_path: Path) -> None:
    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu", "maximum_epochs": 50,
                "patience": 15}
    space = load_efficient_study(STUDY, ROOT).space()
    config = space.decode([0.0] * space.dimensions)
    built = _canonical_training_config(model_contract("capsprom", config, training), 42, tmp_path)
    assert built.capsule.output_dim == 4 == config["output_dim"]
    fixed = {key: value for key, value in config.items() if key != "output_dim"}
    assert _canonical_training_config(model_contract("capsprom", fixed, training), 42, tmp_path).capsule.output_dim == 16


def test_the_lock_record_flags_an_output_dim_boundary() -> None:
    frozen = _load(STUDY)["search"]["space"]
    config = load_efficient_study(STUDY, ROOT).space().decode([0.5] * 11)
    assert "output_dim" not in boundary_axes({**config, "output_dim": 16}, frozen)
    assert "output_dim" in boundary_axes({**config, "output_dim": 32}, frozen)


def test_the_loader_refuses_the_axis_without_a_declared_break(tmp_path: Path) -> None:
    contract = _load(STUDY)
    del contract["study"]["axis_parity"]
    path = tmp_path / STUDY.name
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="axis_parity"):
        load_efficient_study(path, ROOT)


def test_the_search_release_targets_the_study_and_opens_only_the_search() -> None:
    import hashlib

    from capsprom.recon_global import check_release

    path = ROOT / "configs" / "efficient_capsprom_dimension_study_v1_search_release_v1.yaml"
    release, study = _load(path), _load(STUDY)
    digest = hashlib.sha256(STUDY.read_bytes()).hexdigest()

    assert release["scope"]["study_contract_sha256"] == digest
    for key in ("frozen_space", "training_contract", "materialization_record"):
        assert release["scope"][f"{key}_sha256"] == study["inherits"][f"{key}_sha256"], key
    assert release["scope"]["host"].startswith(study["execution"]["host"])
    assert set(release["execution_gates"]) == {"search_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_release(path, "study_contract_sha256", digest, "search_enabled") == \
            hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["search_enabled"] is False
        with pytest.raises(ValueError, match="does not open search_enabled"):
            check_release(path, "study_contract_sha256", digest, "search_enabled")
