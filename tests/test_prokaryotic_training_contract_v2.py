import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.data.common_training import records_path_pattern
from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "prokaryotic_orig_common_training_v2.yaml"
V1 = ROOT / "configs" / "prokaryotic_orig_common_training_v1.yaml"
PINS = (
    ("evaluation_protocol", "evaluation_protocol_sha256"),
    ("eligibility_manifest", "eligibility_manifest_sha256"),
    ("inherited_eligibility_manifest", "inherited_eligibility_manifest_sha256"),
    ("dependency_manifest", "dependency_manifest_sha256"),
    ("homology_grouping", "homology_grouping_sha256"),
)


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_approved_with_every_execution_gate_closed():
    contract = _load(CONTRACT)
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert contract["contract"]["approval_log"] == "R-235"
    gates = dict(contract["execution_gates"])
    assert gates.pop("owner_contract_approval") is True
    assert gates and not any(gates.values())
    assert contract["contract"]["confirmatory_use_enabled"] is False
    assert _sha256(V1) == contract["contract"]["supersedes_sha256"]


@pytest.mark.parametrize("path_key,sha_key", PINS)
def test_pinned_configs_match(path_key, sha_key):
    inherits = _load(CONTRACT)["inherits"]
    assert _sha256(ROOT / inherits[path_key]) == inherits[sha_key]


@pytest.mark.parametrize("build", ["v3", "v6"])
def test_build_pins_match(build):
    pins = _load(CONTRACT)["inherits"]["builds"][build]
    assert _sha256(ROOT / pins["dataset_build"]) == pins["dataset_build_sha256"]
    assert _sha256(ROOT / pins["build_audit"]) == pins["build_audit_sha256"]


def test_datasets_are_the_36_eligible_ones_with_their_scopes():
    contract = _load(CONTRACT)
    entries = contract["data"]["established"]["datasets"]
    ids = [entry["dataset_id"] for entry in entries]
    assert len(ids) == len(set(ids)) == 36
    v4 = _load(ROOT / contract["inherits"]["inherited_eligibility_manifest"])
    v5 = _load(ROOT / contract["inherits"]["eligibility_manifest"])
    eligible_v4 = {e["dataset_id"] for e in v4["datasets"] if e["decision"] == "eligible"}
    eligible_v5 = {e["dataset_id"]: e for e in v5["datasets"] if e["decision"] == "eligible"}
    assert {e["dataset_id"] for e in entries if e["build"] == "v3"} == eligible_v4
    assert {e["dataset_id"] for e in entries if e["build"] == "v6"} == set(eligible_v5)
    for entry in entries:
        expected = eligible_v5[entry["dataset_id"]]["analysis_scope"] if entry["build"] == "v6" else "primary"
        assert entry["analysis_scope"] == expected
    assert sum(entry["analysis_scope"] == "primary" for entry in entries) == 30


def test_v3_entries_equal_the_v1_contract():
    v1 = {e["dataset_id"]: e for e in _load(V1)["data"]["established"]["datasets"]}
    for entry in _load(CONTRACT)["data"]["established"]["datasets"]:
        if entry["build"] == "v3":
            assert entry["records_sha256"] == v1[entry["dataset_id"]]["records_sha256"]
            assert entry["collection_id"] == v1[entry["dataset_id"]]["collection_id"]


def test_records_hashes_match_when_data_is_present():
    contract = _load(CONTRACT)
    data = contract["data"]["established"]
    for build, pins in contract["inherits"]["builds"].items():
        state = ROOT / pins["build_state"]
        if not state.exists():
            pytest.skip(f"build {build} data is not on this machine")
        assert _sha256(state) == pins["build_state_sha256"]
    for entry in data["datasets"]:
        path = ROOT / records_path_pattern(data, entry).replace("<dataset_id>", entry["dataset_id"])
        assert _sha256(path) == entry["records_sha256"], entry["dataset_id"]


def test_training_rules_follow_evaluation_protocol_v6():
    contract = _load(CONTRACT)
    protocol = _load(ROOT / contract["inherits"]["evaluation_protocol"])
    training = contract["training"]["established"]
    assert training["maximum_epochs"] == protocol["selection"]["maximum_epochs"]
    assert training["patience"] == protocol["selection"]["patience"]
    assert training["epoch_rule"] == protocol["selection"]["neural_epoch_rule"]
    assert contract["seeds"]["established"]["run_seeds"] == protocol["replication"]["stochastic_seeds"]
    assert contract["partitioning"]["established"]["inner_folds"] == protocol["selection"]["folds"]


def test_g1_covers_every_dataset_and_counts_fits():
    contract = _load(CONTRACT)
    g1 = contract["models"]["established"]["g1_cnnprom"]
    ids = {e["dataset_id"] for e in contract["data"]["established"]["datasets"]}
    table2 = set(g1["configurations"][0]["dataset_layers"])
    assert table2 <= ids and len(table2) == 2
    pairs = len(table2) + (len(ids) - len(table2)) + len(g1["configurations"][2]["datasets"])
    assert pairs == 38
    assert contract["training"]["proposed"]["g1_planned_fits"].startswith(str(pairs * 10 * 6))
    usual = CnnPromLayered(CnnPromLayeredConfig(layers=((200, 21, 2),), sequence_length=81))
    assert sum(p.numel() for p in usual.parameters()) == g1["parameters"]["cnnprom_usual"]
    assert "g1_cnnprom_global" not in contract["models"]["established"]


def test_materialization_release_targets_this_contract_and_is_closed(tmp_path):
    from capsprom.data.common_training import check_materialization_release

    path = ROOT / "configs" / "prokaryotic_orig_common_training_v2_materialization_release_v1.yaml"
    release = _load(path)
    assert release["scope"]["training_contract_sha256"] == _sha256(CONTRACT)
    gates = dict(release["execution_gates"])
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert not any(gates.values())
        with pytest.raises(ValueError, match="does not open"):
            check_materialization_release(path, _sha256(CONTRACT))
        release["execution_gates"]["materialization_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        check_materialization_release(opened, _sha256(CONTRACT))
    else:
        assert gates.pop("materialization_enabled") is True
        assert not any(gates.values())
        check_materialization_release(path, _sha256(CONTRACT))
