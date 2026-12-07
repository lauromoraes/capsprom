"""Runner of the dynamic-routing capsule dimension pilot (R-699, R-729) on its contract, a tiny dataset, and a synthetic plan."""

import dataclasses
import math
from pathlib import Path

import pytest
import yaml
from test_modeling_pilot_y import LOCK, RULES
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.dynamic_dimension_pilot import (
    mixed_model,
    ProbedFit,
    adjust_for,
    arm_name,
    auc,
    dataset_arms,
    decide,
    file_records,
    load_pilot,
    measure,
    spearman,
)
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config
from capsprom.neural_training import EPOCH_PROBE
from capsprom.recon_global import ReconFit, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/capsprom_dynamic_dimension_pilot_v1.yaml"


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


def test_the_contract_loads_with_its_arms(pilot):
    design, trio = pilot.config["design"], pilot.config["data"]["trio"]
    counts = {d: len(dataset_arms(design, lock, d in trio)) for d, lock in pilot.locks.items()}
    assert [counts[d] for d in trio] == [50, 50, 56] and set(counts.values()) == {50, 56, 21}
    assert pilot.config["inputs"]["g3_lock_record"] and pilot.config["design"]["host"]["device"] == "cuda"
    with pytest.raises(ValueError, match="blocked"):  # training stays closed until a release
        pilot.gate(None)


@pytest.mark.parametrize("arm,factor,scaling", [("i4-o32-nf1-r5", 1.0, "none"), ("i16-o4-f1-r1", 2.0, "inverse_sqrt")])
def test_each_arm_is_the_lock_with_its_dimensions_routing_and_rate(arm, factor, scaling, tmp_path):
    start = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, arm, 43), RULES), 43, tmp_path)
    config = adjust_for(arm)(start)
    capsule = config.capsule
    assert (capsule.primary_dim, capsule.output_dim, capsule.routing_iterations, capsule.vote_scaling) == (
        int(arm[1:].split("-")[0]), int(arm.split("-o")[1].split("-")[0]), int(arm[-1]), scaling)
    assert config.learning_rate == pytest.approx(LOCK["learning_rate"] * factor)
    assert dataclasses.replace(capsule, primary_dim=8, output_dim=16, routing_iterations=2, vote_scaling="none") == start.capsule
    with pytest.raises(ValueError):
        adjust_for(arm)(dataclasses.replace(start, model_name="capsprom_effcaps_pool_gain"))


def test_grid_corners_train_with_the_probe_and_measure(tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    files = {"d1.recon": materialized_files(yaml.safe_load(contract_path.read_text()), tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 2}
    arms = ["i4-o4-f1-r1", "i16-o32-nf1-r5"]
    plan = {"datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{a}--s43", "dataset_id": "d1.recon", "arm": a, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed" if k == 0 else "pending"} for k in FOLDS}} for a in arms]}  # fmt: skip

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ProbedFit(ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                                  adjust=adjust_for(unit["arm"])))  # fmt: skip

    out = tmp_path / "pilot"
    for unit in plan["units"]:
        score = factory(None, tmp_path, plan, unit, out)(fit_config(LOCK, unit["arm"], 43), "d1.recon", 0)
        assert math.isfinite(score) and EPOCH_PROBE.get() is None
    assert measure(None, tmp_path, plan, out, fit_factory=factory) == {"fold_jobs_measured": 2, "units_already_measured": 0}
    assert measure(None, tmp_path, plan, out, fit_factory=factory)["fold_jobs_measured"] == 0
    records = file_records(out, plan)
    for unit in plan["units"]:
        record = records(unit, 0)
        assert len(record["history"]) == 2
        for row in record["history"]:
            for key in ("margin_presence", "margin_absence", "grad_norm_stem", "grad_norm_primary", "grad_norm_votes",
                        "validation_class1_saturated_share", "validation_class0_dead_share"):
                assert math.isfinite(row[key]) and row[key] >= 0, key
        iterations = int(unit["arm"][-1])
        for name in ("best", "final"):
            m = record["measures"][name]
            assert m["rows"] > 0 and len(m["routing"]["coupling_entropy"]) == iterations
            assert all(0 <= e <= 1 + 1e-6 for e in m["routing"]["coupling_entropy"])
            assert (m["routing"]["last_change"] is None) == (iterations == 1)
            assert 0 <= m["class1"]["saturated_share"] <= 1 and m["votes"]["norm_mean"] > 0


def _synthetic(collapse_new: bool):
    lock = {**LOCK, "primary_dim": 8, "routing_iterations": 2}
    config = {"readings": {"delta_mcc": 0.01}, "data": {"trio": ["t1", "t2"], "new": ["n1", "n2"]},
              "design": {"seeds": [42, 43], "main_grid": {"primary_dims": [4, 8], "output_dims": [4, 16]}}}  # fmt: skip
    units = []
    for dataset in ("t1", "t2", "n1", "n2"):
        for d_in in (4, 8):
            for d_out in (4, 16):
                arm = arm_name(d_in, d_out, True, 2)
                for seed in (42, 43):
                    mcc = 0.6 - (0.05 if (d_in, d_out) == (8, 4) else 0.0)
                    if collapse_new and dataset == "n2" and d_in == 4:
                        mcc = 0.0
                    units.append({"key": f"{dataset}--{arm}--s{seed}", "dataset_id": dataset, "arm": arm, "seed": seed,
                                  "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": mcc} for k in FOLDS}})  # fmt: skip
    plan = {"datasets": [{"dataset_id": d, "lock": lock} for d in ("t1", "t2", "n1", "n2")], "units": units}

    def record(unit, fold):
        early = 0.9 if unit["jobs"][f"fold{fold}"]["best_validation_mcc"] < 0.05 else 0.1
        history = [{"epoch": e, "validation_mcc": 0.0 if early > 0.5 else 0.3, "validation_class1_saturated_share": early}
                   for e in (1, 2, 3)]  # fmt: skip
        return {"history": history, "measures": None}

    return plan, config, record


def test_decide_finds_the_parsimony_region_and_the_search_reading():
    report = decide(*_synthetic(False))
    t1 = report["datasets"]["t1"]
    assert t1["lock_arm"] == "i8-o16-f1-r2" and t1["parsimony_region"] == ["i4-o16-f1-r2", "i4-o4-f1-r2"]
    assert t1["cells"]["i8-o4-f1-r2"]["median_difference_vs_lock"] == pytest.approx(-0.05)
    assert report["search_worth_a_contract"]["holds"] and report["agreement"]["i8-o4"] == {"trio": [-1, -1], "new": [-1, -1]}
    collapsed = decide(*_synthetic(True))
    assert collapsed["search_worth_a_contract"] == {"qualifying_datasets": ["t1", "t2", "n1"], "holds": False}
    assert collapsed["mediation"]["collapse_auc_of_early_saturated_share"] == 1.0
    assert collapsed["test_used_for_selection"] is False
    assert {"f1", "routing_iterations"} <= set(report["mixed_model"]["dropped_constant"])
    assert report["mixed_model"]["coefficients"]["log_d_out"]["estimate"] > 0  # d_out 4 loses at d_in 8


def test_mixed_model_recovers_fixed_effects_and_the_group_variance():
    import numpy as np

    rng = np.random.default_rng(0)
    rows = []
    for g in range(6):
        u = rng.normal(0, 0.1)
        for _ in range(60):
            a, b, c = rng.normal(), rng.normal(), 1.0
            rows.append({"group": g, "a": a, "b": b, "c": c, "y": 0.5 + 0.1 * a - 0.2 * b + u + rng.normal(0, 0.02)})
    fit = mixed_model(rows, ("a", "b", "c"))
    assert fit["dropped_constant"] == ["c"] and fit["groups"] == 6 and fit["n"] == 360
    for name, true in (("a", 0.1), ("b", -0.2)):
        coefficient = fit["coefficients"][name]
        assert abs(coefficient["estimate"] - true) < 3 * coefficient["se"] and coefficient["ci95"][0] < true < coefficient["ci95"][1]
    assert fit["residual_variance"] == pytest.approx(0.02**2, rel=0.25)
    assert 0.002 < fit["group_variance"] < 0.05
    # balanced one-way layout: REML equals the ANOVA estimates (MSW, (MSB - MSW) / m)
    groups = [[float(v) for v in rng.normal(rng.normal(0, 1), 0.5, 10)] for _ in range(5)]
    anova = mixed_model([{"group": g, "y": v} for g, values in enumerate(groups) for v in values], ())
    means = [sum(values) / 10 for values in groups]
    msw = sum((v - m) ** 2 for values, m in zip(groups, means) for v in values) / (50 - 5)
    msb = 10 * sum((m - sum(means) / 5) ** 2 for m in means) / 4
    assert anova["residual_variance"] == pytest.approx(msw, rel=1e-4)
    assert anova["group_variance"] == pytest.approx((msb - msw) / 10, rel=1e-3)
    assert mixed_model([{"group": 0, "a": 1.0, "b": 2.0, "y": 1.0}, {"group": 1, "a": 2.0, "b": 4.0, "y": 2.0}],
                       ("a", "b"))["error"] == "rank-deficient design"


def test_rank_statistics():
    assert auc([0.9, 0.8, 0.1], [True, True, False]) == 1.0 and auc([0.5, 0.5], [True, False]) == 0.5
    assert auc([1.0], [True]) is None
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0) and spearman([1, 2], [2, 1]) is None
