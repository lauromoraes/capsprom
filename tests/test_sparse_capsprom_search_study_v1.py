"""Contract of content-pooling stage 3, the search study of SparseCapsProm (T3): pins and parity with the T0 dimension search (R-694)."""

from pathlib import Path

import pytest
import torch
import yaml

from capsprom.data.loading import sha256_file
from capsprom.efficient_local import load_efficient_study
from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.capsprom_efficient import build_efficient
from capsprom.search_spaces import check_round_trip

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "configs" / "sparse_capsprom_search_study_v1.yaml"
TEMPLATE = ROOT / "configs" / "efficient_capsprom_dimension_study_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_inherited_files_match_their_pins() -> None:
    inherits = _load(STUDY)["inherits"]
    for key, path in inherits.items():
        if not key.endswith("_sha256"):
            assert sha256_file(ROOT / path) == inherits[f"{key}_sha256"], key


def test_only_the_model_and_the_output_dims_differ_from_the_t0_search() -> None:
    study, template = _load(STUDY), _load(TEMPLATE)
    for key in template["search"]:
        if key not in ("space", "space_note", "core"):
            assert study["search"][key] == template["search"][key], key
    for block in ("training", "data"):
        for key in template[block]:
            if key != "regulondb_limit":
                assert study[block][key] == template[block][key], (block, key)
    assert study["lock"]["rule"].startswith("rule B of M-17")
    assert (template["model"]["name"], study["model"]["name"]) == ("capsprom_effcaps_pool_gain", "sparsecapsprom")
    space, old = study["search"]["space"], template["search"]["space"]
    assert set(space) == set(old)
    assert {key for key in old if space[key] != old[key]} == {"output_dims"}
    assert space["output_dims"] == [16, 32]


def test_the_approval_opens_no_execution() -> None:
    study = _load(STUDY)
    assert study["study"]["status"] == "design_approved_execution_blocked" and study["study"]["approval_log"] == "R-695"
    assert set(study["study"]["owner_decisions"]) == {"D1", "D2", "D3", "D4", "D5"}
    assert study["execution_gates"] == {"owner_study_approval": True, "search_enabled": False,
                                        "test_evaluation_enabled": False}
    assert study["execution"]["output_root"] == f"outputs/{STUDY.stem}"


LARGEST_N = {1: 0.0, 2: 1.0, 4: 0.0, 5: 0.0}  # smallest kernels, stride 1, most channels


@pytest.mark.parametrize(("u_in", "u_out"), [(0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 1.0)])
def test_the_t3_corners_build_count_as_built_and_score_finite(u_in: float, u_out: float) -> None:
    space = load_efficient_study(STUDY, ROOT).space()
    assert space.model_name == "sparsecapsprom" and space.axes[-1] == "output_dim"
    point = [1.0] * space.dimensions
    for index, value in {**LARGEST_N, 3: u_in, space.dimensions - 1: u_out}.items():
        point[index] = value
    config = space.decode(point)
    assert (config["primary_dim"], config["output_dim"]) == ((4, 16)[int(u_in)], (16, 32)[int(u_out)])
    check_round_trip(space, config)
    capsule = CapsPromConfig(output_capsules=2, output_dim=config["output_dim"], decoder_mode="disabled",
                             **{axis: config[axis] for axis in space.base_axes[:8]})
    model = build_efficient(space.model_name, capsule)
    assert space.parameter_count(config) == sum(p.numel() for p in model.parameters() if p.requires_grad)
    with torch.no_grad():
        scores = model(torch.nn.functional.one_hot(torch.randint(0, 4, (2, 81)), 4).float()).scores
    assert scores.shape == (2, 2) and torch.isfinite(scores).all()


@pytest.mark.parametrize(("version", "host"), [("v1", "bioserver03"), ("v2", "homegpu01")])
def test_the_search_release_targets_the_study_and_opens_only_the_search(version: str, host: str) -> None:
    import hashlib

    from capsprom.recon_global import check_release

    path = ROOT / "configs" / f"sparse_capsprom_search_study_v1_search_release_{version}.yaml"
    release, study = _load(path), _load(STUDY)
    digest = hashlib.sha256(STUDY.read_bytes()).hexdigest()

    assert release["scope"]["study_contract_sha256"] == digest
    for key in ("frozen_space", "training_contract", "materialization_record"):
        assert release["scope"][f"{key}_sha256"] == study["inherits"][f"{key}_sha256"], key
    assert release["scope"]["host"].startswith(host)
    assert f"release_{version}.yaml" in release["operations"]["command"]
    assert set(release["execution_gates"]) == {"search_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_release(path, "study_contract_sha256", digest, "search_enabled") ==             hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["search_enabled"] is False
        with pytest.raises(ValueError, match="does not open search_enabled"):
            check_release(path, "study_contract_sha256", digest, "search_enabled")
