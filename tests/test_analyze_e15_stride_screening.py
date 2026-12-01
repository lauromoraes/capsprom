import json
from pathlib import Path

import pytest

from capsprom.recon_global import config_key, load_study
from scripts.analyze_e15_stride_screening import CONTRACT, analyze, weighted_median

ROOT = Path(__file__).resolve().parents[1]
STAGE_1 = ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json"


def test_weighted_median_follows_the_weights():
    assert weighted_median([(0.0, 1), (1.0, 1), (2.0, 1)]) == 1.0
    assert weighted_median([(0.0, 0.6), (1.0, 0.2), (2.0, 0.2)]) == 0.0
    assert weighted_median([(-0.2, 0.1), (-0.1, 0.1), (0.3, 0.8)]) == 0.3
    assert weighted_median([(0.0, 0.5), (1.0, 0.5)]) == 0.0  # the cumulative weight reaches half at 0


@pytest.fixture(scope="module")
def stage_1():
    if not STAGE_1.exists():
        pytest.skip("the returned E15 stage-1 plan is local data, not in git")
    data = STAGE_1.read_bytes()
    return json.loads(data), data


def _plan(stage_1_plan, shift):
    """A finished stride plan: controls equal stage 1, stride s is shifted by shift[s]."""

    study = load_study(ROOT / CONTRACT, ROOT)
    configs = study.screening_configurations(ROOT)
    base = {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in stage_1_plan["jobs"]}
    jobs = []
    for config in configs:
        member, _, suffix = config["id"].partition("-stride")
        stride = int(suffix or 1)
        for dataset in study.identities:
            jobs.append({"point_id": config["id"], "dataset_id": dataset, "status": "completed",
                         "best_validation_mcc": base[(member, dataset)] + shift[stride]})  # fmt: skip
    identity = config_key({"configurations": configs, "identities": list(study.identities), "fold": 0})
    return {"identity": identity, "jobs": jobs}


def test_stride_admission_and_the_proposed_space(stage_1):
    plan_1, data = stage_1
    report = analyze(_plan(plan_1, {1: 0.0, 2: -0.005, 3: -0.02}), plan_1, data, ROOT)
    assert report["controls"]["identical"] == 60 and report["controls"]["pairs"] == 60
    assert report["strides"][2]["joins"] and not report["strides"][3]["joins"]
    assert report["strides"][2]["weighted_median_difference"] == pytest.approx(-0.005)
    change = report["strides"][3]["reported_not_used_to_choose"]["trial_score_change_per_base"]
    assert change == pytest.approx({"s20": -0.02, "s47": -0.02})
    assert report["frozen_stride_values"] == [1, 2]
    assert report["rule_a_lean_set"] == ["s20", "s47"]
    assert report["proposed_frozen_space"]["primary_strides"] == [1, 2]
    assert "primary_stride" not in report["reference_outside_on"]  # the reference has stride 2


def test_a_wrong_plan_or_stage_1_plan_is_refused(stage_1):
    plan_1, data = stage_1
    plan = _plan(plan_1, {1: 0.0, 2: 0.0, 3: 0.0})
    with pytest.raises(ValueError, match="pins"):
        analyze(plan, plan_1, data + b" ", ROOT)
    plan["identity"] = "0" * 16
    with pytest.raises(ValueError, match="does not belong"):
        analyze(plan, plan_1, data, ROOT)
    plan = _plan(plan_1, {1: 0.0, 2: 0.0, 3: 0.0})
    plan["jobs"][0].update(status="failed", best_validation_mcc=None)
    with pytest.raises(ValueError, match="without a score"):
        analyze(plan, plan_1, data, ROOT)
