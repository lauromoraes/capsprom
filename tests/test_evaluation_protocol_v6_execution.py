"""The execution successor of evaluation protocol v6 (DEP-6, R-292)."""

from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file

SUCCESSOR = Path("configs/evaluation_protocol_v6_execution_v1.yaml")
V6 = Path("configs/evaluation_protocol_v6.yaml")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_successor_pins_v6_and_covers_every_v6_gate() -> None:
    successor = _load(SUCCESSOR)
    protocol = successor["protocol"]
    assert protocol["executes_sha256"] == sha256_file(Path(protocol["executes"])) == sha256_file(V6)
    assert protocol["inference_rules_changed"] is False
    v6_gates = set(_load(V6)["execution_gates"])
    assert set(successor["gate_evidence"]) == v6_gates
    assert v6_gates < set(successor["execution_gates"])


def test_evidence_hashes_match_the_files_they_name() -> None:
    evidence = _load(SUCCESSOR)["gate_evidence"]
    pins = {
        ("eligibility_manifest_v5_approved", "sha256"): "configs/dataset_eligibility_manifest_v5.yaml",
        ("dependency_manifest_complete", "sha256"): "configs/dataset_dependency_manifest_v5.yaml",
        ("grouped_domain_window_build_v3_complete", "build_sha256"): "configs/grouped_domain_window_build_v3.yaml",
        ("grouped_domain_window_build_v3_complete", "audit_sha256"): "configs/grouped_build_v3_audit_v1.yaml",
        ("grouped_domain_window_build_v6_complete", "build_sha256"): "configs/grouped_domain_window_build_v6.yaml",
        ("grouped_domain_window_build_v6_complete", "audit_sha256"): "configs/grouped_build_v6_audit_v1.yaml",
        ("record_level_cross_dataset_exclusion_complete", "contract_sha256"): "configs/cross_dataset_neighbor_exclusion_v3.yaml",
        ("source_label_semantics_review_complete", "audit_sha256"): "docs/source_label_semantics_audit.md",
        ("statistical_aggregation_fixture_validated", "report_sha256"): "docs/statistical_aggregation_fixture_report.md",
    }
    for (gate, key), path in pins.items():
        assert evidence[gate][key] == sha256_file(Path(path)), (gate, key)
    for record in evidence["record_level_cross_dataset_exclusion_complete"]["records"]:
        assert Path(record).is_dir(), record
    v6 = _load(V6)
    assert evidence["eligibility_manifest_v5_approved"]["sha256"] == sha256_file(Path(v6["scope"]["eligibility_manifest"]))
    assert evidence["dependency_manifest_complete"]["sha256"] == v6["scope"]["dependency_manifest_sha256"]


def test_every_eligible_dataset_has_a_cluster_and_every_ipro_mp_dataset_passes_e6() -> None:
    eligibility = Path("configs/dataset_eligibility_manifest_v5.yaml").read_text(encoding="utf-8")
    assert eligibility.count("E6: pass") == 23
    training = _load(Path("configs/prokaryotic_orig_common_training_v2.yaml"))
    datasets = [item["dataset_id"] for item in training["data"]["established"]["datasets"]]
    assert len(datasets) == 36
    dependency = _load(Path("configs/dataset_dependency_manifest_v5.yaml"))
    clusters = {}

    def walk(node):
        if isinstance(node, dict):
            if "dataset_id" in node and "dependency_cluster_id" in node:
                clusters[node["dataset_id"]] = node["dependency_cluster_id"]
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(dependency)
    assert all(dataset in clusters for dataset in datasets)


def test_approval_opens_the_evidenced_gates_and_keeps_ranking_and_test_closed() -> None:
    successor = _load(SUCCESSOR)
    protocol = successor["protocol"]
    assert protocol["status"] == "approved_execution_gates_set"
    assert (protocol["approved_by"], protocol["approval_log"]) == ("project_owner", "R-293")
    gates = successor["execution_gates"]
    assert gates["owner_approval"] is True
    assert gates["confirmatory_ranking_enabled"] is False
    assert gates["test_evaluation_enabled"] is False
    for gate, item in successor["gate_evidence"].items():
        assert gates[gate] is item["proposed"], gate
    detail = successor["statistical_detail"]["below_minimum_interval"]
    assert detail["implementation"] == "capsprom.statistical_comparison.cluster_median_bootstrap_interval"


def test_version_2_opens_only_the_test_gate_of_version_1() -> None:
    v1, v2 = _load(SUCCESSOR), _load(Path("configs/evaluation_protocol_v6_execution_v2.yaml"))
    assert v2["protocol"]["test_evaluation_approval_log"] == "R-840"
    assert v2["execution_gates"] == {**v1["execution_gates"], "test_evaluation_enabled": True}
    assert v2["execution_gates"]["confirmatory_ranking_enabled"] is False
    for key in ("statistical_detail", "gate_evidence"):
        assert v2[key] == v1[key], key
    assert {k: v for k, v in v2["protocol"].items() if k in v1["protocol"] and k not in ("version", "status")} == {
        k: v for k, v in v1["protocol"].items() if k not in ("version", "status")}
