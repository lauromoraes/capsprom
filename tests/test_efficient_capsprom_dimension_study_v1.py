"""Contract of the capsule-dimension search of S2g (T0): pins and parity with the Efficient study (R-629, R-642)."""

from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file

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
