import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "prokaryotic_orig_common_training_v1.yaml"
PINS = (
    ("evaluation_protocol", "evaluation_protocol_sha256"),
    ("dataset_build", "dataset_build_sha256"),
    ("build_audit", "build_audit_sha256"),
    ("eligibility_manifest", "eligibility_manifest_sha256"),
    ("dependency_manifest", "dependency_manifest_sha256"),
    ("homology_grouping", "homology_grouping_sha256"),
)


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _parameters(layers, length=81) -> int:
    model = CnnPromLayered(CnnPromLayeredConfig(layers=tuple(map(tuple, layers)), sequence_length=length))
    return sum(parameter.numel() for parameter in model.parameters())


def test_approved_with_every_execution_gate_closed():
    contract = _load(CONTRACT)
    gates = dict(contract["execution_gates"])
    assert gates.pop("owner_contract_approval") is True
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert gates and not any(gates.values())
    assert _load(CONTRACT)["contract"]["confirmatory_use_enabled"] is False


@pytest.mark.parametrize("path_key,sha_key", PINS)
def test_pinned_configs_match(path_key, sha_key):
    inherits = _load(CONTRACT)["inherits"]
    assert _sha256(ROOT / inherits[path_key]) == inherits[sha_key]


def test_datasets_are_the_eligible_and_built_ones():
    contract = _load(CONTRACT)
    ids = [entry["dataset_id"] for entry in contract["data"]["established"]["datasets"]]
    eligibility = _load(ROOT / contract["inherits"]["eligibility_manifest"])
    eligible = [entry["dataset_id"] for entry in eligibility["datasets"] if entry["decision"] == "eligible"]
    build = _load(ROOT / contract["inherits"]["dataset_build"])
    assert len(ids) == len(set(ids)) == 13
    assert set(ids) == set(eligible) == {entry["dataset_id"] for entry in build["datasets"]}


def test_records_hashes_match_when_data_is_present():
    contract = _load(CONTRACT)
    state = ROOT / contract["inherits"]["build_state"]
    if not state.exists():
        pytest.skip("build v3 data is not on this machine")
    assert _sha256(state) == contract["inherits"]["build_state_sha256"]
    pattern = contract["data"]["established"]["records_path_pattern"]
    for entry in contract["data"]["established"]["datasets"]:
        path = ROOT / pattern.replace("<dataset_id>", entry["dataset_id"])
        assert _sha256(path) == entry["records_sha256"], entry["dataset_id"]


def test_training_rules_follow_evaluation_protocol_v5():
    contract = _load(CONTRACT)
    protocol = _load(ROOT / contract["inherits"]["evaluation_protocol"])
    training = contract["training"]["established"]
    assert training["maximum_epochs"] == protocol["selection"]["maximum_epochs"]
    assert training["patience"] == protocol["selection"]["patience"]
    assert training["epoch_rule"] == protocol["selection"]["neural_epoch_rule"]
    assert contract["seeds"]["established"]["run_seeds"] == protocol["replication"]["stochastic_seeds"]
    partitioning = contract["partitioning"]["established"]
    assert partitioning["inner_folds"] == protocol["selection"]["folds"]
    assert partitioning["inner_fold_seed"] == protocol["selection"]["fold_seed"]


def test_g1_architectures_match_the_baseline_spec():
    g1 = _load(CONTRACT)["models"]["established"]["g1_cnnprom"]
    table2, usual_c1, usual_s1 = g1["configurations"]
    counts = g1["parameters"]
    assert _parameters(table2["dataset_layers"]["cnnprom-prokaryotic-Ecoli"]) == counts["cnnprom_table2_ecoli"]
    assert _parameters(table2["dataset_layers"]["cnnprom-prokaryotic-Bacillus"]) == counts["cnnprom_table2_bacillus"]
    assert usual_c1["layers"] == usual_s1["layers"] == [[200, 21, 2]]
    assert _parameters(usual_c1["layers"]) == counts["cnnprom_usual"]
    assert set(usual_s1["datasets"]) == set(table2["dataset_layers"])


def test_global_g1_is_the_usual_architecture_on_pooled_data():
    established = _load(CONTRACT)["models"]["established"]
    usual = established["g1_cnnprom"]["configurations"][1]
    pooled = established["g1_cnnprom_global"]
    assert pooled["label"] == usual["label"] == "cnnprom_usual"
    assert pooled["layers"] == usual["layers"]
    assert "g1_cnnprom_global_exclusion" in _load(CONTRACT)["models"]["pending"]
