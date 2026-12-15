"""Token-representation ablation (E9) at the G3 refit v3 locks: configs/capsprom_g3_token_ablation_a*_v1.yaml."""

import json
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import g3_final
from capsprom.canonical_neural import _canonical_training_config
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
TABLE = ROOT / "data/raw/references/normalized-dinuc.tsv"
TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
ARMS = {"a1": "capsprom_embed_k1", "a2": "capsprom_embed_k2", "a3": "capsprom_physchem_dinuc"}


def _contract(key: str) -> Path:
    return ROOT / f"configs/capsprom_g3_token_ablation_{key}_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _settings(config: dict, contract: dict, job: Path):
    base = _canonical_training_config(model_contract("capsprom", config, TRAINING), 13, job)
    return g3_final.training_adjust(contract)(base)


def _needs_table(key: str) -> None:
    if key == "a3" and not TABLE.exists():
        pytest.skip("the property table is raw data, absent on this host")


@pytest.mark.parametrize("key", ARMS)
def test_the_contract_keeps_every_v3_setting_and_pairs_by_seed(key):
    arm, v3 = _load(_contract(key)), _load(V3)
    for k in ("vote_scaling", "learning_rate", "class_bias"):
        assert arm["changes_from_v1"][k].split()[0] == v3["changes_from_v1"][k].split()[0]
    assert arm["token_arm"]["model_name"] == ARMS[key]
    assert arm["epoch_selection"]["seeds"] == v3["epoch_selection"]["seeds"]
    for k in ("study_contract", "lock_record", "training_contract", "materialization_record"):
        assert arm["inherits"][f"{k}_sha256"] == v3["inherits"][f"{k}_sha256"]
    assert arm["inherits"]["g3_counterpart_sha256"] == g3_final.sha256_file(V3)
    assert [gate for gate, open_ in arm["execution_gates"].items() if open_] == ["owner_contract_approval"]


@pytest.mark.parametrize("key", ARMS)
def test_the_arm_keeps_the_adjusted_lock_and_changes_only_the_input(key, tmp_path):
    _needs_table(key)
    for lock in list(json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"].values())[:3]:
        v3 = _settings(lock["config"], _load(V3), tmp_path / "v3")
        arm = _settings(lock["config"], _load(_contract(key)), tmp_path / key)
        assert arm.model_name == ARMS[key] and arm.capsule == v3.capsule  # F1 and SB2 kept
        assert arm.capsule.vote_scaling == "inverse_sqrt" and arm.capsule.class_bias == "learned"
        assert arm.learning_rate == v3.learning_rate and arm.batch_size == v3.batch_size
        model = build_neural_model(arm)
        assert model.trunk.config.vote_scaling == "inverse_sqrt" and model.trunk.config.class_bias == "learned"
        scores = model(torch.eye(4)[torch.randint(0, 4, (3, 81))]).scores
        assert scores.shape == (3, 2)


def test_the_contract_refuses_a_second_change_and_an_unknown_arm():
    contract = _load(_contract("a2"))
    contract["routing_ablation"] = "uniform"
    with pytest.raises(ValueError, match="not both"):
        g3_final.training_adjust(contract)
    contract = _load(_contract("a2"))
    contract["token_arm"]["model_name"] = "capsprom_branch_capsule"  # a branch model, not a token layer
    with pytest.raises(ValueError, match="model_name"):
        g3_final.training_adjust(contract)


def test_the_fast_a2_equals_a2_at_every_lock(tmp_path):
    """F1 and SB2 included: same parameters; scores and gradients equal up to summation order (float64)."""

    slow, fast = _load(_contract("a2")), _load(_contract("a2"))
    fast["token_arm"]["model_name"] = "capsprom_embed_k2_fast"
    for lock in json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"].values():
        one_hot = torch.eye(4, dtype=torch.float64)[torch.randint(0, 4, (4, 81))]
        results = []
        for contract in (slow, fast):
            torch.manual_seed(3)
            model = build_neural_model(_settings(lock["config"], contract, tmp_path / "job")).double()
            assert model.trunk.digit_capsules.class_bias.requires_grad
            scores = model(one_hot).scores
            scores[:, 1].sum().backward()
            results.append((model.state_dict(), scores, [p.grad for p in model.parameters()]))
        (a, scores_a, grads_a), (b, scores_b, grads_b) = results
        assert a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)
        assert torch.allclose(scores_a, scores_b, rtol=1e-10, atol=1e-12)
        assert all(torch.allclose(x, y, rtol=1e-9, atol=1e-12) for x, y in zip(grads_a, grads_b, strict=True))


@pytest.mark.parametrize("version", ["v1", "v2"])  # v2 moves the arms to bioserver03
@pytest.mark.parametrize("key", ARMS)
@pytest.mark.parametrize("stage_name, gate", [("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")])
def test_each_release_targets_its_contract_and_opens_its_gate_alone(key, stage_name, gate, version):
    release_path = ROOT / f"configs/capsprom_g3_token_ablation_{key}_v1_{stage_name}_release_{version}.yaml"
    release = _load(release_path)
    assert release["scope"]["final_contract_sha256"] == g3_final.sha256_file(_contract(key))
    assert release["release"]["status"] == "authorized"  # R-867
    stage = g3_final.load_final_stage(_contract(key), ROOT, check_ledgers=False)
    assert stage.output_root == ROOT / f"outputs/capsprom_g3_token_ablation_{key}_v1"
    stage.gate(gate, release_path)
    other = "final_fits_enabled" if gate == "epoch_selection_enabled" else "epoch_selection_enabled"
    with pytest.raises(ValueError, match="does not open"):
        stage.gate(other, release_path)


def _leaves(node, path=()):
    if isinstance(node, dict):
        return {k: v for key, child in node.items() for k, v in _leaves(child, (*path, key)).items()}
    return {path: node}


def test_a2_v2_changes_only_the_stem_implementation_and_each_release_opens_its_gate_alone():
    v1, v2 = _leaves(_load(_contract("a2"))), _leaves(_load(ROOT / "configs/capsprom_g3_token_ablation_a2_v2.yaml"))
    changed = {p for p in v1.keys() | v2.keys() if v1.get(p) != v2.get(p)}
    assert {p for p in changed if p[0] not in ("contract", "execution", "cost_estimate", "execution_gates")} == {
        ("token_arm", "model_name")}
    path = ROOT / "configs/capsprom_g3_token_ablation_a2_v2.yaml"
    stage = g3_final.load_final_stage(path, ROOT, check_ledgers=False)
    assert stage.output_root == ROOT / "outputs/capsprom_g3_token_ablation_a2_v2"
    assert [g for g, open_ in _load(path)["execution_gates"].items() if open_] == ["owner_contract_approval"]
    for name, gate in (("epochs", "epoch_selection_enabled"), ("final", "final_fits_enabled")):
        release_path = ROOT / f"configs/capsprom_g3_token_ablation_a2_v2_{name}_release_v1.yaml"
        release = _load(release_path)
        assert release["scope"]["final_contract_sha256"] == g3_final.sha256_file(path)
        assert release["release"]["status"] == "authorized"
        stage.gate(gate, release_path)
        other = "final_fits_enabled" if name == "epochs" else "epoch_selection_enabled"
        with pytest.raises(ValueError, match="does not open"):
            stage.gate(other, release_path)


@pytest.mark.parametrize("arm, final", [("a1_v1", "v2"), ("a2_v2", "v1"), ("a3_v1", "v2")])
def test_each_test_release_pins_its_contract_and_final_release_and_stays_closed(arm, final):
    base = ROOT / f"configs/capsprom_g3_token_ablation_{arm}"
    contract = base.with_name(base.name + ".yaml")
    release_path = base.with_name(base.name + "_test_release_v1.yaml")
    release = _load(release_path)
    scope = release["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(contract)
    final_release = base.with_name(f"{base.name}_final_release_{final}.yaml")
    assert ROOT / scope["final_fit_release"] == final_release
    assert scope["final_fit_release_sha256"] == g3_final.sha256_file(final_release)
    assert scope["run_folder"].endswith(base.name) and base.name in release["operations"]["command"]
    v3 = _load(ROOT / "configs/capsprom_g3_local_final_v3_test_release_v1.yaml")["scope"]
    for key in ("evaluation_protocol_execution_sha256", "rule_ii_audit_state_sha256", "materialization_record_sha256"):
        assert scope[key] == v3[key]  # scored under the same protocol as G3
    assert release["release"]["status"] == "authorized"  # R-952
    stage = g3_final.load_final_stage(contract, ROOT, check_ledgers=False)
    stage.gate("test_evaluation_enabled", release_path)
    for other in ("epoch_selection_enabled", "final_fits_enabled"):
        with pytest.raises(ValueError, match="does not open"):
            stage.gate(other, release_path)
