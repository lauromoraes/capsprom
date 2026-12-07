"""The F3 counterfactual (R-749, design approved): pins, the 16 collapsed residual v2 fits, closed gates."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/capsprom_f3_counterfactual_v1.yaml").read_text(encoding="utf-8"))
SNAPSHOT = ROOT / "outputs/remote_snapshots/capsprom_global_recon_residual_pilot_v2/outputs/capsprom_global_recon_residual_pilot_v2"
FITS = CONTRACT["design"]["fits"]


def test_pins():
    inputs = CONTRACT["inputs"]
    for name, value in inputs.items():
        path = ROOT / str(inputs.get(name.removesuffix("_sha256"), ""))
        if name.endswith("_sha256") and path.is_file():
            assert hashlib.sha256(path.read_bytes()).hexdigest() == value, name


def test_the_fits_and_the_epoch_budget():
    assert len(FITS) == 16 and len({(f["seed"], f["arm"], f["dataset"]) for f in FITS}) == 16
    assert all(f["best_validation_mcc"] < CONTRACT["readout"]["collapse_mcc"] for f in FITS)
    assert all(f["epochs_run"] - f["best_epoch"] == 15 for f in FITS)  # every one stopped by patience
    assert sum(50 - f["epochs_run"] for f in FITS) == 394
    assert CONTRACT["design"]["planned_epochs"].startswith("at most 394 ")


@pytest.mark.skipif(not SNAPSHOT.is_dir(), reason="the returned residual v2 snapshot is not on this machine")
def test_the_fits_are_exactly_the_returned_collapses():
    returned = {}
    for path in SNAPSHOT.glob("seed-*/*/jobs/*/*/fold-0/state.json"):
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["best_validation_mcc"] < 0.05:
            seed, arm = path.parts[-7].removeprefix("seed-"), path.parts[-6]
            dataset = path.parts[-3].split(".")[0].removeprefix("cdbprom-prokaryotic-")
            returned[(int(seed), arm, dataset)] = (hashlib.sha256(path.read_bytes()).hexdigest(), state)
    assert set(returned) == {(f["seed"], f["arm"], f["dataset"]) for f in FITS}
    for fit in FITS:
        digest, state = returned[(fit["seed"], fit["arm"], fit["dataset"])]
        assert digest == fit["state_sha256"]
        assert (state["epochs_completed"], state["best_epoch"]) == (fit["epochs_run"], fit["best_epoch"])


def test_approved_with_training_and_test_closed():
    assert CONTRACT["contract"]["status"] == "design_approved_execution_blocked"
    gates = CONTRACT["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]
    assert CONTRACT["design"]["test_partitions_read"] is False
