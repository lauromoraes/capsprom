"""PGCaps shift control (configs/pgcaps_shift_control_v1.yaml; R-917 to R-919)."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom import pgcaps_shift_control as sc  # noqa: E402
from capsprom.canonical_neural import _canonical_training_config  # noqa: E402
from capsprom.modeling_pilot_q import fit_config  # noqa: E402
from capsprom.modeling_pilot_w import adjust_for, load_pilot as load_pilot_w  # noqa: E402
from capsprom.recon_global import model_contract  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "pgcaps_shift_control_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
PUTIDA = "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1"


def test_contract_hash_is_the_approved_one():
    assert sc.sha256_file(CONTRACT) == sc.CONTRACT_SHA256


def test_a_changed_contract_is_refused(tmp_path):
    changed = tmp_path / "pgcaps_shift_control_v1.yaml"
    changed.write_text(CONTRACT.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    with pytest.raises(ValueError, match="approved"):
        sc.load_pilot(changed, ROOT)


def test_w0s_is_w0_with_the_training_shift(tmp_path):
    pilot_w = load_pilot_w(ROOT / "configs" / "modeling_pilot_w_v1.yaml", ROOT)
    for lock in pilot_w.locks.values():
        base = _canonical_training_config(model_contract("capsprom", fit_config(lock, "W0s", 42), RULES), 42, tmp_path)
        w0, w0s = adjust_for("W0", 2.0)(base), sc.adjust_w0s(2.0)(base)
        assert w0s.shift_augmentation == 10 and w0.shift_augmentation == 0
        assert (w0s.model_name, w0s.learning_rate, w0s.capsule) == (w0.model_name, w0.learning_rate, w0.capsule)


def test_only_w0s_is_trained(tmp_path):
    with pytest.raises(ValueError, match="only W0s"):
        sc.make_w0s_fit(None, ROOT, {}, {"arm": "W0"}, tmp_path)


def test_training_needs_a_release(tmp_path):
    pilot = sc.PilotQ(CONTRACT, sc.CONTRACT_SHA256, {}, {}, tmp_path)
    with pytest.raises(ValueError, match="no release"):
        sc.gate(pilot, None)


def test_pgcaps_diagnostics_take_the_widened_shifts():
    rng = random.Random(0)
    rows = [("".join(rng.choice("ACGT") for _ in range(81)), i % 2) for i in range(12)]
    out = sc.pgcaps_job_diagnostics(sc.build_model("PG1"), rows, shifts=sc.TEST_SHIFTS)
    assert set(out["shift_test"]) == {str(s) for s in sc.TEST_SHIFTS}


def _folds(base: float, inside: float, outside: float) -> dict:
    """Five folds at `base` unshifted, `base + inside` at |s| <= 10 and `base + outside` beyond."""

    shifted = {str(s): {"validation_mcc": base + (inside if abs(s) <= 10 else outside)} for s in sc.TEST_SHIFTS}
    return {str(k): {"validation_mcc": base, "shift_test": shifted} for k in range(5)}


def _inputs(effects: dict[str, tuple[float, float]]):
    datasets = [*sc.READ_DATASETS, PUTIDA]
    diagnostics, units = {}, []
    for dataset in datasets:
        for arm in ("W0", "W0s", *sc.READ_ARMS):
            for seed in sc.SEEDS:
                inside, outside = effects.get(arm, (-0.3, -0.5))
                key = f"{dataset}--{arm}--s{seed}"
                diagnostics[key] = {"dataset_id": dataset, "arm": arm, "seed": seed, "folds": _folds(0.7, inside, outside)}
                if arm in ("W0", "W0s"):
                    value = 0.8 if arm == "W0" else 0.75 - (0.1 if seed == 42 else 0.0)
                    jobs = {f"fold{k}": {"status": "completed", "best_validation_mcc": value} for k in range(5)}
                    units.append({"key": key, "dataset_id": dataset, "arm": arm, "seed": seed, "jobs": jobs})
    return {"datasets": [{"dataset_id": d} for d in datasets], "units": units}, diagnostics


CONFIG = {"decision": {"delta_mcc": 0.02}}


def test_readings_follow_the_contract():
    plan, diagnostics = _inputs({"W0s": (-0.10, -0.40), "PG2v5": (-0.05, -0.40), "PG2pv5": (-0.08, -0.45)})
    result = sc.decide(plan, diagnostics, CONFIG)
    assert result["labels"]["PG2v5_vs_W0s_inside"] == "PGCaps adds robustness"  # +0.05 > 0.02
    assert result["labels"]["PG2v5_vs_W0s_outside"] == "the training shift explains the robustness"
    assert result["labels"]["PG2pv5_vs_W0s_inside"] == "the training shift explains the robustness"  # a bound within 1e-12
    assert result["labels"]["PG2pv5_vs_W0s_outside"] == "the training shift explains the robustness"
    assert result["median_differences"]["PG2v5_vs_W0s_inside"][sc.READ_DATASETS[0]] == pytest.approx(0.05)
    assert result["w0s_minus_w0_unshifted"][PUTIDA] == pytest.approx(-0.05)
    assert result["w0s_collapses"][PUTIDA] == 0


def test_mixed_and_missing_folds():
    plan, diagnostics = _inputs({"W0s": (-0.10, -0.40), "PG2v5": (-0.05, -0.40)})
    for key, entry in diagnostics.items():
        if entry["arm"] == "PG2v5" and entry["dataset_id"] == sc.READ_DATASETS[1]:
            entry["folds"] = _folds(0.7, -0.10, -0.40)
    assert sc.decide(plan, diagnostics, CONFIG)["labels"]["PG2v5_vs_W0s_inside"] == "mixed"
    entry = next(e for e in diagnostics.values() if e["arm"] == "W0s" and e["dataset_id"] == sc.READ_DATASETS[0])
    entry["folds"]["0"] = None  # a missing checkpoint leaves the cell unread
    assert sc.decide(plan, diagnostics, CONFIG)["labels"]["PG2v5_vs_W0s_inside"] is None
