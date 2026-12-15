"""The early collapse predictor runner (R-951) on a synthetic source: digests, gates, the cut rule,
the choice, the frozen record, and the held-out readings."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
import yaml

from capsprom import early_collapse_predictor as ecp

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load(
    (ROOT / "configs/early_collapse_predictor_v1.yaml").read_text(encoding="utf-8")
)
EPOCHS = 20


def history(*, collapse: bool, longest: float, offset: float = 0.0, saturated: float | None = None):
    rows = []
    for epoch in range(1, EPOCHS + 1):
        mcc = 0.0 if collapse else (0.0 if epoch < 4 else 0.6)
        rows.append(
            {
                "epoch": epoch,
                "training_loss": 0.5 - 0.001 * epoch + offset,
                "validation_loss": 0.4 + offset,
                "validation_mcc": mcc,
                "validation_capsule_0_norm_mean": longest,
                "validation_capsule_1_norm_mean": longest - 0.1,
                "validation_correct_minus_incorrect_mean": 0.01 + offset,
                "validation_true_negative": 10,
                "validation_false_positive": 10,
                "validation_false_negative": 0,
                "validation_true_positive": 10,
                **(
                    {"validation_class0_saturated_share": saturated}
                    if saturated is not None
                    else {}
                ),
            }
        )
    return rows


def write_fit(folder: Path, name: str, rows) -> None:
    path = folder / name / "fold-0" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status": "completed", "history": rows}), encoding="utf-8")


def build(root: Path) -> dict:
    """Three development runs, one held-out run with an f1/nf1 split, and one repeated fit."""

    repeated = history(collapse=False, longest=0.5, offset=0.5)
    entries = {"development": [], "held_out": [], "sensitivity_only": []}
    for index in range(3):
        folder = root / f"dev{index}"
        for seat in range(20):
            write_fit(
                folder,
                f"unit{seat}",
                history(collapse=False, longest=0.5, offset=index + seat / 1000),
            )
        for seat in range(2):
            write_fit(
                folder,
                f"bad{seat}",
                history(collapse=True, longest=0.99, offset=index + seat / 1000),
            )
        entries["development"].append({"run": f"dev{index}", "root": f"dev{index}"})
    write_fit(root / "dev0", "shared", repeated)
    write_fit(
        root / "dev0", "twin", history(collapse=False, longest=0.5, offset=0.007)
    )  # a copy of unit7

    held = root / "held"
    for seat in range(20):
        arm = "f1" if seat % 2 else "nf1"
        write_fit(
            held,
            f"d--i8-o16-{arm}-r1--s4{seat}",
            history(collapse=False, longest=0.5, offset=10 + seat / 1000, saturated=0.1),
        )
    for seat in range(2):
        write_fit(
            held,
            f"d--i8-o16-nf1-r1--s9{seat}",
            history(collapse=True, longest=0.99, offset=10 + seat / 1000, saturated=0.9),
        )
    write_fit(held, "d--i8-o16-f1-r1--s99", repeated)
    entries["held_out"].append({"run": "dimension_pilot", "root": "held"})
    entries["sensitivity_only"].append({"run": "dev0", "root": "dev0"})

    pin = root / "pinned.yaml"
    pin.write_text("pinned: true\n", encoding="utf-8")
    for section in entries.values():
        for entry in section:
            entry.update(states_sha256=ecp.digest(ecp.states(root / entry["root"])))
    contract = {
        "contract": {"name": "early-collapse-predictor-v1"},
        "inputs": {
            "held_out_contract": "pinned.yaml",
            "held_out_contract_sha256": ecp.sha256_file(pin),
            "collapse_inventory": "pinned.yaml",
            "collapse_inventory_sha256": ecp.sha256_file(pin),
        },
        "data": entries,
        "predictor": {"decision_epoch": 3},
        "execution_gates": {
            "owner_design_approval": True,
            "development_enabled": True,
            "held_out_read_enabled": True,
        },
    }
    path = root / "contract.yaml"
    path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    return {"path": path, "contract": ecp.load(path, root)}


@pytest.fixture
def source(tmp_path: Path) -> dict:
    return {"root": tmp_path, **build(tmp_path)}


def test_the_features_and_the_labels_follow_the_contract():
    assert [name for name, _ in ecp.FEATURES] == [
        f["name"] for f in CONTRACT["predictor"]["features"]
    ]
    assert [d for _, d in ecp.FEATURES] == [
        f["high_risk"] for f in CONTRACT["predictor"]["features"]
    ]
    rows = history(collapse=False, longest=0.8)
    assert ecp.label(rows) == "learned"
    assert ecp.label(history(collapse=True, longest=0.8)) == "collapse"
    late = history(collapse=True, longest=0.8)
    late[18]["validation_mcc"] = 0.6  # epoch 19, after the fifteenth
    assert ecp.label(late) == "late_start"
    values = ecp.features(rows, 3)
    assert values["longest_class_capsule"] == pytest.approx(0.8)
    assert values["class_capsule_gap"] == pytest.approx(0.1)
    assert values["majority_share"] == pytest.approx(20 / 30)
    assert values["best_mcc"] == 0.0
    assert values["training_loss_fall"] == pytest.approx(1 - 0.497 / 0.499)
    assert ecp.features(rows, 1)["training_loss_fall"] == 0.0


def test_the_cut_leaves_at_most_two_percent_of_the_clean_fits_flagged_and_never_splits_a_tie():
    scores = [float(i) for i in range(100)] + [200.0, 200.0]
    collapsed = [False] * 100 + [True, True]
    assert ecp.cut_for(scores, collapsed) == 98.0  # 2 of 100 clean fits may be flagged
    tied = [1.0] * 50 + [2.0] * 50 + [9.0]
    assert ecp.cut_for(tied, [False] * 100 + [True]) == 9.0  # flagging the 2.0 tie would be 50 %
    assert ecp.cut_for([1.0, 2.0], [False, False]) == math.inf


def test_a_changed_state_file_stops_the_run_before_any_feature(source):
    fit = next((source["root"] / "dev0").rglob("state.json"))
    rows = json.loads(fit.read_text(encoding="utf-8"))
    rows["history"][0]["validation_mcc"] = 0.123
    fit.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="differ from the contract digest"):
        ecp.develop(source["contract"], source["root"], roots={})


def test_each_step_refuses_while_its_gate_is_closed(source):
    for gate, call in (
        ("development_enabled", lambda c: ecp.develop(c, source["root"], roots={})),
        ("held_out_read_enabled", lambda c: ecp.read_held_out(c, source["root"], roots={})),
    ):
        contract = json.loads(json.dumps(source["contract"]))
        contract["execution_gates"][gate] = False
        with pytest.raises(ValueError, match=gate):
            call(contract)


def test_development_chooses_a_single_feature_drops_the_repeated_fit_and_freezes_it(source):
    record = ecp.develop(source["contract"], source["root"], roots={})
    assert record["candidate"] == "longest_class_capsule"  # the only feature that separates
    assert record["cut"] == pytest.approx(0.99) and record["model"] is None
    assert record["counts"] == {
        "fits": 67,  # 3 runs x 22, plus the fit the held-out run repeats; the twin of unit7 left
        "collapses": 6,
        "late_starts": 0,
        "duplicates_dropped": 1,
    }
    assert (
        record["cross_validation"]["longest_class_capsule"]["out_of_fold"]["collapse"]["share"]
        == 1.0
    )
    assert record["cross_validation"]["best_mcc"]["out_of_fold"]["false_flags"]["flagged"] == 0
    written = json.loads((source["root"] / ecp.RECORD).read_text(encoding="utf-8"))
    assert written["contract_sha256"] == source["contract"]["_sha256"]


def test_the_held_out_read_refuses_without_the_committed_record(source):
    ecp.develop(source["contract"], source["root"], roots={})
    with pytest.raises(ValueError, match="not committed"):
        ecp.read_held_out(source["contract"], source["root"], roots={})


def test_the_held_out_readings(source, monkeypatch):
    ecp.develop(source["contract"], source["root"], roots={})
    monkeypatch.setattr(ecp, "committed", lambda path, root: True)
    reading = ecp.read_held_out(source["contract"], source["root"], roots={})
    assert reading["held_out"] == {"fits": 22, "duplicates_dropped": 1}  # the repeated fit left
    assert reading["R1"]["collapse"] == {
        "flagged": 2,
        "of": 2,
        "share": 1.0,
        "interval": pytest.approx([0.342, 1.0], abs=1e-3),
    }
    assert reading["R1"]["false_flags"]["flagged"] == 0 and reading["R1"]["holds"] is True
    assert reading["R2"]["of"] == 0 and reading["R2"]["above_the_limit"] is False
    assert reading["R3"]["recall"] == 1.0  # the saturated share separates here too
    assert reading["R4"]["f1"]["collapse"]["of"] == 0  # every collapse is an nf1 fit
    assert reading["R4"]["nf1"]["collapse"]["flagged"] == 2
    assert set(reading["recall_per_cell"]) == {"d--i8-o16-nf1-r1--s90", "d--i8-o16-nf1-r1--s91"}
    assert reading["with_duplicates"]["collapse"]["of"] == 2
    assert reading["scores_reported_as_performance"] is False


def test_a_record_from_another_contract_version_is_refused(source, monkeypatch):
    ecp.develop(source["contract"], source["root"], roots={})
    monkeypatch.setattr(ecp, "committed", lambda path, root: True)
    record_path = source["root"] / ecp.RECORD
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["contract_sha256"] = "0" * 64
    record_path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="another version of the contract"):
        ecp.read_held_out(source["contract"], source["root"], roots={})


def test_a_remote_run_needs_its_root(source):
    entry = {"run": "pilot_r", "root": "bioserver03:/mnt/nupeb/dprom/x", "states_sha256": ""}
    with pytest.raises(ValueError, match="--root pilot_r=PATH"):
        ecp.resolve(entry, {}, source["root"])
    assert ecp.resolve(entry, {"pilot_r": Path("/tmp/x")}, source["root"]) == Path("/tmp/x")
