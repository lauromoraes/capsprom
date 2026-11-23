import hashlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
V6 = "configs/dataset_eligibility_manifest_v6.yaml"
V7 = "configs/dataset_eligibility_manifest_v7.yaml"
RECON = "configs/prokaryotic_recon_training_v1.yaml"
EUK = "configs/eukaryotic_evaluation_protocol_v1.yaml"


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_manifest_v7_only_adds_one_use_to_the_v6_identities() -> None:
    v6, v7 = _load(V6), _load(V7)
    assert (v7["manifest"]["status"], v7["manifest"]["approval_log"]) == ("reviewed", "R-260")
    assert _sha(v7["manifest"]["supersedes"]) == v7["manifest"]["supersedes_sha256"]
    added = [use for use in v7["permitted_uses"] if use not in v6["permitted_uses"]]
    assert added == ["global_configuration_recon_secondary"]
    assert v7["not_permitted"] == v6["not_permitted"]
    pairs = [(e["dataset_id"], e["identity"]) for e in v6["datasets"]]
    assert [(e["dataset_id"], e["identity"]) for e in v7["datasets"]] == pairs
    assert not any(v7["execution_gates"].values())


def test_recon_contract_pins_the_v6_build_manifests_with_closed_gates() -> None:
    contract, v6 = _load(RECON), _load(V6)
    assert (contract["contract"]["status"], contract["contract"]["approval_log"]) == ("design_approved_execution_blocked", "R-260")
    assert _sha(contract["inherits"]["eligibility_manifest"]) == contract["inherits"]["eligibility_manifest_sha256"]
    gates = dict(contract["execution_gates"])
    assert gates.pop("owner_contract_approval") is True
    assert gates and not any(gates.values())
    entries = contract["data"]["established"]["datasets"]
    source = {e["identity"]: e for e in v6["datasets"]}
    assert [e["identity"] for e in entries] == list(source)
    for entry in entries:
        assert entry["build_manifest_sha256"] == source[entry["identity"]]["build_manifest_sha256"]
        scope = source[entry["identity"]]["source_analysis_scope"]
        assert entry["analysis_scope"] == ("sensitivity" if scope == "sensitivity" else "primary")
    assert sum(e["analysis_scope"] == "primary" for e in entries) == 30


@pytest.mark.parametrize(
    "path_key,sha_key",
    [
        ("base_eligibility_manifest", "base_eligibility_manifest_sha256"),
        ("orig_common_training", "orig_common_training_sha256"),
        ("evaluation_protocol", "evaluation_protocol_sha256"),
        ("dependency_manifest", "dependency_manifest_sha256"),
        ("recon_build", "recon_build_sha256"),
        ("recon_audit", "recon_audit_sha256"),
        ("exclusion_contract", "exclusion_contract_sha256"),
        ("residual_audit_release", "residual_audit_release_sha256"),
    ],
)
def test_recon_contract_pins_match(path_key: str, sha_key: str) -> None:
    inherits = _load(RECON)["inherits"]
    assert _sha(inherits[path_key]) == inherits[sha_key]


def test_recon_contract_reuses_the_orig_common_training_rules() -> None:
    recon, source = _load(RECON), _load("configs/prokaryotic_orig_common_training_v2.yaml")
    assert recon["seeds"]["established"]["run_seeds"] == source["seeds"]["established"]["run_seeds"]
    for key in ("epoch_rule", "maximum_epochs", "patience", "final_fit"):
        assert recon["training"]["established"][key] == source["training"]["established"][key]


def test_eukaryotic_protocol_pins_its_inputs_with_closed_gates() -> None:
    protocol = _load(EUK)
    meta, ids = protocol["protocol"], protocol["identities"]
    assert (meta["status"], meta["approval_log"]) == ("design_approved_execution_blocked", "R-260")
    assert _sha(meta["replaces_for_eukaryotic_datasets"]) == meta["replaces_sha256"]
    for key in ("primary", "matched_reference"):
        assert _sha(ids[key]["build"]) == ids[key]["build_sha256"]
    assert _sha(ids["homology_grouping"]) == ids["homology_grouping_sha256"]
    evaluation = protocol["evaluation"]
    assert _sha(evaluation["covariates_spec"]) == evaluation["covariates_spec_sha256"]
    build = _load(ids["matched_reference"]["build"])
    assert [d["dataset_id"] for d in protocol["scope"]["datasets"]] == [d["dataset_id"] for d in build["datasets"]]
    assert len({d["cluster"] for d in protocol["scope"]["datasets"]}) == protocol["scope"]["dependency_clusters"] == 3
    assert protocol["scope"]["holm_families"] == "none"
    gates = dict(protocol["execution_gates"])
    assert gates.pop("owner_protocol_approval") is True
    assert gates and not any(gates.values())
