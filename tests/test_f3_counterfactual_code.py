"""The F3 counterfactual runner (R-749) on a fake residual v2 run folder; trains nothing."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("torch")

from capsprom import f3_counterfactual as f3  # noqa: E402
from capsprom import residual_pilot_v2  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = f3.load(ROOT / "configs/capsprom_f3_counterfactual_v1.yaml", ROOT)
SHORT, OTHER = CONTRACT["design"]["fits"][10], CONTRACT["design"]["fits"][0]  # 17 and 24 epochs


def _history(epochs: int, mcc: float = 0.0, start: int = 1) -> list[dict]:
    return [{"epoch": e, "training_loss": 0.7 - e / 1000, "validation_loss": 0.69, "validation_mcc": mcc}
            for e in range(start, epochs + 1)]  # fmt: skip


def _fake_source(tmp_path: Path) -> tuple[dict, Path]:
    """A source run folder with two returned collapses, and a contract pinned to them, gates open."""

    contract = copy.deepcopy(CONTRACT)
    source = tmp_path / "source"
    fits = []
    for fit in (SHORT, OTHER):
        job = f3.folder(contract, f3.source_root_of(contract, source), fit)
        job.mkdir(parents=True)
        config = f3.settings(contract, fit, job, "cuda", None)
        state = {"contract": {"selection_manifest_sha256": "manifest"}}
        contract_ = f3.full_contract(config, state)
        digest = hashlib.sha256(
            json.dumps(contract_, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        raw = json.dumps({"contract": contract_, "contract_sha256": digest, "best_epoch": fit["best_epoch"],
                          "best_validation_mcc": 0.0, "epochs_completed": fit["epochs_run"], "stale_epochs": 15,
                          "history": _history(fit["epochs_run"])}).encode()  # fmt: skip
        (job / "state.json").write_bytes(raw)
        (job / "best.pt").write_bytes(b"best")
        (job / "best.latest.pt").write_bytes(b"latest")
        fits.append({**fit, "state_sha256": hashlib.sha256(raw).hexdigest()})
    contract["design"]["fits"] = fits
    contract["execution_gates"]["training_enabled"] = True
    return contract, source


def _fake_train(escape_at: dict, drift: float = 0.0, calls: list | None = None):
    """Write the state the trainer would: a scratch fit repeats the returned epochs (plus drift)."""

    def train(contract, fit, source_root, output_root, device, tags):
        calls.append((output_root.name, f3.name(fit)))
        job = f3.folder(contract, output_root, fit)
        state_path = job / "state.json"
        if state_path.exists():
            state = json.loads(state_path.read_text())
            assert (
                state["stale_epochs"] == 0 and state["contract"]["patience_floor_mcc"] == f3.FLOOR
            )
            history = state["history"]
        else:
            history = [
                {**h, "training_loss": h["training_loss"] + drift}
                for h in _history(fit["epochs_run"])
            ]
        start = len(history) + 1
        at = escape_at.get(f3.name(fit))
        history += (
            _history(50, start=start)
            if at is None
            else _history(at - 1, start=start) + _history(at + 15, 0.3, at)
        )
        best = max(history, key=lambda h: h["validation_mcc"])
        job.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps({"history": history, "best_validation_mcc": best["validation_mcc"],
                                          "best_epoch": best["epoch"], "epochs_completed": len(history)}))  # fmt: skip

    return train


def test_run_refuses_without_a_release(tmp_path):
    with pytest.raises(ValueError, match="training_enabled is closed"):
        f3.run(CONTRACT, tmp_path, source_root=tmp_path, release_path=None)


def test_prepare_copies_and_rewrites_for_f3_without_writing_the_source(tmp_path):
    contract, source = _fake_source(tmp_path)
    fit = contract["design"]["fits"][0]
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    job = f3.prepare(contract, fit, source, tmp_path / "out", "cuda")
    assert {p: p.read_bytes() for p in source.rglob("*") if p.is_file()} == before
    state = json.loads((job / "state.json").read_text())
    assert state["stale_epochs"] == 0 and state["contract"]["patience_floor_mcc"] == f3.FLOOR
    assert state["contract"]["state_path"] == (job / "state.json").as_posix()
    digest = hashlib.sha256(
        json.dumps(state["contract"], sort_keys=True, separators=(",", ":")).encode()
    )
    assert state["contract_sha256"] == digest.hexdigest()
    assert (job / "best.latest.pt").read_bytes() == b"latest" and len(state["history"]) == fit[
        "epochs_run"
    ]


def test_prepare_refuses_a_state_that_differs_from_its_pin(tmp_path):
    contract, source = _fake_source(tmp_path)
    fit = {**contract["design"]["fits"][0], "state_sha256": "0" * 64}
    with pytest.raises(ValueError, match="differs from its pin"):
        f3.prepare(contract, fit, source, tmp_path / "out", "cuda")


def test_a_failed_equivalence_check_resumes_nothing(tmp_path):
    contract, source = _fake_source(tmp_path)
    calls = []
    result = f3.run(contract, tmp_path, source_root=source, release_path=None,
                    train=_fake_train({}, drift=1e-4, calls=calls))  # fmt: skip
    assert result["stage"] == "equivalence" and not result["equivalence"]["passes"]
    assert calls == [("equivalence", f3.name(SHORT))]
    assert not (tmp_path / f3.OUTPUT / "resumed").exists()


def test_run_resumes_each_fit_once_and_reads_out(tmp_path, monkeypatch):
    contract, source = _fake_source(tmp_path)
    calls = []
    train = _fake_train({f3.name(OTHER): 30}, calls=calls)
    result = f3.run(contract, tmp_path, source_root=source, release_path=None, train=train)
    assert (
        result["stage"] == "resumed"
        and result["completed"] == 2
        and result["equivalence"]["passes"]
    )
    f3.run(
        contract, tmp_path, source_root=source, release_path=None, train=train
    )  # nothing left to run
    assert [c[0] for c in calls] == ["equivalence", "resumed", "resumed"]

    monkeypatch.setattr(f3, "files", lambda *args: {})
    monkeypatch.setattr(residual_pilot_v2, "validation_rows", lambda *args: ["ACGT"])
    norms = iter([[5.0, 0.1], [0.1, 0.2], [1.0, 0.9]])  # SHORT, OTHER, OTHER after its escape
    out = f3.read(contract, tmp_path, source_root=source,
                  diagnose=lambda config, rows: {"class_presquash_norm_median": next(norms)})  # fmt: skip
    short, other = out["fits"][f3.name(SHORT)], out["fits"][f3.name(OTHER)]
    assert (
        not short["escaped"] and short["epochs_run"] == 50 and short["original_type"] == "saturated"
    )
    assert other["escaped"] and other["first_epoch_at_floor"] == 30 and other["epochs_run"] == 45
    assert other["original_type"] == "dead" and other["new_type"] == "neither"
    assert out["escapes"] == 1 and out["decision"] == "adoption_test_met"  # 1 of 2 is a quarter
    assert out["resume_against_scratch_max_abs_difference"] == 0.0


def test_collapse_types_and_decisions():
    assert [f3.collapse_type(n) for n in ([4.4, 0.0], [0.29, 0.1], [0.3, 4.36])] == [
        "saturated",
        "dead",
        "neither",
    ]
    assert [f3.decision(e, 16, 16) for e in (4, 3, 0)] == [
        "adoption_test_met",
        "neither_test_met",
        "drop_test_met",
    ]
    assert f3.decision(5, 15, 16) == "incomplete"


SNAPSHOT = ROOT / "outputs/remote_snapshots/capsprom_global_recon_residual_pilot_v2"


@pytest.mark.skipif(
    not SNAPSHOT.is_dir(), reason="the returned residual v2 snapshot is not on this machine"
)
def test_the_current_code_rebuilds_the_16_returned_contracts():
    for fit in CONTRACT["design"]["fits"]:
        job = f3.folder(CONTRACT, f3.source_root_of(CONTRACT, SNAPSHOT), fit)
        state = json.loads((job / "state.json").read_text(encoding="utf-8"))
        rebuilt = f3.full_contract(f3.settings(CONTRACT, fit, job, "cuda", None), state)
        assert f3._without_paths(rebuilt) == f3._without_paths(state["contract"]), f3.name(fit)
