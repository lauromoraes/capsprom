import json
import sqlite3
from pathlib import Path

import pytest

from capsprom.recon_global import config_key, load_study
from scripts.analyze_e15_residual_screening import CONTRACT, analyze, fit_costs

ROOT = Path(__file__).resolve().parents[1]
STAGE_1 = ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json"


@pytest.fixture(scope="module")
def stage_1():
    if not STAGE_1.exists():
        pytest.skip("the returned E15 stage-1 plan is local data, not in git")
    data = STAGE_1.read_bytes()
    return json.loads(data), data


def _plan(stage_1_plan, shift):
    """A finished residual plan: controls equal stage 1, B blocks are shifted by shift[B]."""

    study = load_study(ROOT / CONTRACT, ROOT)
    configs = study.screening_configurations(ROOT)
    base = {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in stage_1_plan["jobs"]}
    jobs = [
        {"point_id": c["id"], "dataset_id": d, "status": "completed",
         "best_validation_mcc": base[(c["id"].partition("-res")[0], d)] + shift[c["stem_residual_blocks"]]}
        for c in configs
        for d in study.identities
    ]  # fmt: skip
    identity = config_key({"configurations": configs, "identities": list(study.identities), "fold": 0})
    return {"identity": identity, "jobs": jobs}


def test_admission_and_the_proposed_space(stage_1):
    plan_1, data = stage_1
    report = analyze(_plan(plan_1, {0: 0.0, 1: -0.005, 2: -0.02}), plan_1, data, ROOT)
    assert report["controls"]["identical"] == 60 and report["controls"]["pairs"] == 60
    assert report["blocks"][1]["joins"] and not report["blocks"][2]["joins"]
    assert report["blocks"][1]["weighted_median_difference"] == pytest.approx(-0.005)
    reported = report["blocks"][2]["reported_not_used_to_choose"]
    assert reported["trial_score_change_per_base"] == pytest.approx({"s20": -0.02, "s47": -0.02})
    assert reported["parameter_ratio_per_base"]["s20"] == pytest.approx(3480384 / 713664)
    assert report["frozen_residual_values"] == [0, 1]
    assert report["e15_v3_needed"]
    assert report["proposed_frozen_space"]["stem_residual_blocks"] == [0, 1]
    assert report["proposed_frozen_space"]["primary_strides"] == [1, 2, 3]  # v2's ranges stand


def test_no_value_joins_leaves_the_v2_space(stage_1):
    plan_1, data = stage_1
    report = analyze(_plan(plan_1, {0: 0.0, 1: -0.02, 2: -0.03}), plan_1, data, ROOT)
    assert report["frozen_residual_values"] == [0] and not report["e15_v3_needed"]
    assert "stem_residual_blocks" not in report["proposed_frozen_space"]


def test_a_wrong_plan_or_stage_1_plan_is_refused(stage_1):
    plan_1, data = stage_1
    plan = _plan(plan_1, {0: 0.0, 1: 0.0, 2: 0.0})
    with pytest.raises(ValueError, match="pins"):
        analyze(plan, plan_1, data + b" ", ROOT)
    plan["identity"] = "0" * 16
    with pytest.raises(ValueError, match="does not belong"):
        analyze(plan, plan_1, data, ROOT)
    plan = _plan(plan_1, {0: 0.0, 1: 0.0, 2: 0.0})
    plan["jobs"][0].update(status="failed", best_validation_mcc=None)
    with pytest.raises(ValueError, match="without a score"):
        analyze(plan, plan_1, data, ROOT)


def test_fit_costs_read_finished_runs(tmp_path):
    db = tmp_path / "mlflow.db"
    with sqlite3.connect(db) as c:
        c.executescript(
            "CREATE TABLE runs (run_uuid TEXT, start_time INT, end_time INT, status TEXT);"
            "CREATE TABLE params (key TEXT, value TEXT, run_uuid TEXT);"
            "CREATE TABLE metrics (key TEXT, value REAL, run_uuid TEXT);"
        )
        for run, config, start, end, epoch, status in (
            ("a", {"x": 1}, 0, 30_000, 7, "FINISHED"),
            ("b", {"x": 1}, 0, 50_000, 9, "FINISHED"),
            ("c", {"x": 2}, 0, 99_000, 1, "FAILED"),
        ):
            c.execute("INSERT INTO runs VALUES (?, ?, ?, ?)", (run, start, end, status))
            c.execute("INSERT INTO params VALUES ('config', ?, ?)", (json.dumps(config), run))
            c.execute("INSERT INTO metrics VALUES ('best_epoch', ?, ?)", (epoch, run))
    costs = fit_costs(db, {json.dumps({"x": 1}): "p1", json.dumps({"x": 2}): "p2"})
    assert costs == {"p1": {"median_best_epoch": 8, "median_wall_seconds": 40.0, "fits": 2}}
