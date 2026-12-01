import csv
import re
from pathlib import Path

import pytest
import yaml

from capsprom.data.dependency import (
    audit_cross_dataset_dependency,
    audit_named_sequence_dependencies,
)


def _write(path: Path, rows: list[tuple[str, int]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["sequence", "label"])
        writer.writerows(rows)


def test_cross_dataset_dependency_audit_counts_label_directions(tmp_path: Path) -> None:
    _write(tmp_path / "source-a-p-1-n-1-train.csv", [("AAAA", 0), ("CCCC", 1)])
    _write(tmp_path / "source-a-p-1-n-1-test.csv", [("GGGG", 0), ("TTTT", 1)])
    _write(tmp_path / "source-b-p-1-n-1-train.csv", [("AAAA", 1), ("CCCC", 1)])
    _write(tmp_path / "source-b-p-1-n-1-test.csv", [("ACGT", 0), ("TGCA", 1)])

    report = audit_cross_dataset_dependency(tmp_path)

    assert report["dataset_count"] == 2
    assert report["overlapping_pair_count"] == 1
    assert report["overlaps"] == [
        {
            "left_dataset_id": "source-a",
            "right_dataset_id": "source-b",
            "total": 2,
            "same_label_0": 0,
            "same_label_1": 1,
            "left_0_right_1": 1,
            "left_1_right_0": 0,
        }
    ]


def test_named_dependency_audit_is_reverse_complement_invariant() -> None:
    report = audit_named_sequence_dependencies(
        {
            "left": {0: {"A" * 81}, 1: {"C" * 81}},
            "right": {0: {"G" * 81}, 1: {"T" * 81}},
        }
    )

    assert report["overlapping_pair_count"] == 1
    assert report["overlaps"][0]["left_0_right_1"] == 1
    assert report["overlaps"][0]["left_1_right_0"] == 1


def test_dependency_manifest_covers_the_canonical_contract() -> None:
    root = Path(__file__).parents[1]
    if not (root / "data/processed/assembled_datasets/intra_regenerated_v3_strict_dna").exists():
        pytest.skip("assembled datasets are local data, not in git")
    manifest = yaml.safe_load(
        (root / "configs/dataset_dependency_manifest_v1.yaml").read_text()
    )
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v2.yaml").read_text()
    )
    manifest_ids = [row["dataset_id"] for row in manifest["datasets"]]
    contract_ids = contract["protocol"]["dataset_ids"]
    file_ids = sorted(
        re.sub(r"-p-\d+-n-\d+-train$", "", path.stem)
        for path in (
            root / "data/processed/assembled_datasets/intra_regenerated_v3_strict_dna"
        ).glob("*-train.csv")
    )

    assert len(manifest_ids) == len(set(manifest_ids)) == 26
    assert sorted(manifest_ids) == sorted(contract_ids) == file_ids
    assert manifest["manifest"]["status"] == "provisional_requires_source_lineage_review"
    assert manifest["manifest"]["exact_overlap_audit"]["overlapping_pair_count"] == 8
    assert len(manifest["observed_exact_overlaps"]) == 8
    assert all(row["dependency_cluster_id"] for row in manifest["datasets"])


def test_fifty_epoch_contract_is_new_and_fully_blocked() -> None:
    root = Path(__file__).parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v2.yaml").read_text()
    )
    policy = yaml.safe_load(
        (root / "configs/capsprom_future_campaign_release_policy_v2.yaml").read_text()
    )

    assert contract["training"]["maximum_epochs"] == 50
    assert contract["training"]["patience"] == 15
    assert contract["execution_gates"]["canonical_jobs_enabled"] is False
    assert contract["execution_gates"]["final_fits_enabled"] is False
    assert contract["execution_gates"]["external_test_enabled"] is False
    assert policy["scope"]["previous_30_epoch_folds_reusable"] is False
    assert policy["budget"]["restart_every_fold_from_epoch_one"] is True
    assert all(value is False for value in policy["execution_gates"].values())


def test_cross_dataset_pair_counts_and_cluster_proposal():
    from capsprom.data.dependency import cross_dataset_pair_counts, propose_clusters

    dataset_of = {"a1": "A", "a2": "A", "b1": "B", "c1": "C"}
    label_of = {"a1": 1, "a2": 0, "b1": 1, "c1": 1}
    sequence_of = {"a1": "AACG", "a2": "TTTT", "b1": "CGTT", "c1": "GGGG"}  # b1 is the reverse complement of a1
    counts = cross_dataset_pair_counts(dataset_of, label_of, sequence_of, {("a2", "c1"), ("a1", "a2")})
    assert counts[("A", "B")] == {"left_records": 1, "right_records": 1, "left_exact": 1, "right_exact": 1,
                                  "same_label_pairs": 1, "opposite_label_pairs": 0}
    assert counts[("A", "C")]["opposite_label_pairs"] == 1 and counts[("A", "C")]["left_exact"] == 0
    assert set(counts) == {("A", "B"), ("A", "C")}

    proposal = propose_clusters({"E1": "old-1", "E2": "old-2"}, ["n1", "n2", "n3"], {"n1": "old-1"},
                                [("n2", "n3"), ("n3", "E2"), ("n1", "E2")])
    assert proposal["cluster_of"] == {"E1": "old-1", "E2": "old-2", "n1": "old-1", "n2": "old-2", "n3": "old-2"}
    assert proposal["conflicts"] == [{"left": "n1", "right": "E2", "left_cluster": "old-1", "right_cluster": "old-2"}]


def test_dependency_manifest_v5_keeps_v4_clusters_and_separates_primary_scope() -> None:
    import hashlib

    root = Path(__file__).resolve().parents[1]
    v4 = yaml.safe_load((root / "configs/dataset_dependency_manifest_v4.yaml").read_text(encoding="utf-8"))
    v5 = yaml.safe_load((root / "configs/dataset_dependency_manifest_v5.yaml").read_text(encoding="utf-8"))
    meta = v5["manifest"]
    old = {d["dataset_id"]: d["dependency_cluster_id"] for d in v4["datasets"]}
    new = {d["dataset_id"]: d["dependency_cluster_id"] for d in v5["datasets"]}
    eligible_clusters = {d["dependency_cluster_id"] for d in v4["datasets"] if d.get("status") != "candidate_pending_eligibility"}
    ipro = [d for d in v5["datasets"] if d["dataset_id"].startswith("ipro-mp-")]

    assert hashlib.sha256((root / meta["supersedes"]).read_bytes()).hexdigest() == meta["supersedes_sha256"]
    assert {k: new[k] for k in old} == old
    assert len(new) == meta["dataset_count"] == 44 and len(ipro) == 23
    assert len(set(new.values())) == meta["dependency_cluster_count"] == 27
    assert sum(d.get("status") == "candidate_pending_eligibility" for d in v5["datasets"]) == meta["candidate_dataset_count"] == 26
    primary = {d["dependency_cluster_id"] for d in ipro if d["analysis_scope"] == "primary"}
    sensitivity = {d["dependency_cluster_id"] for d in ipro if d["analysis_scope"] == "sensitivity"}
    assert len(primary) == meta["ipro_mp_primary_scope_clusters"] == 14
    assert not primary & eligible_clusters and sensitivity <= eligible_clusters
    assert all(new[p["left"]] != new[p["right"]] for p in v5["residual_cross_cluster_overlaps_above_10_records"])
    assert meta["status"] == "approved"
