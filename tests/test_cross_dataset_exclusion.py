import csv
import random
from pathlib import Path

import pytest

from capsprom.data.cross_dataset_exclusion import (
    LEDGER_COLUMNS,
    DatasetRecord,
    alignment_hit_metrics,
    cross_dataset_edges,
    exclusion_ledger,
    exclusion_set,
    training_pool,
    write_ledger,
)
from capsprom.data.graphpro_reconstruction import reverse_complement
from capsprom.data.homology_grouping import SearchSettings, alignment_edges


def _random_dna(rng: random.Random, length: int = 81) -> str:
    return "".join(rng.choice("ACGT") for _ in range(length))


def _mutate(sequence: str, positions: list[int]) -> str:
    swap = {"A": "C", "C": "G", "G": "T", "T": "A"}
    letters = list(sequence)
    for position in positions:
        letters[position] = swap[letters[position]]
    return "".join(letters)


def _fixture():
    rng = random.Random(11)
    base, other, third = _random_dna(rng), _random_dna(rng), _random_dna(rng)
    records = [
        DatasetRecord("A", "a1", base, 1, "test"),
        DatasetRecord("A", "a2", other, 0, "train_0"),
        DatasetRecord("A", "a3", _mutate(base, [7]), 1, "train_1"),  # same-dataset neighbour of a1, 17 from b1
        DatasetRecord("B", "b1", _mutate(base, list(range(0, 80, 5))), 1, "train_0"),  # 16 mismatches to a1
        DatasetRecord("B", "b2", reverse_complement(other), 1, "train_2"),  # opposite label, RC of a2
        DatasetRecord("B", "b3", _random_dna(rng), 0, "test"),
        DatasetRecord("C", "c1", third, 0, "train_0"),  # alignment-only neighbour of b3
        DatasetRecord("C", "c2", _random_dna(rng), 1, "test"),
    ]
    alignment = {("B:b3", "C:c1"): (0.85, 0.82)}
    return records, alignment


def test_alignment_metrics_keep_the_pairs_of_alignment_edges_with_best_values(tmp_path: Path):
    hits = tmp_path / "hits.m8"
    hits.write_text(
        "a\ta\t1.000\t81\t1\t81\t1\t81\t81\t81\t1e-30\t150\n"
        "a\tb\t0.850\t70\t1\t70\t12\t81\t81\t81\t1e-20\t100\n"
        "b\ta\t0.900\t70\t12\t81\t1\t70\t81\t81\t1e-22\t110\n"
        "a\tc\t0.790\t81\t1\t81\t1\t81\t81\t81\t1e-20\t90\n"
        "b\tc\t0.950\t60\t1\t60\t1\t60\t81\t81\t1e-15\t80\n"
        "c\ta\t0.900\t81\t81\t1\t1\t81\t81\t81\t1e-25\t120\n",
        encoding="utf-8",
    )

    metrics = alignment_hit_metrics(hits, SearchSettings())

    assert set(metrics) == alignment_edges(hits, SearchSettings())
    assert metrics[("a", "b")] == (0.900, 70 / 81)
    assert metrics[("a", "c")] == (0.900, 1.0)


def test_alignment_metrics_fail_when_a_query_reaches_the_hit_cap(tmp_path: Path):
    hits = tmp_path / "hits.m8"
    hits.write_text(
        "".join(f"a\tt{i}\t0.9\t81\t1\t81\t1\t81\t81\t81\t1e-20\t90\n" for i in range(3)),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="max_seqs"):
        alignment_hit_metrics(hits, SearchSettings(max_seqs=3))


def test_edges_are_cross_dataset_label_blind_and_typed():
    records, alignment = _fixture()

    edges = cross_dataset_edges(records, alignment)

    assert set(edges) == {("A:a1", "B:b1"), ("A:a2", "B:b2"), ("B:b3", "C:c1")}
    assert edges[("A:a1", "B:b1")].edge_types == {"hamming"}
    assert edges[("A:a1", "B:b1")].hamming_distance == 16
    assert edges[("A:a2", "B:b2")].edge_types == {"exact_reverse_complement", "hamming"}
    assert edges[("A:a2", "B:b2")].hamming_distance == 0
    assert edges[("B:b3", "C:c1")].edge_types == {"alignment"}
    assert edges[("B:b3", "C:c1")].identity == 0.85


def test_exclusion_covers_train_and_test_neighbours_and_keeps_tests_intact():
    records, alignment = _fixture()
    ledger = exclusion_ledger(records, cross_dataset_edges(records, alignment), ["A", "B", "C"])

    assert exclusion_set(ledger, "A") == {"B:b1", "B:b2"}
    assert exclusion_set(ledger, "B") == {"A:a1", "A:a2", "C:c1"}
    assert exclusion_set(ledger, "C") == {"B:b3"}
    # Excluded for A, b1 and b2 stay in the pool when B or C is evaluated.
    assert training_pool(records, ledger, "A") == ["A:a2", "A:a3", "C:c1"]
    assert training_pool(records, ledger, "C") == ["A:a2", "A:a3", "B:b1", "B:b2", "C:c1"]
    opposite = [row for row in ledger if row["excluded_record_id"] == "B:b2"]
    assert opposite[0]["same_label"] is False


def test_shared_source_pool_excludes_the_whole_dataset_in_both_directions():
    records, alignment = _fixture()
    edges = cross_dataset_edges(records, alignment)

    ledger = exclusion_ledger(records, edges, ["A", "C"], shared_source_pairs=[("A", "C")])

    assert exclusion_set(ledger, "A") == {"B:b1", "B:b2", "C:c1", "C:c2"}
    assert exclusion_set(ledger, "C") == {"B:b3", "A:a1", "A:a2", "A:a3"}
    shared = [row for row in ledger if row["edge_types"] == "shared_source_pool"]
    assert len(shared) == 5
    assert training_pool(records, ledger, "A") == ["A:a2", "A:a3"]


def test_training_pool_rejects_an_exclusion_set_with_own_records():
    records, alignment = _fixture()
    ledger = exclusion_ledger(records, cross_dataset_edges(records, alignment), ["A"], [("A", "A")])

    with pytest.raises(RuntimeError, match="its own records"):
        training_pool(records, ledger, "A")


def test_ledger_is_sorted_hashed_and_has_the_contract_columns(tmp_path: Path):
    records, alignment = _fixture()
    ledger = exclusion_ledger(records, cross_dataset_edges(records, alignment), ["C", "A", "B"])

    first = write_ledger(ledger, tmp_path / "first.csv")
    second = write_ledger(list(ledger), tmp_path / "second.csv")

    assert first == second
    with (tmp_path / "first.csv").open(encoding="ascii", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == LEDGER_COLUMNS
    assert [row["evaluated_dataset"] for row in rows] == ["A", "A", "B", "B", "B", "C"]
    assert rows[0]["identity"] == ""
    assert records[0].sequence not in (tmp_path / "first.csv").read_text(encoding="ascii")


def test_contract_names_the_thirteen_datasets_and_keeps_every_gate_closed():
    import yaml

    path = Path(__file__).parents[1] / "configs" / "cross_dataset_neighbor_exclusion_v1.yaml"
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))

    datasets = contract["scope"]["datasets"]
    assert len(datasets) == contract["scope"]["dataset_count"] == 13
    assert len({entry["dependency_cluster_id"] for entry in datasets}) == contract["scope"]["dependency_cluster_count"]
    assert all(value is False for value in contract["gates"].values())
    assert [column["name"] for column in contract["ledger"]["columns"]] == list(LEDGER_COLUMNS)
    assert contract["search"]["min_seq_id"] == 0.80 and contract["search"]["cov_mode"] == 0
