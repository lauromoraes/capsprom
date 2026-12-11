"""Stages of the substitution sensitivity (capsprom.substitution_run) on a fake model and fake data."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from capsprom import substitution_run as sr
from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
MOTIF = "TATAAT"


def _seq(rng, promoter):
    s = list(rng.choice(list("ACGT"), size=81))
    if promoter:
        s[48:54] = MOTIF
    return "".join(s)


def _predict(path, config, seed, sequences):
    return np.array([0.2 + 0.7 * sum(a == b for a, b in zip(s[48:54], MOTIF)) / 6 for s in sequences])


def _fake_run(tmp_path, stage_id, *, stored_shift=0.0, fold_mcc=None):
    rng = np.random.default_rng(0)
    seqs = [_seq(rng, i % 2 == 0) for i in range(20)]
    labels = [1 if i % 2 == 0 else 0 for i in range(20)]
    if fold_mcc is None:  # what the fake model reaches unperturbed
        from sklearn.metrics import matthews_corrcoef

        fold_mcc = float(matthews_corrcoef(labels, (_predict(None, None, None, seqs) > 0.5).astype(int)))
    checkpoint = tmp_path / "best.pt"
    checkpoint.write_text("weights")
    digest = sha256_file(checkpoint)
    stage = SimpleNamespace(
        locks={"d1": {"config": {}}},
        final_plan={"jobs": [{"dataset": "d1", "seed": 13, "fold": k, "stage": "inner_fold", "best_validation_mcc": fold_mcc}
                             for k in range(5)]},  # fmt: skip
        checkpoints=lambda d, s, strategy: [(checkpoint, digest)] * (1 if strategy == "A" else 5),
        panels={"d1": ("panel.csv", "sha")},
        output_dir=tmp_path,
    )
    source = sr.Source(stage, _predict, ("d1",))
    contract = yaml.safe_load((ROOT / sr.CONTRACT).read_text(encoding="utf-8"))
    scope = {"stage": stage_id, "seeds": [13], "datasets": ["d1"], "models": {"tuned_capsprom": []},
             "window_length": 6, "repetitions": 3, "mutagenesis": stage_id == "1b",
             "unperturbed_tolerance": 1e-6, "unperturbed_mcc_tolerance": 0.002}  # fmt: skip
    run = sr.Run(tmp_path, "release", scope, contract, {"tuned_capsprom": [source]}, tmp_path / "out")
    return run, seqs, labels, stored_shift


@pytest.fixture
def patched(monkeypatch):
    def apply(seqs, labels, stored_shift):
        monkeypatch.setattr(sr, "fold_rows", lambda root, contract, d, fold: (seqs, labels, seqs))
        monkeypatch.setattr(sr, "_load", lambda path: {})
        from capsprom import g3_test

        monkeypatch.setattr(g3_test, "read_panel", lambda *a: {"sequence": seqs, "label": labels})
        monkeypatch.setattr(sr, "_stored_scores", lambda source, d, s: _predict(None, None, None, seqs) + stored_shift)
    return apply


def test_stage_1a_scores_the_folds_and_reads_no_test(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1a")
    patched(seqs, labels, shift)
    plan = sr.run_stage(run)
    assert [j["status"] for j in plan["jobs"]] == ["completed"] * 5 and not plan["test_partitions_read"]
    summary = plan["jobs"][0]["summary"]
    assert summary["regional"]["minus_10"] > summary["regional"]["minus_35"] == 0
    readout = sr.repetition_readout(plan, 3, 0.01)
    assert readout["max_monte_carlo_se"] >= 0 and set(readout) == {"repetitions", "max_monte_carlo_se", "limit", "passes"}
    again = sr.run_stage(run)  # resumable: nothing left to do
    assert again["jobs"] == plan["jobs"]


def test_stage_1a_stops_when_the_unperturbed_fold_mcc_differs(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1a", fold_mcc=0.5)
    patched(seqs, labels, shift)
    with pytest.raises(ValueError, match="unperturbed fold MCC"):
        sr.run_stage(run)


def test_stage_1b_checks_stored_scores_and_writes_mutagenesis(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1b")
    patched(seqs, labels, shift)
    plan = sr.run_stage(run)
    assert plan["test_partitions_read"] and plan["jobs"][0]["fold"] == "final"
    arrays = np.load(tmp_path / "out" / "jobs" / "tuned_capsprom" / "d1" / "seed-13-final" / "profile.npz")
    assert arrays["mutagenesis_mean"].shape == (81,) and arrays["mean"].shape == (76, 3)


def test_stage_1b_stops_when_the_unperturbed_pass_differs(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1b", stored_shift=0.01)
    patched(seqs, labels, shift)
    with pytest.raises(ValueError, match="unperturbed pass"):
        sr.run_stage(run)


def test_a_release_with_its_gate_closed_opens_no_stage(tmp_path):
    release = tmp_path / "release.yaml"
    gates = {g: False for g in yaml.safe_load((ROOT / sr.CONTRACT).read_text(encoding="utf-8"))["execution_gates"]}
    release.write_text(yaml.safe_dump({"scope": {"contract_sha256": sha256_file(ROOT / sr.CONTRACT), "stage": "1a"},
                                       "execution_gates": gates}), encoding="utf-8")  # fmt: skip
    with pytest.raises(ValueError, match="does not open stage_1a_enabled"):
        sr.open_stage(ROOT, release, "1a", "cpu")
