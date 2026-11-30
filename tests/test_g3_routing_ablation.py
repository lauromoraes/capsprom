"""Ablation E8 (uniform routing at the G3 lock, R-339) on synthetic fits; nothing is trained on real data."""

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch

from capsprom import g3_final
from capsprom import g3_routing_ablation as e8
from capsprom.models.capsprom import DynamicRoutingCapsules, squash

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_g3_routing_ablation_v1.yaml"
SNAPSHOT = ROOT / "outputs/remote_snapshots/capsprom_g3_local_final_v1/final_fits/plan_state.json"


def test_uniform_layer_is_half_the_vote_sum_with_the_same_parameters():
    torch.manual_seed(0)
    dynamic = DynamicRoutingCapsules(6, 4, 2, 3, routing_iterations=3)
    uniform = DynamicRoutingCapsules(6, 4, 2, 3, routing_iterations=3, routing_mode="uniform")
    uniform.load_state_dict(dynamic.state_dict())
    inputs = torch.randn(5, 6, 4)
    votes = torch.einsum("bid,ijdo->bijo", inputs, uniform.weight)
    assert torch.allclose(uniform(inputs), squash(votes.sum(dim=1) / 2), atol=1e-6)
    assert not torch.allclose(uniform(inputs), dynamic(inputs))


def test_adjust_switches_only_the_routing_mode(tmp_path):
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.recon_global import model_contract

    locks = json.loads((ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json").read_text())
    config = next(iter(locks["datasets"].values()))["config"]
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
    base = _canonical_training_config(model_contract("capsprom", config, training), 13, tmp_path)
    adjusted = e8.uniform_routing(base)
    assert adjusted.capsule.routing_mode == "uniform" and base.capsule.routing_mode == "dynamic"
    assert dataclasses.replace(adjusted.capsule, routing_mode="dynamic") == base.capsule
    assert dataclasses.replace(adjusted, capsule=base.capsule) == base
    with pytest.raises(ValueError, match="locked CapsProm"):
        e8.uniform_routing(SimpleNamespace(model_name="capsprom_effcaps", capsule=base.capsule))


def _ablation(tmp_path, datasets=("d1", "d2", "d3"), seeds=(13, 42)):
    study = SimpleNamespace(datasets=datasets)
    stage = g3_final.FinalStage(
        path=tmp_path / "c.yaml", sha256="a" * 64, contract={"inherits": {"lock_record_sha256": "l" * 64}},
        study=study, locks={d: {"config": {"d": d}} for d in datasets}, seeds=seeds, output_root=tmp_path / "out",
    )  # fmt: skip
    reference = {"contract_sha256": "f" * 64, "jobs": [
        {"stage": "inner_fold", "dataset": d, "seed": s, "fold": k, "status": "completed",
         "best_validation_mcc": 0.8, "best_epoch": 10}
        for d in datasets for s in seeds for k in range(5)]}  # fmt: skip
    contract = {"readout": {"inner_reading": {"delta_mcc": 0.01}}}
    scopes = {"d1": "primary", "d2": "primary", "d3": "sensitivity"}
    return e8.Ablation(path=stage.path, sha256=stage.sha256, contract=contract, stage=stage,
                       reference_plan=reference, scopes=scopes)  # fmt: skip


def test_check_gates_arm_u_and_resumes(tmp_path, monkeypatch):
    monkeypatch.setattr(e8, "CHECK_DATASETS", ("d1", "d2"))
    ablation = _ablation(tmp_path)
    with pytest.raises(ValueError, match="equivalence check"):
        e8.require_check(ablation)
    calls = []

    def fit_d(config, dataset, seed, fold):
        calls.append(dataset)
        if dataset == "d2" and len(calls) == 2:
            raise RuntimeError("host lost")
        return {"best_validation_mcc": 0.8 if dataset == "d1" else 0.79, "best_epoch": 10, "run_id": "r"}

    with pytest.raises(RuntimeError):
        e8.run_equivalence_check(ablation, fit_d)
    record = e8.run_equivalence_check(ablation, fit_d)
    assert calls == ["d1", "d2", "d2"] and record["complete"] and record["identical"] is False
    assert record["rows"]["d2"]["mcc_difference"] == pytest.approx(-0.01)
    e8.require_check(ablation)


def test_inner_readout_labels_and_waits_for_every_primary_dataset(tmp_path):
    ablation = _ablation(tmp_path)

    def fit_u(config, dataset, seed, fold):
        mcc = {"d1": 0.78, "d2": 0.785, "d3": 0.9}[dataset]
        return {"best_validation_mcc": mcc, "best_epoch": 8, "epochs_completed": 23, "checkpoint_sha256": "c", "run_id": "r"}

    plan = g3_final.run_epoch_selection(ablation.stage, fit_u, max_fits=10)
    partial = e8.inner_readout(ablation, plan)
    assert partial["label"] is None and partial["complete_primary"] == 1
    plan = g3_final.run_epoch_selection(ablation.stage, fit_u)
    reading = e8.inner_readout(ablation, plan)
    assert reading["median_primary"] == pytest.approx(0.0175) and reading["label"] == "routing_helps"
    assert reading["median_sensitivity"] == pytest.approx(-0.1) and reading["positive_primary"] == 2
    assert plan["contract_sha256"] == "a" * 64
    assert all(j["status"] == "ready_for_final_fit" for j in plan["jobs"] if j["stage"] == "final_fit")


@pytest.mark.skipif(not SNAPSHOT.exists(), reason="needs the returned stage-3 plan state")
def test_the_real_contract_loads_and_stays_closed():
    ablation = e8.load_ablation(CONTRACT, ROOT, check_ledgers=False)
    assert ablation.stage.output_root == ROOT / "outputs/capsprom_g3_routing_ablation_v1"
    assert ablation.contract["execution_gates"]["owner_design_approval"] is True
    assert sum(s == "primary" for s in ablation.scopes.values()) == 30
    assert set(e8.CHECK_DATASETS) <= set(ablation.stage.locks)
    with pytest.raises(ValueError, match="training_enabled is closed"):
        ablation.gate(None)
