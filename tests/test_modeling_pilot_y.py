"""Runner of the capsule dimension pilot (pilot Y, R-601) on its contract, fakes, and a tiny dataset."""

import dataclasses
import hashlib
import json
from pathlib import Path

import pytest
import yaml
from test_modeling_pilot_q import _files, _release
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config, run_queue
from capsprom.modeling_pilot_y import (
    BASES,
    TimedFit,
    adjust_for,
    anchor_arm,
    anchor_units,
    dataset_arms,
    decide,
    load_pilot,
    norms,
    parameters,
    parse_arm,
    prepare_plan,
)
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import ReconFit, config_key, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_y_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
LOCK = {"convolution_filters": 16, "convolution_kernel": 9, "primary_channels": 3, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
        "learning_rate": 0.001, "batch_size": 16}  # fmt: skip


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


def _with_anchor(pilot, path):
    config = json.loads(json.dumps(pilot.config))
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest() if path else None
    config["design"]["anchor_plan"] = {"path": str(path), "sha256": sha256}
    return dataclasses.replace(pilot, config=config)


def test_arms_skip_each_dataset_anchor(pilot):
    for dataset in pilot.locks:
        arms = dataset_arms(pilot.config, dataset)
        assert len(arms) == 38 and len(set(arms)) == 38
        assert all(anchor_arm(pilot.config, dataset, base) not in arms for base in BASES)
    assert anchor_arm(pilot.config, "cdbprom-chlamydophila-pneumoniae.orig-common-v1", "T3") == "T3-i11-o16"


@pytest.mark.parametrize("arm", ["T0-i4-o4", "T0-i16-o32", "T3-i6-o8", "T3-i16-o4"])
def test_each_cell_is_the_lock_with_its_model_dimensions_and_twice_the_rate(pilot, arm, tmp_path):
    base, d_in, d_out = parse_arm(arm)
    for dataset, lock in pilot.locks.items():
        start = _canonical_training_config(model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path)
        job = adjust_for(arm, 2.0)(start)
        entry = next(d for d in pilot.config["design"]["datasets"] if d["dataset_id"] == dataset)
        assert job.model_name == BASES[base]
        assert (job.capsule.primary_dim, job.capsule.output_dim) == (d_in, d_out)
        assert dataclasses.replace(job.capsule, primary_dim=lock["primary_dim"], output_dim=16) == start.capsule
        assert job.learning_rate == pytest.approx(entry["learning_rate"], rel=1e-12)
        assert (job.batch_size, job.maximum_epochs, job.patience) == (lock["batch_size"], 50, 15)
        model = build_neural_model(job)
        assert sum(p.numel() for p in model.parameters()) == parameters(pilot.config, dataset, arm)


def test_load_refuses_a_contract_that_drifts_from_pilot_t(tmp_path):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["design"]["seeds"] = [42, 43, 45]
    changed = tmp_path / "modeling_pilot_y_v1.yaml"
    changed.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="differ from pilot T"):
        load_pilot(changed, ROOT)


def _score(arm):  # every cell with d_out >= 8 equals the anchor; d_out 4 loses 0.05
    return 0.55 if parse_arm(arm)[2] == 4 else 0.6


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = _score(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        history = [{"epoch": e, "validation_mcc": score if e > 3 else 0.0} for e in range(1, 19)]
        (job / "state.json").write_text(json.dumps({"history": history}))
        return score


def _anchor_plan(pilot, plan, path, *, missing=False):
    units = [{"key": f"{d}--{base}--s{seed}", "dataset_id": d, "arm": base, "seed": seed,
              "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": 0.6} for k in FOLDS}}
             for d in pilot.locks for base in ("T0", "T1", "T3") for seed in pilot.config["design"]["seeds"]]  # fmt: skip
    if missing:
        units[0]["jobs"]["fold4"]["status"] = "pending"
    path.write_text(json.dumps({"config_sha256": pilot.config["inputs"]["anchor_contract_sha256"],
                                "datasets": plan["datasets"], "units": units}))  # fmt: skip
    return path


def test_plan_runs_anchors_join_and_decide(pilot, tmp_path, monkeypatch):
    # 1,710 plan rewrites: skip the fsync and formatting here; the atomic writer has its own tests
    monkeypatch.setattr("capsprom.modeling_pilot_q.write_json_atomic", lambda path, data: path.write_text(json.dumps(data)))
    assert pilot.config["execution_gates"]["training_enabled"] is False
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    out = tmp_path / "out"
    plan = prepare_plan(pilot, _files(pilot), out)
    assert len(plan["units"]) == 114 * 3
    with pytest.raises(ValueError, match="not pinned"):
        anchor_units(_with_anchor(pilot, None), ROOT, plan)
    with pytest.raises(ValueError, match="lacks a completed T0"):
        anchor_units(_with_anchor(pilot, _anchor_plan(pilot, plan, tmp_path / "bad.json", missing=True)), ROOT, plan)
    _FakeFit.calls = []
    run_queue(pilot, ROOT, out, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 1710 == pilot.config["design"]["fits"]

    anchored = _with_anchor(pilot, _anchor_plan(pilot, plan, tmp_path / "t_plan.json"))
    ran = json.loads((out / "plan_state.json").read_text())
    anchors = anchor_units(anchored, ROOT, ran)
    assert len(anchors) == 18 and {u["source_arm"] for u in anchors} == {"T0", "T3"}
    result = decide({**ran, "units": [*anchors, *ran["units"]]}, pilot.config, out)
    assert result["complete"] is True
    for base in BASES:
        for dataset in pilot.locks:
            smallest = result["smallest_within_delta"][base][dataset]
            assert smallest["arm"] == f"{base}-i4-o8"  # the fewest parameters with d_out >= 8
            assert smallest["parameter_ratio"] == pytest.approx(
                parameters(pilot.config, dataset, f"{base}-i4-o8") / parameters(pilot.config, dataset,
                                                                                  anchor_arm(pilot.config, dataset, base)))  # fmt: skip
            cells = result["surfaces"][base][dataset]["cells"]
            assert cells[f"{base}-i4-o4"]["difference"] == pytest.approx(-0.05)
            assert cells[anchor_arm(pilot.config, dataset, base)]["difference"] == 0.0
    assert result["reduction_holds"] == {"T0": True, "T3": True}
    assert all(entry["same_cell"] for entry in result["interaction"].values())
    start = result["start_of_learning"]["T3-i6-o8/" + next(iter(pilot.locks))]
    assert start["first_mcc_0.2"]["quantiles"]["median"] == 4


def test_timed_fit_and_norms_on_a_tiny_dataset(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 2}
    out, anchor_dir = tmp_path / "pilot", tmp_path / "pilot_t"
    plan = {"datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": "d1--T3-i4-o8--s43", "dataset_id": "d1.recon", "arm": "T3-i4-o8", "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed"} for k in FOLDS}},
                      {"key": "d1--T0-i8-o16--s43", "dataset_id": "d1.recon", "arm": "T0-i8-o16", "seed": 43,
                       "source_arm": "T0", "source_key": "d1--T0--s43",
                       "jobs": {f"fold{k}": {"status": "completed"} for k in FOLDS}}]}  # fmt: skip

    def factory(pilot, root, plan, unit, output_dir, **_):
        return TimedFit(ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                                 adjust=adjust_for(unit["arm"], 2.0)))  # fmt: skip

    grid_unit, anchor_unit = plan["units"]
    fit = factory(pilot, tmp_path, plan, grid_unit, out)
    anchor_fit = factory(pilot, tmp_path, plan, {**anchor_unit, "key": anchor_unit["source_key"]}, anchor_dir)
    for fold in FOLDS:
        fit(fit_config(LOCK, grid_unit["arm"], 43), "d1.recon", fold)
        anchor_fit(fit_config(LOCK, "T0", 43), "d1.recon", fold)  # pilot T names the job by its own arm
    timing = json.loads((fit.output_dir / "jobs" / config_key(fit_config(LOCK, grid_unit["arm"], 43)) / "d1.recon"
                         / "fold-0" / "timing.json").read_text())  # fmt: skip
    assert timing["epochs"] == 2 and timing["seconds_per_epoch"] > 0 and timing["peak_cuda_bytes"] is None

    report = norms(pilot, tmp_path, plan, out, anchor_dir, fit_factory=factory)
    assert set(report["units"]) == {grid_unit["key"], anchor_unit["key"]}
    for entry in report["units"].values():
        assert entry["rows"] > 0
        for j in (0, 1):
            assert entry[f"class{j}"]["pre_squash_norm_median"] > 0
            assert 0 <= entry[f"class{j}"]["saturated_share"] <= 1
    assert norms(pilot, tmp_path, plan, out, None, fit_factory=factory)["units"].keys() == {grid_unit["key"]}
