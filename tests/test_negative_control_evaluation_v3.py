import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_negative_control_v3_draft_covers_the_36_datasets_and_stays_blocked() -> None:
    cfg = _load("configs/negative_control_evaluation_v3.yaml")
    meta, inputs = cfg["protocol"], cfg["inputs"]
    exclusion = _load(inputs["exclusion_contract"])

    assert meta["status"] == "approved_execution_blocked"  # R-199
    assert (ROOT / meta["specification"]).exists()
    assert _sha(meta["supersedes"]) == meta["supersedes_sha256"]
    for key in ("eligibility_manifest", "dependency_manifest", "exclusion_contract", "tss_audit", "homology_grouping"):
        assert _sha(inputs[key]) == inputs[f"{key}_sha256"]
    for build in inputs["orig_builds"]:
        assert _sha(build["build"]) == build["sha256"]
    gates = cfg["execution_gates"]
    opened = {"protocol_approved", "seed_and_identity_confirmed", "inventory_complete",
              "regulondb_decision_made", "builder_fixture_tested"}  # R-198, R-199
    assert {k for k, v in gates.items() if v} == opened
    anchor = cfg["positives"]["anchor_limitation_class"]  # R-197
    assert set(anchor) <= {d["dataset_id"] for d in cfg["scope"]["datasets"]} and len(anchor) == 5
    assert sum(v == "no_tss_signature" for v in anchor.values()) == 4

    datasets = cfg["scope"]["datasets"]
    assert [d["dataset_id"] for d in datasets] == [d["dataset_id"] for d in exclusion["scope"]["datasets"]]
    assert len(datasets) == cfg["scope"]["dataset_count"] == 36
    local = {d["dataset_id"] for d in datasets if d["host"] == "local_only_regulondb"}
    assert local == set(cfg["regulondb"]["affected_datasets"]) and len(local) == 2
    assert cfg["positives"]["independent_tss_verification_required"] is False
    assert cfg["positives"]["label_change"] == "never"
    assert cfg["controls"]["selection"]["maximum_gc_count_difference"] == 4
    assert cfg["grouping_and_partitions"]["required_cross_partition_edges"] == 0
    assert cfg["evaluation_use"]["source_negatives_in_pretraining"] == "never"
