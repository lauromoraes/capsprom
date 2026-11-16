import csv
import random
from pathlib import Path

import pytest
import yaml

from capsprom.data.cross_dataset_exclusion import (
    LEDGER_COLUMNS_V2,
    ClusterRecord,
    cluster_exclusion_ledger,
    cluster_exclusion_set,
    cross_dataset_edges,
    pool_sha256,
    pretraining_pool,
    residual_test_neighbours,
    write_cluster_ledger,
)
from capsprom.data.graphpro_reconstruction import reverse_complement

ROOT = Path(__file__).resolve().parents[1]
CLUSTER = {"A": "K1", "A2": "K1", "B": "K2", "C": "K3"}


def _dna(rng: random.Random) -> str:
    return "".join(rng.choice("ACGT") for _ in range(81))


def _mutate(sequence: str, positions: list[int]) -> str:
    swap = {"A": "C", "C": "G", "G": "T", "T": "A"}
    letters = list(sequence)
    for p in positions:
        letters[p] = swap[letters[p]]
    return "".join(letters)


def _rec(dataset, identity, rid, seq, label, partition):
    return ClusterRecord(dataset, identity, rid, seq, label, partition, CLUSTER[dataset])


def _fixture():
    rng = random.Random(5)
    pa, pa2, pb, pc, ctl_a, nat_b, nat_c = (_dna(rng) for _ in range(7))
    records = [
        # A: the positive appears in both identities (same dataset, never an edge).
        _rec("A", "orig-common-v1", "p1", pa, 1, "test"),
        _rec("A", "orig-common-v1", "n1", _dna(rng), 0, "train:0"),
        _rec("A", "recon", "p1", pa, 1, "test"),
        _rec("A", "recon", "c1", ctl_a, 0, "train:1"),
        # A2: same cluster as A, linked to A (not an exclusion for K1).
        _rec("A2", "recon", "q1", _mutate(pa, [3]), 1, "train:0"),
        _rec("A2", "recon", "d1", _dna(rng), 0, "train:0"),
        # B: a recon train positive identical to A's test positive, and an orig test record.
        _rec("B", "recon", "b1", reverse_complement(pa), 1, "train:2"),
        _rec("B", "recon", "b2", pb, 1, "train:0"),
        _rec("B", "recon", "bc", _dna(rng), 0, "train:3"),
        _rec("B", "recon", "bt", _dna(rng), 1, "test"),
        _rec("B", "orig-common-v1", "o1", nat_b, 0, "test"),
        # C: a recon control 16 mismatches from A's control; an orig test record aligned to B's.
        _rec("C", "recon", "k1", _mutate(ctl_a, list(range(0, 80, 5))), 0, "train:4"),
        _rec("C", "recon", "k2", pc, 1, "train:1"),
        _rec("C", "orig-common-v1", "o2", nat_c, 1, "test"),
    ]
    alignment = {tuple(sorted(("B.orig-common-v1:o1", "C.orig-common-v1:o2"))): (0.9, 0.85)}
    return records, alignment


def test_edges_drop_pairs_within_a_dataset_across_its_two_identities():
    records, alignment = _fixture()
    edges = cross_dataset_edges(records, alignment)
    assert ("A.orig-common-v1:p1", "A.recon:p1") not in edges
    pair = tuple(sorted(("A.recon:c1", "C.recon:k1")))
    assert edges[pair].edge_types == frozenset({"hamming"}) and edges[pair].hamming_distance == 16
    assert edges[tuple(sorted(("A.orig-common-v1:p1", "B.recon:b1")))].edge_types >= {"exact_reverse_complement"}


def test_exclusion_set_uses_every_record_of_the_cluster_in_both_identities():
    records, alignment = _fixture()
    edges = cross_dataset_edges(records, alignment)
    ledger = cluster_exclusion_ledger(records, edges, ["K1", "K2", "K3"])
    assert cluster_exclusion_set(ledger, "K1") == {"B.recon:b1", "C.recon:k1"}
    assert "A2.recon:q1" not in cluster_exclusion_set(ledger, "K1")  # same-cluster link leaves with C
    assert cluster_exclusion_set(ledger, "K3") == {"A.recon:c1", "B.orig-common-v1:o1"}
    rows = [r for r in ledger if r["evaluated_cluster"] == "K1" and r["excluded_record_id"] == "B.recon:b1"]
    # A's test positive, in both of A's identities, and A2's train record q1, both in K1, link to B's b1.
    assert {(r["evaluated_dataset"], r["evaluated_identity"], r["evaluated_partition"]) for r in rows} == {
        ("A", "orig-common-v1", "test"), ("A", "recon", "test"), ("A2", "recon", "train:0")}
    assert {r["excluded_identity"] for r in rows} == {"recon"}
    keys = [(r["evaluated_cluster"], r["excluded_record_id"], r["evaluated_record_id"]) for r in ledger]
    assert keys == sorted(keys)


def test_pool_holds_only_recon_train_records_of_donors_outside_the_cluster():
    records, alignment = _fixture()
    ledger = cluster_exclusion_ledger(records, cross_dataset_edges(records, alignment), ["K1", "K2", "K3"])
    pool = pretraining_pool(records, ledger, "K1", donor_datasets=["A", "A2", "B", "C"])
    assert pool == ["B.recon:b2", "B.recon:bc", "C.recon:k2"]
    assert pretraining_pool(records, ledger, "K1", donor_datasets=["A", "A2", "B"]) == ["B.recon:b2", "B.recon:bc"]
    assert pool_sha256(pool) == pool_sha256(list(reversed(pool)))
    k2 = pretraining_pool(records, ledger, "K2", donor_datasets=["A", "A2", "B", "C"])
    assert not any(r.startswith("B.") or ":p1" in r or "orig-common-v1" in r for r in k2)
    assert "A.recon:c1" in k2  # excluded from pool(K3) only, the cluster it links to
    assert "A2.recon:q1" not in k2  # one mismatch from A's positive, whose reverse complement is B's b1


def test_pool_rejects_a_ledger_that_excludes_records_of_the_cluster():
    records, _ = _fixture()
    bad = [{"evaluated_cluster": "K1", "excluded_record_id": "A.recon:c1"}]
    with pytest.raises(RuntimeError):
        pretraining_pool(records, bad, "K1", donor_datasets=["B"])


def test_residual_test_neighbours_join_test_records_of_different_clusters_per_identity():
    records, alignment = _fixture()
    edges = cross_dataset_edges(records, alignment)
    assert residual_test_neighbours(records, edges, "orig-common-v1") == {
        "B": {"B.orig-common-v1:o1"}, "C": {"C.orig-common-v1:o2"}}
    assert residual_test_neighbours(records, edges, "recon") == {}


def test_ledger_has_the_contract_columns_and_a_stable_hash(tmp_path: Path):
    records, alignment = _fixture()
    ledger = cluster_exclusion_ledger(records, cross_dataset_edges(records, alignment), ["K1", "K3"])
    first = write_cluster_ledger(ledger, tmp_path / "a.csv")
    assert first == write_cluster_ledger(ledger, tmp_path / "b.csv")
    with (tmp_path / "a.csv").open(encoding="ascii", newline="") as handle:
        assert tuple(next(csv.reader(handle))) == LEDGER_COLUMNS_V2
    contract = yaml.safe_load((ROOT / "configs/cross_dataset_neighbor_exclusion_v2.yaml").read_text(encoding="utf-8"))
    assert tuple(c["name"] for c in contract["ledger"]["columns"]) == LEDGER_COLUMNS_V2
    assert "sequence" not in LEDGER_COLUMNS_V2
