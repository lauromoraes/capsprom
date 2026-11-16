import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V6 = "configs/dataset_eligibility_manifest_v6.yaml"


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str | Path) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_manifest_v6_admits_the_recon_identities_with_restricted_use_and_closed_gates() -> None:
    v6 = _load(V6)
    meta, evidence = v6["manifest"], v6["evidence"]
    assert (meta["status"], meta["approval_log"]) == ("reviewed", "R-213")
    assert v6["execution_gates"] == {"pretraining_enabled": False, "zero_shot_use_enabled": False}
    assert _sha(meta["supersedes"]) == meta["supersedes_sha256"]
    for key in ("build", "independent_audit", "inventory"):
        assert _sha(evidence[key]["config"]) == evidence[key]["config_sha256"]
    assert _sha(evidence["protocol"]["contract"]) == evidence["protocol"]["contract_sha256"]
    assert v6["permitted_uses"] == ["pretraining_genomic_gc_matched", "zero_shot_test_panel_secondary"]
    assert "confirmatory_primary_analysis" in v6["not_permitted"]


def test_manifest_v6_entries_follow_build_v3_and_their_source_identities() -> None:
    v6 = _load(V6)
    build = _load(v6["evidence"]["build"]["config"])
    audit = _load(v6["evidence"]["independent_audit"]["config"])
    v5, v4 = _load("configs/dataset_eligibility_manifest_v5.yaml"), _load("configs/dataset_eligibility_manifest_v4.yaml")
    sources = {d["dataset_id"]: d["identity"] for d in [*v4["datasets"], *v5["datasets"]]}
    assert audit["audit"]["build_config_sha256"] == v6["evidence"]["build"]["config_sha256"]
    assert [e["dataset_id"] for e in v6["datasets"]] == [d["dataset_id"] for d in build["datasets"]]
    assert v6["manifest"]["new_identity_count"] == len(v6["datasets"]) == 36
    for entry, spec in zip(v6["datasets"], build["datasets"], strict=True):
        assert entry["identity"] == spec["recon_identity"]
        assert entry["source_identity"] == sources[entry["dataset_id"]]
        assert entry["decision"] == "admitted_pretraining_and_zero_shot_only"
        lost = sum(entry["excluded_by_reason"].values())
        assert entry["pairs"] + lost == entry["positives"] == sum(entry["pairs_by_partition"].values()) + lost
        assert round(lost / entry["positives"], 4) == entry["loss_fraction"]
        assert (entry["loss_fraction"] > 0.05) == any("5% threshold" in x for x in entry["limitations"])
        local = ROOT / build["build"]["output_root"] / entry["identity"] / "build_manifest.json"
        if local.exists():  # outputs are not committed; check whatever this machine holds
            assert _sha(local) == entry["build_manifest_sha256"]
        report = ROOT / audit["audit"]["output_dir"] / f"{entry['identity']}.json"
        if report.exists():
            assert _sha(report) == entry["audit_result_sha256"]
    digests = "".join(sorted(e["audit_result_sha256"] for e in v6["datasets"]))
    assert hashlib.sha256(digests.encode()).hexdigest() == v6["evidence"]["independent_audit"]["results_sha256"]
