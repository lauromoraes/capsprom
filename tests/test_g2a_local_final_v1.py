"""Matched CNN (G2a) of the G3 refit v3 locks, E4: configs/capsprom_g2a_local_final_v1.yaml."""

import dataclasses
import json
import random
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import g3_final, g3_test
from capsprom.canonical_neural import _canonical_training_config
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.cnnprom import CnnPromLayered
from capsprom.models.matched_cnn import matched_cnn
from capsprom.neural_training import build_neural_model, predict_cnnprom_checkpoint
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
G2A = ROOT / "configs/capsprom_g2a_local_final_v1.yaml"
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _settings(config: dict, contract: Path, job: Path):
    base = _canonical_training_config(model_contract("capsprom", config, TRAINING), 13, job)
    return g3_final.training_adjust(_load(contract))(base)


def _locks() -> dict:
    return json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"]


def test_the_contract_keeps_every_v3_setting_and_pairs_by_seed():
    g2a, v3 = _load(G2A), _load(V3)
    assert g2a["changes_from_v1"].keys() == v3["changes_from_v1"].keys()
    for key in ("vote_scaling", "learning_rate", "class_bias"):
        assert g2a["changes_from_v1"][key].split()[0] == v3["changes_from_v1"][key].split()[0]
    assert g2a["epoch_selection"]["seeds"] == v3["epoch_selection"]["seeds"]
    for key in ("maximum_epochs", "patience"):
        assert g2a["epoch_selection"][key] == v3["epoch_selection"][key]
    assert g2a["epoch_selection"]["rule"].split()[0] == v3["epoch_selection"]["rule"].split()[0]
    for key in ("study_contract", "lock_record", "training_contract", "materialization_record"):
        assert g2a["inherits"][f"{key}_sha256"] == v3["inherits"][f"{key}_sha256"]
    assert g2a["inherits"]["g3_counterpart_sha256"] == g3_final.sha256_file(V3)
    assert [gate for gate, open_ in g2a["execution_gates"].items() if open_] == ["owner_contract_approval"]


def test_the_adjust_swaps_each_v3_lock_for_its_d3_matched_cnn(tmp_path):
    for dataset, lock in list(_locks().items())[:3]:
        v3 = _settings(lock["config"], V3, tmp_path / "v3")
        g2a = _settings(lock["config"], G2A, tmp_path / "g2a")
        assert g2a.model_name == "cnnprom_layered" and v3.model_name == "capsprom_basic"
        assert g2a.learning_rate == v3.learning_rate and g2a.batch_size == v3.batch_size  # twice the lock rate
        assert g2a.cnnprom_layered == matched_cnn(v3.capsule).config
        stem, primary = g2a.cnnprom_layered.layers
        assert stem[:2] == (v3.capsule.convolution_filters, v3.capsule.convolution_kernel)
        assert primary[0] == v3.capsule.primary_channels * v3.capsule.primary_dim
        assert isinstance(build_neural_model(g2a), CnnPromLayered), dataset


def test_every_lock_has_a_matched_cnn_and_the_class_bias_counts():
    unmatched = []
    for dataset, lock in _locks().items():
        settings = _settings(lock["config"], V3, Path("job"))
        pair = matched_cnn(settings.capsule)
        without_bias = dataclasses.replace(settings.capsule, class_bias="none")
        assert pair.capsule_parameters == sum(p.numel() for p in CapsProm(without_bias).parameters()) + 32
        if not pair.matched:
            unmatched.append(dataset)
    assert unmatched == []  # all 36 within the 5% D3 tolerance; a failure here changes the readout


def test_the_test_predictor_scores_a_g2a_checkpoint_as_g1_does(tmp_path):
    config = next(iter(_locks().values()))["config"]
    adjust = g3_final.training_adjust(_load(G2A))
    settings = _settings(config, G2A, tmp_path)
    torch.manual_seed(0)
    torch.save({"model_state": build_neural_model(settings).state_dict()}, settings.checkpoint_path)
    rng = random.Random(1)
    sequences = ["".join(rng.choice("ACGT") for _ in range(81)) for _ in range(5)]
    scores, decisions = g3_test.checkpoint_predictor(TRAINING, device="cpu", adjust=adjust)(
        settings.checkpoint_path, config, 13, sequences)
    expected_scores, expected_decisions = predict_cnnprom_checkpoint(sequences, settings)
    assert scores == pytest.approx(expected_scores, abs=1e-6)
    assert list(decisions) == list(expected_decisions)


def test_the_d3_guard_still_refuses_stem_changes():
    with pytest.raises(ValueError, match="no stem normalization"):
        matched_cnn(CapsPromConfig(decoder_mode="disabled", stem_normalization="batch_fixed"))


def test_the_contract_refuses_another_matching_rule():
    contract = _load(G2A)
    contract["matched_cnn"] = "d3_sensitivity"
    with pytest.raises(ValueError, match="d3_primary"):
        g3_final.training_adjust(contract)


@pytest.mark.parametrize("stage_name, gate", [("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")])
def test_each_release_targets_the_contract_and_opens_its_gate_alone(stage_name, gate):
    release_path = ROOT / f"configs/capsprom_g2a_local_final_v1_{stage_name}_release_v1.yaml"
    release = _load(release_path)
    assert release["scope"]["final_contract_sha256"] == g3_final.sha256_file(G2A)
    assert release["release"]["status"] == "authorized"  # R-850
    stage = g3_final.load_final_stage(G2A, ROOT, check_ledgers=False)
    assert stage.output_root == ROOT / "outputs/capsprom_g2a_local_final_v1"
    stage.gate(gate, release_path)
    other = "final_fits_enabled" if gate == "epoch_selection_enabled" else "epoch_selection_enabled"
    with pytest.raises(ValueError, match="does not open"):
        stage.gate(other, release_path)


def _fake_fit(config, dataset, seed, fold):
    return {"best_validation_mcc": 0.5, "best_epoch": 3 + fold, "epochs_completed": 9,
            "checkpoint_sha256": f"{dataset}-{seed}-{fold}", "run_id": "r"}  # fmt: skip


def test_shards_run_only_their_datasets_and_merge_into_the_full_plan(tmp_path):
    stage = g3_final.load_final_stage(G2A, ROOT, check_ledgers=False)
    datasets = list(stage.study.datasets)
    halves = {tmp_path / "a": datasets[::2], tmp_path / "b": datasets[1::2]}
    for folder, shard in halves.items():
        part = dataclasses.replace(stage, output_root=folder)
        plan = g3_final.run_epoch_selection(part, _fake_fit, datasets=shard)
        done = {j["dataset"] for j in plan["jobs"] if j["status"] in ("completed", "ready_for_final_fit")}
        assert done == set(shard)
    merged_stage = dataclasses.replace(stage, output_root=tmp_path / "main")
    merged = g3_final.merge_shards(merged_stage, {folder / "plan_state.json": shard for folder, shard in halves.items()})
    assert all(j["status"] == "completed" for j in merged["jobs"] if j["stage"] == "inner_fold")
    assert all(j["status"] == "ready_for_final_fit" and j["selected_epoch"] == 5 for j in merged["jobs"] if j["stage"] == "final_fit")
    assert json.loads((tmp_path / "main/plan_state.json").read_text()) == merged
    with pytest.raises(ValueError, match="do not cover"):
        g3_final.merge_shards(merged_stage, {tmp_path / "a/plan_state.json": halves[tmp_path / "a"]})
    with pytest.raises(ValueError, match="outside the study"):
        g3_final.prepare(stage, ROOT, ["not-a-dataset"])


def test_the_shard_map_covers_each_dataset_once_and_keeps_restricted_rows_off_homegpu01():
    shards = _load(ROOT / "configs/capsprom_g2a_local_final_v1_shards_v2.yaml")["shards"]
    listed = [d for shard in shards.values() for d in shard["datasets"]]
    stage = g3_final.load_final_stage(G2A, ROOT, check_ledgers=False)
    assert sorted(listed) == sorted(stage.study.datasets)
    held = set(_load(ROOT / "configs/sparse_capsprom_local_study_v1_search_release_homegpu01_v1.yaml")["scope"]["datasets"])
    for shard in shards.values():
        if shard["host"] == "homegpu01":
            assert set(shard["datasets"]) <= held


@pytest.mark.parametrize("stage_name, gate", [("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")])
def test_each_sharded_release_pins_the_map_and_opens_its_gate_alone(stage_name, gate):
    path = ROOT / f"configs/capsprom_g2a_local_final_v1_sharded_{stage_name}_release_v2.yaml"
    scope = _load(path)["scope"]
    assert scope["shard_map_sha256"] == g3_final.sha256_file(ROOT / scope["shard_map"])
    stage = g3_final.load_final_stage(G2A, ROOT, check_ledgers=False)
    stage.gate(gate, path)


def test_a_shard_fit_reads_only_its_own_materialized_files(monkeypatch):
    from capsprom import g3_local

    seen = []
    monkeypatch.setattr(g3_local, "materialized_files", lambda contract, root, d: seen.append(d) or {})
    stage = g3_final.load_final_stage(G2A, ROOT, check_ledgers=False)
    shard = list(stage.study.datasets)[:2]
    assert set(stage.study.fit(ROOT, device="cpu", datasets=shard).datasets) == set(shard) and seen == shard
