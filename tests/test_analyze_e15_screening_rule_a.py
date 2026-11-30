import copy
import json
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import config_key, load_study
from capsprom.search_spaces import CapsPromSearchSpace
from scripts.analyze_e15_screening_rule_a import analyze, frozen_space_fields, inside

ROOT = Path(__file__).resolve().parents[1]
STUDY = load_study(ROOT / "configs/capsprom_global_recon_study_v1.yaml", ROOT)
CONFIGS = STUDY.screening_configurations(ROOT)


def _plan(score):
    """A finished plan whose fold-0 MCC is `score(point, dataset index)`."""

    identity = config_key({"configurations": CONFIGS, "identities": list(STUDY.identities), "fold": 0})
    jobs = [{"point_id": c["id"], "dataset_id": d, "status": "completed", "error": None,
             "best_validation_mcc": score(c, i)} for c in CONFIGS for i, d in enumerate(STUDY.identities)]  # fmt: skip
    return {"identity": identity, "jobs": jobs}


def _score(config, index):
    return 0.6 + 0.2 * (config["learning_rate"] > 3e-4) + 0.001 * (index % 3) - 0.00001 * config["primary_channels"]


def test_finished_plan_gives_a_space_in_search_space_form():
    report = analyze(_plan(_score), ROOT)
    assert not report["provisional"] and report["scored_configurations"] == 64
    fields = report["proposed_frozen_space"]
    space = CapsPromSearchSpace(**{k: tuple(v) for k, v in fields.items()})
    by_id = {c["id"]: c for c in CONFIGS}
    for member in report["rule_a"]["lean_set"]:  # size axes from E_lean, the others from E
        point = {k: v for k, v in by_id[member].items() if k != "id"}
        assert inside(point, fields) == []
        assert space.decode(space.encode(point)) == point
    assert report["reference_is_trial_0"] == (report["reference_outside_on"] == [])
    assert len(report["best_per_dataset"]) == 30


def test_the_weighted_score_drives_the_ranking():
    favoured = CONFIGS[5]["id"]
    first = STUDY.identities[0]  # a dataset of weight 1/24 (a single-dataset cluster)
    assert STUDY.weights[first] == pytest.approx(1 / 24)

    def score(config, index):
        return 0.7 + (0.3 if config["id"] == favoured and index == 0 else 0.0)

    report = analyze(_plan(score), ROOT)
    assert report["rule_a"]["best"][0] == favoured
    assert report["rule_a"]["best"][1] == pytest.approx(0.7 + 0.3 / 24, abs=1e-4)


def test_failed_configurations_are_unscored_and_incomplete_plans_are_provisional():
    plan = _plan(_score)
    plan["jobs"][0].update(status="failed", best_validation_mcc=None, error="RuntimeError: x")
    report = analyze(plan, ROOT)
    assert report["failed_configurations"] == [CONFIGS[0]["id"]] and report["scored_configurations"] == 63
    running = copy.deepcopy(plan)
    running["jobs"][-1].update(status="pending", best_validation_mcc=None)
    with pytest.raises(ValueError, match="pending"):
        analyze(running, ROOT)
    provisional = analyze(running, ROOT, allow_incomplete=True)
    assert provisional["provisional"] and provisional["proposed_frozen_space"] is None
    assert not provisional["reference_is_trial_0"]


def test_a_plan_of_another_screening_is_refused():
    plan = _plan(_score)
    plan["identity"] = "0" * 16
    with pytest.raises(ValueError, match="does not belong"):
        analyze(plan, ROOT)


def test_field_form_reproduces_the_approved_g3_space():
    v1 = ROOT / "outputs/remote_snapshots/capsprom_g3_screening_v1/plan_state.json"
    v2 = ROOT / "outputs/remote_snapshots/capsprom_g3_screening_v2/plan_state.json"
    if not (v1.exists() and v2.exists()):
        pytest.skip("returned G3 screening plans are local data, not in git")
    from scripts.analyze_g3_screening_rule_a import rule_a, scores

    plans = [json.loads(path.read_text(encoding="utf-8")) for path in (v1, v2)]
    points = {c["id"]: {k: v for k, v in c.items() if k != "id"} for c in CONFIGS}
    space = CapsPromSearchSpace()
    result = rule_a(points, scores(plans), {p: space.parameter_count(c) for p, c in points.items()})
    fields = frozen_space_fields(result["frozen_space"], space)
    approved = yaml.safe_load((ROOT / "configs/capsprom_g3_frozen_space_v1.yaml").read_text())["frozen_space"]
    assert fields | {"primary_strides": [1, 2]} == approved  # stride came from screening v3 (R-278)
