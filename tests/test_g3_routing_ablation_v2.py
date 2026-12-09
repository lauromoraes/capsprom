"""Routing ablation (E8) at the G3 refit v3 locks: configs/capsprom_g3_routing_ablation_v2.yaml."""

import json
import random
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import g3_final, g3_test
from capsprom.canonical_neural import _canonical_training_config
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
U = ROOT / "configs/capsprom_g3_routing_ablation_v2.yaml"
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
    u, v3 = _load(U), _load(V3)
    assert u["changes_from_v1"].keys() == v3["changes_from_v1"].keys()
    for key in ("vote_scaling", "learning_rate", "class_bias"):
        assert u["changes_from_v1"][key].split()[0] == v3["changes_from_v1"][key].split()[0]
    assert u["epoch_selection"]["seeds"] == v3["epoch_selection"]["seeds"]
    for key in ("maximum_epochs", "patience"):
        assert u["epoch_selection"][key] == v3["epoch_selection"][key]
    for key in ("study_contract", "lock_record", "training_contract", "materialization_record"):
        assert u["inherits"][f"{key}_sha256"] == v3["inherits"][f"{key}_sha256"]
    assert u["inherits"]["g3_counterpart_sha256"] == g3_final.sha256_file(V3)
    assert [gate for gate, open_ in u["execution_gates"].items() if open_] == ["owner_contract_approval"]


def test_the_adjust_changes_only_the_routing_of_each_v3_lock(tmp_path):
    for _, lock in list(_locks().items())[:4]:
        v3 = _settings(lock["config"], V3, tmp_path / "v3")
        u = _settings(lock["config"], U, tmp_path / "u")
        assert v3.capsule.routing_mode == "dynamic" and u.capsule.routing_mode == "uniform"
        assert u.capsule.__class__(**{**vars(u.capsule), "routing_mode": "dynamic"}) == v3.capsule
        assert u.learning_rate == v3.learning_rate and u.batch_size == v3.batch_size
        counts = [sum(p.numel() for p in build_neural_model(s).parameters() if p.requires_grad) for s in (v3, u)]
        assert counts[0] == counts[1]  # same weights; only the coupling changes


def test_the_contract_refuses_another_routing_and_a_swap_together():
    contract = _load(U)
    contract["routing_ablation"] = "dynamic"
    with pytest.raises(ValueError, match="uniform"):
        g3_final.training_adjust(contract)
    contract = _load(U)
    contract["matched_cnn"] = "d3_primary"
    with pytest.raises(ValueError, match="not both"):
        g3_final.training_adjust(contract)


def test_the_test_predictor_rebuilds_the_uniform_arm(tmp_path, monkeypatch):
    from capsprom import neural_training

    config = next(iter(_locks().values()))["config"]
    adjust = g3_final.training_adjust(_load(U))
    settings = _settings(config, U, tmp_path)
    torch.manual_seed(0)
    torch.save({"model_state": build_neural_model(settings).state_dict()}, settings.checkpoint_path)
    built = []
    real = neural_training.build_neural_model
    monkeypatch.setattr(neural_training, "build_neural_model", lambda s: built.append(s) or real(s))
    rng = random.Random(1)
    sequences = ["".join(rng.choice("ACGT") for _ in range(81)) for _ in range(5)]
    scores = g3_test.checkpoint_predictor(TRAINING, device="cpu", adjust=adjust)(
        settings.checkpoint_path, config, 13, sequences)
    assert len(scores) == 5 and all(0.0 <= s <= 1.0 for s in scores)
    assert [s.capsule.routing_mode for s in built] == ["uniform"]


@pytest.mark.parametrize("stage_name, gate", [("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")])
def test_each_release_targets_the_contract_and_opens_its_gate_alone(stage_name, gate):
    release_path = ROOT / f"configs/capsprom_g3_routing_ablation_v2_{stage_name}_release_v1.yaml"
    release = _load(release_path)
    assert release["scope"]["final_contract_sha256"] == g3_final.sha256_file(U)
    assert release["release"]["status"] == "authorized"  # R-864
    stage = g3_final.load_final_stage(U, ROOT, check_ledgers=False)
    assert stage.output_root == ROOT / "outputs/capsprom_g3_routing_ablation_v2"
    stage.gate(gate, release_path)
    other = "final_fits_enabled" if gate == "epoch_selection_enabled" else "epoch_selection_enabled"
    with pytest.raises(ValueError, match="does not open"):
        stage.gate(other, release_path)


def test_the_test_release_pins_the_contract_and_the_final_release_and_opens_only_the_test_gate():
    release_path = ROOT / "configs/capsprom_g3_routing_ablation_v2_test_release_v1.yaml"
    scope = _load(release_path)["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(U)
    final = ROOT / "configs/capsprom_g3_routing_ablation_v2_final_release_v1.yaml"
    assert scope["final_fit_release_sha256"] == g3_final.sha256_file(final)
    assert scope["device"].split()[0] == "cpu"  # R-870: both GPUs busy, the GPU is not touched
    stage = g3_final.load_final_stage(U, ROOT, check_ledgers=False)
    stage.gate("test_evaluation_enabled", release_path)
    for other in ("epoch_selection_enabled", "final_fits_enabled"):
        with pytest.raises(ValueError, match="does not open"):
            stage.gate(other, release_path)
