"""The epoch-floor sensitivity contract and its rule (R-315); stand-in curves and fits only."""

import json
from pathlib import Path

import pytest
import yaml

from capsprom import epoch_floor
from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/epoch_floor_sensitivity_v1.yaml")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _curve(best: int, values: list[float]) -> dict:
    return {"best_epoch": best, "validation_mcc": values}


def test_pins_units_and_draft_gates() -> None:
    contract = _load(CONTRACT)
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    for name, spec in contract["units"].items():
        assert sha256_file(ROOT / spec["execution_contract"]) == spec["execution_contract_sha256"], name
    locks = json.loads((ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json").read_text())
    assert list(sensitivity.units["g3"].datasets) == list(locks["datasets"])
    for slug in ("table2_ecoli", "table2_bacillus", "usual"):
        ids = _load(ROOT / f"configs/g1_local_cnnprom_{slug}_v1.yaml")["protocol"]["dataset_ids"]
        assert list(sensitivity.units[f"g1_{slug}"].datasets) == ids
    assert sensitivity.tolerance == 0.01
    changed = dict(contract, contract={**contract["contract"], "status": "approved"})
    copy = ROOT / "outputs" / "pytest_epoch_floor_contract.yaml"
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(yaml.safe_dump(changed), encoding="utf-8")
    try:  # a status edit keeps the records valid; only the rule blocks enter rule_sha256
        assert epoch_floor.load_sensitivity(copy, ROOT).rule_sha256 == sensitivity.rule_sha256
    finally:
        copy.unlink()
    assert contract["rule"]["seeds"] == _load(ROOT / "configs/capsprom_g3_local_final_v1.yaml")["epoch_selection"]["seeds"]
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert (contract["contract"]["approved_by"], contract["contract"]["approval_log"]) == ("project_owner", "R-317")
    gates = dict(contract["execution_gates"])
    assert gates.pop("owner_contract_approval") is True
    assert not any(gates.values())


def test_rule_takes_the_largest_k_whose_median_loss_stays_within_tolerance() -> None:
    flat = [_curve(2, [0.5, 0.8, 0.8, 0.795, 0.7, 0.7])] * 3
    assert epoch_floor.floor_k(flat, 0.01, 6)["k"] == 4  # loss 0, 0, 0.005, then 0.1
    assert epoch_floor.floor_k(flat, 0.01, 6)["status"] == "determined"
    # a loss above tolerance at k = 3 stops the rule even if it recovers later
    dip = [_curve(2, [0.5, 0.8, 0.7, 0.8, 0.8])] * 3
    assert epoch_floor.floor_k(dip, 0.01, 5)["k"] == 2
    # late best epochs carry no loss below them
    late = [_curve(5, [0.1, 0.2, 0.3, 0.4, 0.9])] * 3
    assert epoch_floor.floor_k(late, 0.01, 5) == {"k": 5, "status": "determined", "first_failing_k": None,
                                                  "median_loss_at_failure": None}  # fmt: skip


def test_rule_marks_a_dataset_whose_curves_end_before_the_rule_does() -> None:
    curves = [_curve(2, [0.5, 0.8, 0.8]), _curve(1, [0.8, 0.8, 0.8, 0.8]), _curve(3, [0.1, 0.2, 0.8])]
    result = epoch_floor.floor_k(curves, 0.01, 50)
    assert result == {"k": 3, "status": "needs_extension", "horizon": 4}
    assert epoch_floor.floor_epochs(7, 3) == 7 and epoch_floor.floor_epochs(2, 3) == 3
    assert epoch_floor.curves_agree([0.1, 0.2], [0.1, 0.2, 0.3])
    assert not epoch_floor.curves_agree([0.1, 0.2], [0.1, 0.25, 0.3])
    assert not epoch_floor.curves_agree([0.1, 0.2], [0.1])


def _records(sensitivity, unit="g1_table2_ecoli"):
    dataset = sensitivity.units[unit].datasets[0]
    seeds = sensitivity.units[unit].seeds
    short = [{"seed": s, "fold": f, "best_epoch": 2, "validation_mcc": [0.5, 0.8, 0.8, 0.8]} for s in seeds for f in range(5)]
    curves = {"schema_version": 1, "unit": unit, "rule_sha256": sensitivity.rule_sha256,
              "execution_contract_sha256": "x", "selected_epochs": {dataset: {str(s): 2 + (s == 13) * 4 for s in seeds}},
              "curves": {dataset: short}}  # fmt: skip
    return dataset, curves


def test_measurement_extends_the_curves_and_floor_fits_reuse_unchanged_epochs(tmp_path: Path) -> None:
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    unit = "g1_table2_ecoli"
    dataset, curves = _records(sensitivity, unit)
    provisional = epoch_floor.k_record(sensitivity, unit, curves, curves_sha256="c")
    assert provisional["needs_extension"] == [dataset] and provisional["datasets"][dataset]["k"] == 4
    plan = epoch_floor.load_or_create_plan(sensitivity, unit, tmp_path, provisional)
    assert len(plan["jobs"]) == 50

    def rerun(ds, seed, fold):
        return _curve(2, [0.5, 0.8, 0.8, 0.8] + [0.8] * 5 + [0.75] * 41)

    plan = epoch_floor.run_measurement(sensitivity, unit, tmp_path, plan, curves, rerun, max_fits=20)
    assert sum(job["status"] == "completed" for job in plan["jobs"]) == 20
    with pytest.raises(ValueError, match="not complete"):
        epoch_floor.extended_curves(plan, curves)
    plan = epoch_floor.run_measurement(sensitivity, unit, tmp_path, plan, curves, rerun)
    extended = epoch_floor.extended_curves(plan, curves)
    final = epoch_floor.k_record(sensitivity, unit, curves, curves_sha256="c", extended=extended, measurement_sha256="m")
    item = final["datasets"][dataset]
    assert (item["k"], item["status"], item["source"]) == (9, "determined", "rerun_without_early_stopping")
    assert item["floor_epochs"]["13"] == 9 and item["changed_final_fits"] == 10

    a = [{"dataset": dataset, "seed": s, "selected_epoch": 2 + (s == 13) * 4, "status": "completed_final_fit_training",
          "checkpoint_sha256": f"a{s}"} for s in sensitivity.units[unit].seeds]  # fmt: skip
    final["datasets"][dataset]["floor_epochs"]["29"] = 2  # an unchanged seed is reused, not retrained
    plan = epoch_floor.add_final_jobs(sensitivity, unit, tmp_path, plan, final, "k", a)
    floor = [job for job in plan["jobs"] if job["stage"] == "floor_fit"]
    assert [job["status"] for job in floor if job["seed"] == 29] == ["reused_strategy_a"]
    calls = []

    def fit(ds, seed, epochs, provenance):
        calls.append((seed, epochs))
        assert provenance["final_k_sha256"] == "k"
        return {"checkpoint_sha256": f"f{seed}", "training_state_sha256": "s", "training_rows": 1, "run_id": "r"}

    plan = epoch_floor.run_floor_fits(sensitivity, unit, tmp_path, plan, fit)
    assert len(calls) == 9 and (13, 9) in calls and all(seed != 29 for seed, _ in calls)
    with pytest.raises(ValueError, match="another K record"):
        epoch_floor.add_final_jobs(sensitivity, unit, tmp_path, plan, final, "other", a)


def test_a_rerun_that_differs_from_the_stored_curve_blocks_the_final_record(tmp_path: Path) -> None:
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    unit = "g1_table2_ecoli"
    dataset, curves = _records(sensitivity, unit)
    provisional = epoch_floor.k_record(sensitivity, unit, curves, curves_sha256="c")
    plan = epoch_floor.load_or_create_plan(sensitivity, unit, tmp_path, provisional)
    plan = epoch_floor.run_measurement(sensitivity, unit, tmp_path, plan, curves,
                                       lambda ds, s, f: _curve(2, [0.5, 0.81] + [0.8] * 48))  # fmt: skip
    with pytest.raises(ValueError, match="differs from the stored one"):
        epoch_floor.extended_curves(plan, curves)


MEASUREMENT = Path("configs/epoch_floor_sensitivity_v1_measurement_release_v1.yaml")


def test_measurement_release_pins_the_provisional_records_and_their_reruns(tmp_path: Path) -> None:
    import dataclasses

    release = _load(MEASUREMENT)
    scope = release["scope"]
    assert scope["sensitivity_contract_sha256"] == sha256_file(ROOT / CONTRACT)
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    total = 0
    for unit in sensitivity.units:
        record = json.loads((ROOT / f"manifests/provenance/epoch_floor_sensitivity_v1/{unit}_k_provisional.json").read_text())
        assert record["rule_sha256"] == sensitivity.rule_sha256 and record["unit"] == unit
        assert all(item["status"] in {"determined", "needs_extension"} for item in record["datasets"].values())
        if not record["needs_extension"]:
            assert unit not in scope["provisional_k"]
            continue
        entry = scope["provisional_k"][unit]
        assert sha256_file(ROOT / entry["path"]) == entry["sha256"]
        assert entry["maximum_fits"] == 50 * len(record["needs_extension"])
        if isinstance(entry["datasets"], list):
            assert entry["datasets"] == record["needs_extension"]
        total += entry["maximum_fits"]
    assert scope["maximum_fits"].startswith(str(total))
    assert set(release["execution_gates"]) == {"measurement_enabled", "floor_fits_enabled", "test_evaluation_enabled"}
    unapproved = dataclasses.replace(sensitivity, contract={**sensitivity.contract, "execution_gates": {
        **sensitivity.contract["execution_gates"], "owner_contract_approval": False}})  # fmt: skip
    with pytest.raises(ValueError, match="not approved"):
        unapproved.gate("measurement_enabled", ROOT / MEASUREMENT)
    approved = sensitivity
    if release["release"]["status"] == "draft_pending_owner_authorization":
        with pytest.raises(ValueError, match="does not open"):
            approved.gate("measurement_enabled", ROOT / MEASUREMENT)
        release["execution_gates"]["measurement_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        approved.gate("measurement_enabled", opened)
        with pytest.raises(ValueError, match="does not open"):
            approved.gate("floor_fits_enabled", opened)
    else:
        assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["measurement_enabled"]
        assert approved.gate("measurement_enabled", ROOT / MEASUREMENT) == sha256_file(ROOT / MEASUREMENT)
        with pytest.raises(ValueError, match="does not open"):
            approved.gate("floor_fits_enabled", ROOT / MEASUREMENT)


def test_final_k_records_determine_every_dataset_from_agreeing_reruns() -> None:
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    records = ROOT / "manifests/provenance/epoch_floor_sensitivity_v1"
    for unit, spec in sensitivity.units.items():
        final = records / f"{unit}_k_final.json"
        record = json.loads((final if final.exists() else records / f"{unit}_k_provisional.json").read_text())
        provisional = json.loads((records / f"{unit}_k_provisional.json").read_text())
        assert record["rule_sha256"] == sensitivity.rule_sha256 and record["needs_extension"] == []
        assert list(record["datasets"]) == list(spec.datasets)
        assert record["curves_sha256"] == provisional["curves_sha256"]
        for dataset, item in record["datasets"].items():
            assert item["status"] == "determined" and 1 <= item["k"] <= spec.maximum_epochs
            extended = dataset in provisional["needs_extension"]
            assert item["source"] == ("rerun_without_early_stopping" if extended else "strategy_a_inner_folds")
            if not extended:
                assert item["k"] == provisional["datasets"][dataset]["k"]
            assert all(item["floor_epochs"][s] == max(item["selected_epochs"][s], item["k"]) for s in item["floor_epochs"])
        if provisional["needs_extension"]:
            assert "measurement_plan_sha256" in record


FLOOR = Path("configs/epoch_floor_sensitivity_v1_floor_release_v1.yaml")


def test_floor_release_pins_the_final_records_and_counts_their_fits(tmp_path: Path) -> None:
    release = _load(FLOOR)
    scope = release["scope"]
    assert scope["sensitivity_contract_sha256"] == sha256_file(ROOT / CONTRACT)
    assert scope["measurement_release_sha256"] == sha256_file(ROOT / MEASUREMENT)
    sensitivity = epoch_floor.load_sensitivity(ROOT / CONTRACT, ROOT)
    assert set(scope["final_k"]) == set(sensitivity.units)
    new = 0
    for unit, entry in scope["final_k"].items():
        assert sha256_file(ROOT / entry["path"]) == entry["sha256"]
        record = json.loads((ROOT / entry["path"]).read_text())
        assert record["needs_extension"] == [] and record["rule_sha256"] == sensitivity.rule_sha256
        changed = sum(item["changed_final_fits"] for item in record["datasets"].values())
        assert (entry["new_fits"], entry["reused_strategy_a_fits"]) == (changed, 10 * len(record["datasets"]) - changed)
        new += changed
    assert scope["maximum_new_fits"].startswith(str(new))
    assert set(release["execution_gates"]) == {"measurement_enabled", "floor_fits_enabled", "test_evaluation_enabled"}
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert not any(release["execution_gates"].values())
        with pytest.raises(ValueError, match="does not open"):
            sensitivity.gate("floor_fits_enabled", ROOT / FLOOR)
        release["execution_gates"]["floor_fits_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        sensitivity.gate("floor_fits_enabled", opened)
        with pytest.raises(ValueError, match="does not open"):
            sensitivity.gate("measurement_enabled", opened)
    else:
        assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["floor_fits_enabled"]
        sensitivity.gate("floor_fits_enabled", ROOT / FLOOR)
