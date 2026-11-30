"""TPE cost readout of the local G3 study (R-335) on a synthetic ledger."""

import importlib.util
from pathlib import Path

import pytest

from capsprom.recon_global import config_key

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("analyze_g3_tpe_cost", ROOT / "scripts/analyze_g3_tpe_cost.py")
tpe_cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tpe_cost)


def _ledger():
    # trials 0-1 are start-up; trial 2 is TPE and pruned after two folds; trial 3 is the best
    rows = [(0, 0.80, 100), (1, 0.79, 50), (2, None, 80), (3, 0.82, 200)]
    trials = []
    for number, value, parameters in rows:
        folds = 2 if value is None else 5
        trials.append({"number": number, "state": "pruned" if value is None else "completed", "value": value,
                       "parameters": parameters, "config": {"trial": number},
                       "fold_scores": {"d": {str(k): 0.8 for k in range(folds)}}})  # fmt: skip
    return {"trials": trials}


def test_times_locks_and_pruning_saving():
    ledger = _ledger()
    seconds = {f"{config_key(t['config'])}/d/fold-{k}": 10.0 for t in ledger["trials"] for k in range(5)}
    seconds[f"{config_key({'trial': 3})}/d/fold-4"] = 99999.0  # interrupted run: imputed with the mean
    del seconds[f"{config_key({'trial': 0})}/d/fold-0"]  # missing run: imputed too
    study = tpe_cost.analyze_study(ledger, "d", seconds, startup=2, folds=5, trials_k=4, cap=3600)
    assert study["fits"] == 17 and study["imputed_fits"] == 2
    assert study["search_seconds"] == pytest.approx(170.0)
    assert study["startup_seconds"] == pytest.approx(100.0)
    assert study["pruning_saved_seconds"] == pytest.approx(30.0)
    # rule B: trials 1 and 0 lie within 0.01 of the best 0.80 among the start-up; trial 1 is smaller
    assert study["random_lock"]["trial"] == 1
    # full study: best 0.82; only trial 3 within 0.01
    assert study["lock"]["trial"] == 3 and study["seconds_until_lock"] == pytest.approx(170.0)
    assert study["median_completed_value"] == {"startup": pytest.approx(0.795), "tpe": 0.82}
    summary = tpe_cost.summarize({"d": study}, {"d": 3600.0}, startup_trials=2)
    assert summary["gpu_hours"]["no_search_stage3_only"] == 1.0
    assert summary["same_lock"] == 0 and summary["lock_in_startup"] == 0
    assert summary["lock_value_gain_tpe_minus_startup"]["above_delta"] == ["d"]
