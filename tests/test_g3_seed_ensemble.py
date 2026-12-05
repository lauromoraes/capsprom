"""Seed-ensemble readout of the G3 refit inner folds (configs/g3_seed_ensemble_readout_v1.yaml, R-659)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from capsprom import g3_seed_ensemble as ens
from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "g3_seed_ensemble_readout_v1.yaml"
SNAPSHOT = ROOT / "outputs" / "remote_snapshots" / "capsprom_g3_local_final_v2" / "plan_state.json"


def test_contract_pins_and_closed_gates() -> None:
    try:
        readout = ens.load_readout(CONFIG, ROOT, check_plan=False)
    except FileNotFoundError as exc:  # the v2 contract pins git-ignored pilot readouts
        pytest.skip(f"pinned file absent on this host: {exc.filename}")
    assert readout.seeds == readout.stage.seeds
    assert len(readout.stage.study.datasets) == 36
    assert readout.contract["execution_gates"] == {"scoring_enabled": False, "test_evaluation_enabled": False}
    with pytest.raises(ValueError, match="scoring_enabled is closed"):
        ens.check_gate(readout, None)
    if SNAPSHOT.exists():  # the returned copy of the host plan the contract pins
        assert sha256_file(SNAPSHOT) == readout.contract["inputs"]["final_plan_sha256"]


def test_score_fold_blocks_and_identity() -> None:
    labels = np.array([0, 0, 1, 1])
    seeds = list(range(10))
    same = {s: np.array([0.2, 0.4, 0.6, 0.9]) for s in seeds}
    out = ens.score_fold(labels, same, seeds)
    assert set(out["ensemble"]) == {"2", "3", "5", "10"}
    assert all(v == pytest.approx(1.0) for v in out["ensemble"].values())
    # half the seeds wrong on row 2: singles split, the ten-seed mean sits at 0.5 and ties to class 0
    mixed = {s: np.array([0.2, 0.4, 0.9 if s % 2 else 0.1, 0.9]) for s in seeds}
    out = ens.score_fold(labels, mixed, seeds)
    assert out["single"]["1"] == pytest.approx(1.0)
    assert out["single"]["0"] == pytest.approx(ens.mcc(labels, np.array([0.2, 0.4, 0.1, 0.9])))
    assert out["ensemble"]["10"] == pytest.approx(ens.mcc(labels, np.array([0.2, 0.4, 0.5, 0.9])))


def _fake_readout(tmp_path: Path) -> ens.EnsembleReadout:
    seeds = tuple(range(1, 11))
    config = {"filters": 8}
    stage = SimpleNamespace(
        seeds=seeds, locks={"d1": {"config": config}}, output_root=tmp_path / "final",
        study=SimpleNamespace(datasets=("d1",)), contract={},
    )  # fmt: skip
    readout = ens.EnsembleReadout(
        sha256="c" * 64, contract={"execution_gates": {"scoring_enabled": True}, "reading": {"delta_mcc": 0.01, "caveat": "x"}},
        stage=stage, plan={"jobs": []}, seeds=seeds, output_root=tmp_path / "out",
    )  # fmt: skip
    jobs = []
    for seed in seeds:
        for fold in range(5):
            path = ens.checkpoint_path(readout, "d1", seed, fold)
            path.parent.mkdir(parents=True)
            path.write_bytes(f"{seed}-{fold}".encode())
            jobs.append({"stage": "inner_fold", "dataset": "d1", "seed": seed, "fold": fold, "status": "completed",
                         "checkpoint_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "best_validation_mcc": 1.0})  # fmt: skip
    return ens.EnsembleReadout(**{**readout.__dict__, "plan": {"jobs": jobs}})


def test_run_resumes_and_checks_hashes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    readout = _fake_readout(tmp_path)
    labels = np.array([0, 1] * 10)
    monkeypatch.setattr(ens, "fold_rows", lambda r, root, d: (["A" * 81] * 20, labels, np.repeat(np.arange(5), 4)))
    calls = []

    def predict(path, config, seed, rows):
        calls.append(path)
        return np.where(labels[:4] == 1, 0.9, 0.1)

    assert ens.run(readout, tmp_path, predict) == 1
    assert len(calls) == 50
    state = json.loads(readout.state_path.read_text(encoding="utf-8"))
    fold = state["datasets"]["d1"]["folds"][0]
    assert set(fold["single"].values()) == {1.0} and fold["reproduction_max_abs"] == 0.0
    assert ens.run(readout, tmp_path, predict) == 0  # completed datasets are not rescored
    assert len(calls) == 50
    report = ens.report(readout, state)
    assert report["reading"] == "stability_only" and report["summary"]["10"]["median"] == 0.0

    readout.state_path.unlink()
    ens.checkpoint_path(readout, "d1", 2, 3).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="checkpoint differs"):
        ens.run(readout, tmp_path, predict)


def test_report_reading() -> None:
    contract = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    seeds = (1, 2, 3)
    readout = SimpleNamespace(contract=contract, seeds=seeds, stage=SimpleNamespace(study=SimpleNamespace(datasets=tuple("abcd"))))

    def folds(single, ensemble):
        return [{"single": {str(s): v for s, v in zip(seeds, single)}, "ensemble": {k: ensemble for k in ("2", "3", "5", "10")},
                 "reproduction_max_abs": 0.0}] * 5  # fmt: skip

    state = {"datasets": {d: {"folds": folds([0.70, 0.72, 0.74], 0.75)} for d in "abcd"}}
    out = ens.report(readout, state)
    assert out["reading"] == "positive"
    assert out["summary"]["10"]["median"] == pytest.approx(0.03)
    assert out["per_dataset"]["a"]["single_sd"] == pytest.approx(0.02)
    state["datasets"].pop("d")
    assert ens.report(readout, state)["reading"] == "incomplete"


def test_release_opens_scoring_alone() -> None:
    release = yaml.safe_load((ROOT / "configs" / "g3_seed_ensemble_readout_v1_release_v1.yaml").read_text(encoding="utf-8"))
    contract = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert release["scope"]["readout_contract_sha256"] == sha256_file(CONFIG)
    assert release["scope"]["final_plan_sha256"] == contract["inputs"]["final_plan_sha256"]
    assert release["execution_gates"] == {"scoring_enabled": True, "test_evaluation_enabled": False}
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    readout = SimpleNamespace(contract=contract, sha256=sha256_file(CONFIG))
    assert ens.check_gate(readout, ROOT / "configs" / "g3_seed_ensemble_readout_v1_release_v1.yaml")
