"""Draft contract of the dynamic-routing capsule-dimension pilot: pins, data, grid, fit count, gates (R-699)."""

import json
import re
from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "configs" / "capsprom_dynamic_dimension_pilot_v1.yaml"
RECORD = ROOT / "manifests" / "provenance" / "prokaryotic_orig_common_training_v2_materialization" / "materialization.json"


def _pilot() -> dict:
    return yaml.safe_load(PILOT.read_text(encoding="utf-8"))


def _drafted_on(text: str) -> str:
    """The drafting date of a contract, whatever its top-level key; a file without one counts as earlier."""

    match = re.search(r"^\s*drafted_on: '(\d{4}-\d{2}-\d{2})'", text, re.MULTILINE)
    return match.group(1) if match else "0000-00-00"


def test_inherited_files_match_their_pins() -> None:
    inherits = _pilot()["inherits"]
    for key, path in inherits.items():
        if not key.endswith("_sha256"):
            assert sha256_file(ROOT / path) == inherits[f"{key}_sha256"], key


def test_the_new_datasets_were_never_in_a_pilot_and_the_data_block_matches_the_records() -> None:
    pilot = _pilot()
    data, datasets = pilot["data"], pilot["data"]["trio"] + pilot["data"]["new"]
    others = [p for p in (ROOT / "configs").glob("*pilot*.yaml") if not p.name.startswith(PILOT.stem)]  # own releases
    # The claim is about forking paths: no pilot designed before this one had used the three new
    # datasets, so they carry its out-of-sample reading. A pilot drafted later cannot have shaped
    # this design, and the positional-feature pilot (PF, stage 2, 2026-12-15) lists all 36
    # datasets and selects nothing here (owner, 2026-12-15). Its contract is pinned by an
    # authorized release and is not edited.
    drafted = _drafted_on(PILOT.read_text(encoding="utf-8"))
    texts = [p.read_text(encoding="utf-8") for p in others]
    assert not any(d in text for d in data["new"] for text in texts if _drafted_on(text) <= drafted)
    locks = json.loads((ROOT / pilot["inherits"]["g3_lock_record"]).read_text(encoding="utf-8"))["datasets"]
    materialized = json.loads(RECORD.read_text(encoding="utf-8"))["datasets"]
    for dataset in datasets:
        lock = locks[dataset]
        assert data["g3_locks"][dataset] == {"primary_dim": lock["config"]["primary_dim"],
                                             "routing_iterations": lock["config"]["routing_iterations"],
                                             "parameters": lock["parameters"]}, dataset
        assert data["training_rows"][dataset] == materialized[dataset]["train"]["rows"], dataset


def test_the_fit_counts_follow_from_the_grid() -> None:
    pilot = _pilot()
    design, locks = pilot["design"], pilot["data"]["g3_locks"]
    main, sub = design["main_grid"], design["mechanistic_subgrid"]
    per_unit = len(design["seeds"]) * len(pilot["data"]["inner_folds"])
    cells = sum(len(main["primary_dims"]) * len(main["output_dims"])
                + (locks[d]["primary_dim"] not in main["primary_dims"]) for d in locks)
    conditions = len(sub["cells"]) * len(sub["vote_scaling"]) * len(sub["routing_iterations"])
    shared = sum(len(sub["cells"]) * (locks[d]["routing_iterations"] in sub["routing_iterations"])
                 for d in pilot["data"]["trio"])
    assert design["fits"] == {"main_grid": cells * per_unit,
                              "mechanistic_subgrid": (conditions * 3 - shared) * per_unit,
                              "total": (cells + conditions * 3 - shared) * per_unit}


def test_the_approval_opens_no_training() -> None:
    pilot = _pilot()
    assert pilot["pilot"]["status"] == "draft_design_approved_execution_blocked"
    assert pilot["data"]["test_partitions_read"] is False
    assert pilot["execution_gates"] == {"owner_pilot_approval": True, "training_enabled": False,
                                        "test_evaluation_enabled": False}
