import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_exclusion_v2_matches_the_v5_manifests_and_stays_blocked() -> None:
    v2 = _load("configs/cross_dataset_neighbor_exclusion_v2.yaml")
    inputs, scope = v2["inputs"], v2["scope"]
    eligibility = _load(inputs["eligibility_manifest"])
    dependency = _load(inputs["dependency_manifest"])
    cluster = {d["dataset_id"]: d["dependency_cluster_id"] for d in dependency["datasets"]}

    assert (v2["protocol"]["status"], v2["protocol"]["approval_log"]) == ("design_approved_execution_blocked", "R-188")
    assert (ROOT / v2["protocol"]["specification"]).exists()
    assert _sha(v2["protocol"]["supersedes"]) == v2["protocol"]["supersedes_sha256"]
    for key in ("eligibility_manifest", "dependency_manifest", "evaluation_protocol", "homology_grouping"):
        assert _sha(inputs[key]) == inputs[f"{key}_sha256"]
    for build in inputs["orig_builds"]:
        assert _sha(build["build"]) == build["sha256"]
    gates = dict(v2["gates"])
    assert gates.pop("design_approved") is True
    assert not any(gates.values())

    datasets = scope["datasets"]
    assert len(datasets) == scope["dataset_count"] == 36
    assert {d["dataset_id"] for d in eligibility["datasets"]} <= {d["dataset_id"] for d in datasets}
    for entry in datasets:
        assert entry["dependency_cluster_id"] == cluster[entry["dataset_id"]]
    primary = [d for d in datasets if d["analysis_scope"] == "primary"]
    assert len(primary) == scope["primary_targets"] == 30
    assert sorted({d["dependency_cluster_id"] for d in primary}) == scope["primary_clusters"]
    assert scope["primary_clusters"] == sorted(eligibility["dependency"]["clusters_primary"])
    assert len(scope["primary_clusters"]) == scope["primary_cluster_count"] == 24
    assert v2["exclusion"]["test_partitions_in_pool"] == "never"
    assert v2["exclusion"]["source_negatives_in_pool"] == "never"
    assert v2["sensitivity"]["tier_2"]["seeds"] == [42, 43, 44]
    assert v2["sensitivity"]["tier_2"]["pool_change_rule"]["retrain_if_pool_change_fraction_above"] == 0.01
