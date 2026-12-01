"""MCC-0 inventory (R-436) on a synthetic plan."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("inventory_mcc0_fits", ROOT / "scripts/inventory_mcc0_fits.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


def test_finds_collapsed_folds_with_their_unit():
    plan = {"units": [
        {"key": "d--R0--s42", "dataset_id": "d", "arm": "R0", "seed": 42,
         "jobs": {"fold0": {"best_validation_mcc": 0.8}, "fold1": {"best_validation_mcc": 0.0, "best_epoch": 3}}},
        {"key": "d--R3--s43", "arm": "R3", "jobs": {"fold0": {"best_validation_mcc": 0.01}}},
    ], "flag": {"best_validation_mcc": True}}  # fmt: skip
    total, hits = inventory.collapsed_fits(plan, 0.05)
    assert total == 3
    assert [(h["key"], h["path"]) for h in hits] == [
        ("d--R0--s42", "/units[0]/jobs/fold1"), ("d--R3--s43", "/units[1]/jobs/fold0")]  # fmt: skip
    assert hits[0]["seed"] == 42 and hits[0]["best_epoch"] == 3
