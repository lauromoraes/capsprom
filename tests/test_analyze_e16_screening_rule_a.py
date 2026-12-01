import copy
from pathlib import Path

import pytest

from capsprom.recon_global import config_key, load_study
from capsprom.search_spaces import CnnSearchSpace
from scripts.analyze_e16_screening_rule_a import analyze, extend, field_values, outside

ROOT = Path(__file__).resolve().parents[1]
STUDY = load_study(ROOT / "configs/cnn_global_recon_study_v2.yaml", ROOT)
CONFIGS = STUDY.screening_configurations(ROOT)
STARTING = [dict(config) for config in STUDY.search_settings().starting_configs]


def _plan(score):
    """A finished plan whose fold-0 MCC is `score(configuration, dataset index)`."""

    identity = config_key({"configurations": CONFIGS, "identities": list(STUDY.identities), "fold": 0})
    jobs = [{"point_id": c["id"], "dataset_id": d, "status": "completed", "error": None,
             "best_validation_mcc": score(c, i)} for c in CONFIGS for i, d in enumerate(STUDY.identities)]  # fmt: skip
    return {"identity": identity, "jobs": jobs}


def _score(config, index):
    return 0.6 + 0.2 * (config["learning_rate"] > 1e-4) + 0.001 * (index % 3) - 0.00001 * config["dense_units"]


@pytest.fixture(scope="module")
def report():
    return analyze(_plan(_score), ROOT)


def test_finished_plan_gives_an_extended_space_in_search_space_form(report):
    assert not report["provisional"] and report["scored_configurations"] == 64
    fields = report["proposed_frozen_space"]
    space = CnnSearchSpace(**{k: tuple(v) for k, v in fields.items()})
    by_id = {c["id"]: {k: v for k, v in c.items() if k != "id"} for c in CONFIGS}
    for config in [*STARTING, *(by_id[p] for p in report["rule_a"]["lean_set"])]:
        assert outside(config, fields) == []
        assert space.decode(space.encode(config)) == config
    assert report["decode_check"]["failures"] == 0
    assert len(report["best_per_dataset"]) == 30


def test_rule_a_reads_size_axes_from_the_lean_set_and_the_rest_from_e(report):
    by_id = {c["id"]: c for c in CONFIGS}
    base = CnnSearchSpace()
    before = report["rule_a"]["space_before_extension"]
    lean = [by_id[p] for p in report["rule_a"]["lean_set"]]
    equivalent = [by_id[p] for p in report["rule_a"]["equivalent_set"]]
    assert set(report["rule_a"]["lean_set"]) <= set(report["rule_a"]["equivalent_set"])
    assert before["dense_units"] == field_values(lean, "dense_units", base)
    assert before["batch_sizes"] == field_values(equivalent, "batch_size", base)
    # every equivalent configuration has the high learning rates the score favours
    assert before["learning_rate"][0] > 1e-4


def test_the_extension_widens_every_field_to_the_starting_trials():
    base = CnnSearchSpace()
    narrow = {"layer_counts": [1], "filters": [400, 450], "kernels": [11, 13], "pools": [4], "strides": [3],
              "dense_units": [200, 210], "learning_rate": [3e-4, 4e-4], "batch_sizes": [32]}  # fmt: skip
    wide = extend(narrow, STARTING, base)
    assert wide == {"layer_counts": [1, 2], "filters": [100, 450], "kernels": [7, 9, 11, 13, 15, 17, 19, 21],
                    "pools": [0, 2, 4, 12], "strides": [1, 2, 3], "dense_units": [32, 210],
                    "learning_rate": [1e-4, 1e-3], "batch_sizes": [16, 32, 64]}  # fmt: skip
    assert all(outside(config, wide) == [] for config in STARTING)
    # cnnprom_usual has one layer, so only its layer count lies inside the narrow space
    assert outside(STARTING[0], narrow) == ["filters", "kernel", "pool", "stride", "dense_units",
                                            "learning_rate", "batch_size"]  # fmt: skip


def test_the_weighted_score_drives_the_ranking():
    favoured = CONFIGS[5]["id"]
    assert STUDY.weights[STUDY.identities[0]] == pytest.approx(1 / 24)

    def score(config, index):
        return 0.7 + (0.3 if config["id"] == favoured and index == 0 else 0.0)

    result = analyze(_plan(score), ROOT)
    assert result["rule_a"]["best"][0] == favoured
    assert result["rule_a"]["best"][1] == pytest.approx(0.7 + 0.3 / 24, abs=1e-4)


def test_failures_are_unscored_incomplete_plans_are_provisional_and_other_plans_refused():
    plan = _plan(_score)
    plan["jobs"][0].update(status="failed", best_validation_mcc=None, error="RuntimeError: x")
    result = analyze(plan, ROOT)
    assert result["failed_configurations"] == [CONFIGS[0]["id"]] and result["scored_configurations"] == 63
    running = copy.deepcopy(plan)
    running["jobs"][-1].update(status="pending", best_validation_mcc=None)
    with pytest.raises(ValueError, match="pending"):
        analyze(running, ROOT)
    assert analyze(running, ROOT, allow_incomplete=True)["proposed_frozen_space"] is None
    plan["identity"] = "0" * 16
    with pytest.raises(ValueError, match="does not belong"):
        analyze(plan, ROOT)
