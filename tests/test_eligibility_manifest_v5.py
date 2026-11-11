import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str | Path) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_eligibility_manifest_v5_adds_ipro_mp_and_keeps_gates_closed() -> None:
    v5 = _load("configs/dataset_eligibility_manifest_v5.yaml")
    dependency = _load(v5["dependency"]["manifest"])
    cluster = {d["dataset_id"]: d["dependency_cluster_id"] for d in dependency["datasets"]}
    build = _load(v5["evidence"]["build"]["config"])
    meta = v5["manifest"]

    assert (meta["status"], meta["approval_log"]) == ("reviewed", "R-162")
    assert v5["execution_gates"] == {"training_enabled": False, "confirmatory_use_enabled": False}
    assert _sha(meta["supersedes"]) == meta["supersedes_sha256"]
    assert _sha(v5["dependency"]["manifest"]) == v5["dependency"]["manifest_sha256"]
    assert _sha(v5["evidence"]["build"]["config"]) == v5["evidence"]["build"]["config_sha256"]
    assert [d["dataset_id"] for d in v5["datasets"]] == [d["dataset_id"] for d in build["datasets"]]
    assert meta["new_dataset_count"] == 23 and meta["proposed_eligible_dataset_count"] == 36
    assert (meta["primary_scope_new"], meta["sensitivity_scope_new"]) == (17, 6)
    for entry in v5["datasets"]:
        assert entry["dependency_cluster"] == cluster[entry["dataset_id"]]
        assert entry["identity"] == f"{entry['dataset_id']}.orig-common-v1"
        manifest = ROOT / build["output_root"] / entry["dataset_id"] / "build_manifest.json"
        if manifest.exists():
            assert _sha(manifest) == entry["build_manifest_sha256"]
    primary = {e["dependency_cluster"] for e in v5["datasets"] if e["analysis_scope"] == "primary"}
    assert primary <= set(v5["dependency"]["clusters_primary"])
    assert v5["dependency"]["cluster_count_primary"] == len(v5["dependency"]["clusters_primary"]) == 24


def test_evaluation_protocol_v6_binds_the_v5_manifests_and_stays_blocked() -> None:
    v6 = _load("configs/evaluation_protocol_v6.yaml")
    scope = v6["scope"]

    assert (v6["protocol"]["status"], v6["protocol"]["approval_log"]) == ("design_approved_execution_blocked", "R-162")
    assert _sha(v6["protocol"]["supersedes"]) == v6["protocol"]["supersedes_sha256"]
    assert scope["eligibility_manifest"] == "configs/dataset_eligibility_manifest_v5.yaml"
    assert _sha(scope["dependency_manifest"]) == scope["dependency_manifest_sha256"]
    assert scope["dataset_builds"] == ["configs/grouped_domain_window_build_v3.yaml", "configs/grouped_domain_window_build_v6.yaml"]
    assert v6["data_audit"]["cross_dataset_dependency_audit"]["record_level_cross_dataset_exclusion"] == "required_before_confirmatory_use"
    assert v6["comparison"]["across_datasets"]["minimum_clusters_for_inference"] == 10
    assert not any(v6["execution_gates"].values())
