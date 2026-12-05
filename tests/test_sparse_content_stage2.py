"""Content-pooling stage 2 (R-622): contract pins and gates, arms, plan and rule, and the content probe."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_modeling_pilot_q import _files, _release
from test_modeling_pilot_t import LOCK, RULES
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config, prepare_plan, run_queue
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import (
    ReconFit,
    config_key,
    materialize_recon_training,
    materialized_files,
    model_contract,
)
from capsprom.sparse_content_stage1 import shift_sequences
from capsprom.sparse_content_stage2 import (
    BASES,
    adjust_for,
    base_composition,
    content,
    decide,
    load_pilot,
    parse_arm,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/sparse_content_stage2_v1.yaml"


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)  # checks the pins, rates, and parameter counts


def test_pins_fits_and_closed_gates(pilot):
    config = pilot.config
    for key, path in config["inputs"].items():
        if f"{key}_sha256" in config["inputs"]:
            assert (
                hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                == config["inputs"][f"{key}_sha256"]
            ), key
    design = config["design"]
    assert (
        design["fits"]
        == len(design["arms"]) * len(design["datasets"]) * len(design["seeds"]) * 5
        == 630
    )
    assert {
        b: spec["model_name"]
        for b, spec in config["bases"].items()
        if b != "common" and b != "stage1_choice"
    } == BASES
    assert config["contract"]["status"] == "design_approved_execution_blocked"
    assert config["execution_gates"] == {"owner_design_approval": True, "owner_contract_approval": True,
                                         "training_enabled": False, "test_evaluation_enabled": False}  # fmt: skip
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)


@pytest.mark.parametrize("arm", ["T3-o8", "R2-o16", "C8-o32", "C10-o16", "C12-o8"])
def test_each_arm_is_the_lock_with_its_model_dimension_and_rate(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(
            model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path
        )
        job = adjust_for(arm, 2.0)(base)
        entry = next(d for d in pilot.config["design"]["datasets"] if d["dataset_id"] == dataset)
        assert (
            job.model_name == BASES[parse_arm(arm)[0]]
            and job.capsule.output_dim == parse_arm(arm)[1]
        )
        assert job.learning_rate == pytest.approx(entry["learning_rate"], rel=1e-12)
        model = build_neural_model(job)
        trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
        assert trainable == pilot.config["parameter_counts"][dataset][arm]


def test_shift_fill_follows_the_composition():
    (moved,) = shift_sequences(["A" * 81], 40, seed=0, probabilities=[0.0, 0.0, 1.0, 0.0])
    assert moved == "G" * 40 + "A" * 41
    assert base_composition(["AACG", "TTTT"]) == pytest.approx([0.25, 0.125, 0.125, 0.5])


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = {"C8-o16": 0.62, "C10-o16": 0.605, "C12-o16": 0.55}.get(config["pilot_arm"], 0.6)
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        history = [{"epoch": e, "validation_mcc": score if e > 4 else 0.0} for e in range(1, 19)]
        (job / "state.json").write_text(json.dumps({"history": history}))
        return score


def test_plan_runs_and_decides(pilot, tmp_path):
    out = tmp_path / "out"
    plan = prepare_plan(pilot, _files(pilot), out)
    assert len(plan["units"]) == 126
    _FakeFit.calls = []
    run_queue(pilot, ROOT, out, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 630
    plan = json.loads((out / "plan_state.json").read_text())

    def fold(shift, row, mcc=0.6):
        return {"shift_consistency_median": shift, "row_distance_median": row, "class_distance": 0.0,
                "support_median": 5.0, "class1_saturated_share": 0.1, "class1_pre_squash_norm_median": 2.0,
                "learned": mcc >= 0.2}  # fmt: skip

    measures = {"C8": (0.9, 0.5), "C10": (0.05, 0.5), "C12": (0.9, 0.5)}
    report = {"units": {u["key"]: {"folds": {f"fold{k}": fold(*measures.get(parse_arm(u["arm"])[0], (0.0, 0.0)))
                                             for k in FOLDS}}
                        for u in plan["units"]}}  # fmt: skip
    result = decide(plan, pilot.config, report, out)
    # C8 +0.02 and C10 +0.005 against T3 and T0; C12 -0.05; C10's map stays put
    assert {a: r["against_T3"]["passes"] for a, r in result["rule"].items()} == {
        "C8": True,
        "C10": False,
        "C12": False,
    }
    assert result["kept_for_stage3"] == ["C8"]
    assert all(result["content_dependent"]["C12"].values()) and not any(
        result["content_dependent"]["T3"].values()
    )
    dimension = result["output_dimension"]["C8"][next(iter(pilot.locks))]
    assert (
        dimension["o8"]["difference_to_lock"] == pytest.approx(-0.02)
        and dimension["o16"]["collapses"] == 0
    )
    assert (
        result["start_of_learning"]["C8-o16/" + next(iter(pilot.locks))]["quantiles"]["median"] == 5
    )


def test_content_rescores_validation_rows(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    files = {
        "d1.recon": materialized_files(
            yaml.safe_load(contract_path.read_text()), tmp_path, "d1.recon"
        )
    }
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
    out = tmp_path / "pilot"
    out.mkdir()
    arms = ("T0-o16", "T3-o8", "C8-o16", "R2-o16")
    plan = {"config_sha256": pilot.sha256,
            "datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{arm}--s43", "dataset_id": "d1.recon", "arm": arm, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": 0.3} for k in FOLDS}}
                      for arm in arms]}  # fmt: skip
    (out / "plan_state.json").write_text(json.dumps(plan))

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                        adjust=adjust_for(unit["arm"], 2.0))  # fmt: skip

    for unit in plan["units"]:
        fit = factory(pilot, tmp_path, plan, unit, out)
        for k in FOLDS:
            fit(fit_config(LOCK, unit["arm"], 43), "d1.recon", k)
    report = content(pilot, tmp_path, out, fit_factory=factory)
    for arm in arms:
        folds = report["units"][f"d1--{arm}--s43"]["folds"]
        for record in folds.values():
            assert record["learned"] and 0.0 <= record["row_distance_median"] <= 1.0
            assert (
                0.0 <= record["class1_saturated_share"] <= 1.0
                and record["class1_pre_squash_norm_median"] > 0
            )
            index = record["shift_consistency_median"]
            assert index is None or 0.0 <= index <= 1.0
            assert sum(record["base_composition"]) == pytest.approx(1.0)
    uniform = report["units"]["d1--R2-o16--s43"]["folds"]["fold0"]
    assert uniform["row_distance_median"] == pytest.approx(
        0.0, abs=1e-6
    )  # the plain mean has one map
    assert np.isclose(
        uniform["support_median"],
        report["units"]["d1--T0-o16--s43"]["folds"]["fold0"]["support_median"],
    )


def test_release_opens_only_training_for_this_contract(pilot):
    release = ROOT / "configs/sparse_content_stage2_v1_release_v1.yaml"
    assert pilot.gate(release) == hashlib.sha256(release.read_bytes()).hexdigest()
