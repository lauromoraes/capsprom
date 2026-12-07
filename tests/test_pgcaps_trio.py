"""PGCaps trio pilot runner (R-775, R-791): shift, fold job, decision and diagnostics on toy rows."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom import pgcaps_trio as trio  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "pgcaps_trio_pilot_v1.yaml"


def toy_rows(n: int = 60, seed: int = 0) -> list[tuple[str, int, int]]:
    rng = random.Random(seed)
    return [("".join(rng.choice("ACGT") for _ in range(81)), i % 2, i % 5) for i in range(n)]


def test_shift_moves_content_and_pads_with_n():
    x = torch.zeros(2, 4, 81)
    x[:, 0, 60] = 1.0  # an A at the TSS index
    moved = trio.shift_windows(x, torch.tensor([3, -10]))
    assert moved[0, 0, 63] == 1 and moved[1, 0, 50] == 1 and moved.sum() == 2
    full = torch.ones(1, 4, 81)
    assert trio.shift_windows(full, torch.tensor([10]))[0, :, :10].sum() == 0  # vacated positions are N
    assert torch.equal(trio.shift_windows(full, torch.tensor([0])), full)


def test_contract_hash_is_the_approved_one():
    assert trio.sha256_file(CONTRACT) == trio.CONTRACT_SHA256


def test_a_changed_contract_is_refused(tmp_path):
    changed = tmp_path / "pgcaps_trio_pilot_v1.yaml"
    changed.write_text(CONTRACT.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    with pytest.raises(ValueError, match="approved"):
        trio.load_pilot(changed, ROOT)


@pytest.mark.parametrize("arm", ["PG1", "PG2v5", "PG2v5m"])
def test_fold_job_is_deterministic_and_writes_its_files(tmp_path, arm):
    rows = toy_rows()
    first = trio.train_job(arm, 42, rows, 0, tmp_path / "a", maximum_epochs=2, patience=15)
    second = trio.train_job(arm, 42, rows, 0, tmp_path / "b", maximum_epochs=2, patience=15)
    assert (tmp_path / "a" / "best.pt").exists()
    assert json.loads((tmp_path / "a" / "result.json").read_text(encoding="utf-8"))["best_epoch"] == first["best_epoch"]
    assert first["epochs_completed"] == 2 and first["validation_rows"] == 12 and first["training_rows"] == 48
    for a, b in zip(first["history"], second["history"], strict=True):  # CPU thread sums differ in the last bits
        assert {k: pytest.approx(v, rel=1e-5) for k, v in a.items() if k != "seconds"} == {
            k: v for k, v in b.items() if k != "seconds"
        }
    assert ("training_tss_loss" in first["history"][0]) == (arm != "PG1")


def test_patience_stops_the_job(tmp_path):
    result = trio.train_job("PG1", 42, toy_rows(), 1, tmp_path, maximum_epochs=6, patience=1)
    assert result["epochs_completed"] < 6 or result["best_epoch"] >= 5


def test_diagnostics_read_tss_geometry_and_shift_test():
    torch.manual_seed(0)
    model = trio.build_model("PG2v5")
    model.train()
    model(torch.zeros(4, 4, 81))  # fills the C4 running mean, as training would
    rows = [(s, y) for s, y, _ in toy_rows(20)]
    out = trio.pgcaps_job_diagnostics(model, rows)
    assert set(out["shift_test"]) == {"-10", "-5", "5", "10"}
    for key in ("validation_mcc", "tss", "validation_bce", "validation_tss_loss", "delta", "sigma", "class_saturation"):
        assert key in out
    assert "tss" in out["shift_test"]["5"]
    reference = trio.pgcaps_job_diagnostics(trio.build_model("PG1"), rows)
    assert "tss" not in reference and set(reference["shift_test"]) == {"-10", "-5", "5", "10"}


def _plan(scores: dict[str, float], collapse: tuple[str, str] | None = None) -> dict:
    datasets = [*trio.READ_DATASETS, "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1"]
    units = []
    for dataset in datasets:
        for arm in ("W0", *trio.ARMS):
            for seed in trio.SEEDS:
                value = 0.6 + scores.get(arm, 0.0)
                jobs = {f"fold{k}": {"status": "completed", "best_validation_mcc": value} for k in range(5)}
                if collapse == (arm, dataset) and seed == 42:
                    jobs["fold0"]["best_validation_mcc"] = 0.0
                units.append({"key": f"{dataset}--{arm}--s{seed}", "dataset_id": dataset, "arm": arm,
                              "seed": seed, "jobs": jobs})  # fmt: skip
    return {"datasets": [{"dataset_id": d} for d in datasets], "units": units}


CONFIG = {"decision": {"delta_mcc": 0.01}}


def test_labels_follow_the_contract():
    result = trio.decide(_plan({"PG2v5": 0.02, "PG2pv5": -0.005, "PG1": 0.0, "PG2v5m": -0.05}), CONFIG)
    assert result["labels"]["PG2v5_vs_W0"] == "beats the lock"
    assert result["labels"]["PG2pv5_vs_W0"] == "reaches the lock"
    assert result["labels"]["PG2v5m_vs_W0"] == "below the lock"
    assert result["labels"]["pose_agreement_adds"] == "beats the lock"
    assert result["supports_next_stage"] is True
    assert trio.label({"a": -0.01, "b": 0.0}, 0.01) == "reaches the lock"  # a bound within 1e-12 reaches it


def test_collapse_guard_counts_every_dataset():
    putida = "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1"
    result = trio.decide(_plan({"PG2v5": 0.05, "PG2pv5": 0.05}, collapse=("PG2v5", putida)), CONFIG)
    assert result["labels"]["PG2v5_vs_W0"] == "below the lock"
    assert result["labels"]["PG2pv5_vs_W0"] == "beats the lock"
    assert result["collapses"]["PG2v5"][putida] == 1


def test_training_needs_a_release(tmp_path):
    pilot = trio.PilotQ(CONTRACT, trio.CONTRACT_SHA256, {}, {}, tmp_path)
    with pytest.raises(ValueError, match="no release"):
        trio.gate(pilot, None)
