import dataclasses
import hashlib
import json
from pathlib import Path

import yaml

from capsprom.modeling_pilot_q import lock_capsule
from capsprom.models.capsprom_efficient import efficient_parameter_count

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "modeling_pilot_y_v1.yaml"
BASES = {"T0": "capsprom_effcaps_pool_gain", "T3": "sparsecapsprom"}


def _contract() -> dict:
    return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))


def _locks(config: dict) -> dict:
    return json.loads((ROOT / config["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))["datasets"]


def test_pins_match_the_files() -> None:
    inputs = _contract()["inputs"]
    for key, path in inputs.items():
        if key.endswith("_sha256") or key == "partitions":
            continue
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == inputs[f"{key}_sha256"], key


def test_grid_fits_and_anchor_match_pilot_t() -> None:
    config = _contract()
    design = config["design"]
    pilot_t = yaml.safe_load((ROOT / config["inputs"]["anchor_contract"]).read_text(encoding="utf-8"))["design"]
    grid = design["grid"]

    assert {base: spec["model_name"] for base, spec in design["bases"].items()} == BASES
    cells = len(grid["primary_dim"]) * len(grid["output_dim"])
    assert grid["cells_per_base"] == cells == 20
    assert design["new_cells"] == (cells - 1) * len(BASES) * len(design["datasets"]) == 114
    per_cell = len(design["seeds"]) * len(design["folds"])
    assert design["fits"] == design["new_cells"] * per_cell == 1710
    assert design["reused_fits"] == len(BASES) * len(design["datasets"]) * per_cell == 90
    assert design["seeds"] == pilot_t["seeds"] and design["folds"] == pilot_t["folds"]
    strip = ("lock_primary_dim", "lock_output_dim")
    assert [{k: v for k, v in d.items() if k not in strip} for d in design["datasets"]] == pilot_t["datasets"]

    locks = _locks(config)
    for entry in design["datasets"]:
        capsule = lock_capsule(locks[entry["dataset_id"]]["config"])
        assert entry["lock_primary_dim"] == capsule.primary_dim in grid["primary_dim"]
        assert entry["lock_output_dim"] == capsule.output_dim == 16 in grid["output_dim"]


def test_parameter_counts_equal_the_models_on_the_grid() -> None:
    config = _contract()
    grid = config["design"]["grid"]
    locks = _locks(config)
    for dataset, by_base in config["parameter_counts"].items():
        capsule = lock_capsule(locks[dataset]["config"])
        for base, rows in by_base.items():
            assert list(rows) == grid["primary_dim"], (dataset, base)
            for d_in, counts in rows.items():
                expected = [efficient_parameter_count(BASES[base], dataclasses.replace(capsule, primary_dim=d_in,
                                                                                        output_dim=d_out))
                            for d_out in grid["output_dim"]]  # fmt: skip
                assert counts == expected, (dataset, base, d_in)
        anchor = by_base["T0"][capsule.primary_dim][grid["output_dim"].index(16)]
        assert anchor == efficient_parameter_count(BASES["T0"], capsule), dataset


def test_approved_with_training_and_test_closed() -> None:
    config = _contract()
    assert config["contract"]["status"] == "design_approved_execution_blocked"
    assert config["contract"]["confirmatory_use_enabled"] is False
    gates = config["execution_gates"]
    assert gates["owner_design_approval"] is True and gates["owner_contract_approval"] is True
    assert gates["training_enabled"] is False and gates["test_evaluation_enabled"] is False
