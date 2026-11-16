import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_exclusion_v3_repins_the_inputs_and_opens_only_the_preparation_gates() -> None:
    v2 = _load("configs/cross_dataset_neighbor_exclusion_v2.yaml")
    v3 = _load("configs/cross_dataset_neighbor_exclusion_v3.yaml")
    inputs = v3["inputs"]

    assert (v3["protocol"]["status"], v3["protocol"]["approval_log"]) == ("design_approved_execution_blocked", "R-214")
    assert _sha(v3["protocol"]["supersedes"]) == v3["protocol"]["supersedes_sha256"]
    for key in ("eligibility_manifest", "dependency_manifest", "evaluation_protocol", "homology_grouping"):
        assert _sha(inputs[key]) == inputs[f"{key}_sha256"]
    recon = inputs["recon_builds"]
    assert _sha(recon["build"]) == recon["sha256"] and _sha(recon["audit"]) == recon["audit_sha256"]
    assert _load(recon["audit"])["audit"]["build_config_sha256"] == recon["sha256"]

    eligibility = _load(inputs["eligibility_manifest"])
    assert eligibility["manifest"]["status"] == "reviewed"
    assert [d["identity"] for d in eligibility["datasets"]] == [d["recon_identity"] for d in _load(recon["build"])["datasets"]]
    assert {d["dataset_id"] for d in eligibility["datasets"]} == {d["dataset_id"] for d in v3["scope"]["datasets"]}

    opened = {"design_approved", "shared_source_pairs_confirmed", "pretraining_fold_construction_approved",
              "negative_control_protocol_successor_approved", "recon_builds_complete", "interface_fixture_validated",
              "search_enabled"}  # R-216
    assert {gate for gate, value in v3["gates"].items() if value} == opened
    assert set(v3["gates"]) == set(v2["gates"])

    # Same design: everything except the protocol header, the inputs, the two confirmed statuses, and the gates.
    for key in set(v2) - {"protocol", "inputs", "gates", "exclusion", "pretraining_selection"}:
        assert v3[key] == v2[key], key
    for section, field in (("exclusion", "shared_source_pool"), ("pretraining_selection", "construction_status")):
        assert {k: v for k, v in v3[section].items() if k != field} == {k: v for k, v in v2[section].items() if k != field}
    assert v3["exclusion"]["shared_source_pool"]["declared_cross_cluster_pairs"] == []
