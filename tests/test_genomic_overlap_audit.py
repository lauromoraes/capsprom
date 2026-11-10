import random

from capsprom.data.genomic_overlap_audit import (
    PairOverlap,
    closest_pairs,
    crossing_depth_counts,
    crossing_overlap_counts,
    enumerate_loci,
    place_on_assembly,
)
from capsprom.data.graphpro_reconstruction import reverse_complement
from capsprom.data.homology_grouping import GroupingRecord


def _dna(rng: random.Random, length: int) -> str:
    return "".join(rng.choice("ACGT") for _ in range(length))


def _record(record_id: str, sequence: str, label: int = 0) -> GroupingRecord:
    return GroupingRecord(record_id, sequence, label, record_id)


def test_placement_is_unique_across_every_contig_and_both_strands() -> None:
    rng = random.Random(7)
    first, second = _dna(rng, 2000), _dna(rng, 2000)
    shared = first[100:181]
    second = second[:500] + shared + second[581:]
    records = [
        _record("forward", first[900:981]),
        _record("reverse", reverse_complement(second[1200:1281])),
        _record("two_contigs", shared),
        _record("absent", _dna(rng, 81)),
    ]
    placed, counts = place_on_assembly(records, {"a": first, "b": second})
    assert counts == {"records": 4, "placed": 2, "multi_locus": 1, "unplaced": 1}
    by_id = {record.record_id: record for record in placed}
    assert (by_id["forward"].contig, by_id["forward"].start, by_id["forward"].end) == ("a", 900, 981)
    assert (by_id["reverse"].contig, by_id["reverse"].start, by_id["reverse"].end) == ("b", 1200, 1281)
    assert by_id["two_contigs"].contig is None and by_id["absent"].contig is None


def test_crossing_counts_split_by_boundary_and_pair_type() -> None:
    def located(record_id: str, label: int, start: int) -> GroupingRecord:
        return GroupingRecord(record_id, "A" * 10, label, record_id, "c", start, start + 10)

    records = [
        located("n1", 0, 0), located("n2", 0, 5),
        located("p1", 1, 100), located("p2", 1, 105),
        located("p3", 1, 200), located("n3", 0, 205),
        located("p4", 1, 300), located("p5", 1, 305),
        located("p6", 1, 310),
    ]
    assignment = {
        "n1": "test", "n2": "train:0",
        "p1": "train:0", "p2": "train:1",
        "p3": "train:2", "n3": "test",
        "p4": "test", "p5": "test",
        "p6": "train:0",
    }
    counts = crossing_overlap_counts(records, assignment)
    assert counts["overlap_edges"] == 5  # p4 ends where p6 starts, so they share no base
    assert counts["train_test_negative"] == 1
    assert counts["train_test_mixed"] == 1
    assert counts["train_test_positive"] == 1  # p5 in test overlaps p6 in train
    assert counts["train_test_total"] == 3
    assert counts["inner_fold_positive"] == 1
    assert counts["inner_fold_total"] == 1


def test_placement_accepts_iupac_reference_bases() -> None:
    rng = random.Random(11)
    window = _dna(rng, 81)
    genome = _dna(rng, 300) + "R" + window + "N" + _dna(rng, 300)
    placed, counts = place_on_assembly([_record("window", window)], {"a": genome})
    assert counts["placed"] == 1
    assert placed[0].start == 301


def test_loci_cover_every_copy_on_both_strands() -> None:
    rng = random.Random(13)
    window = _dna(rng, 20)
    genome = _dna(rng, 50) + window + _dna(rng, 50) + reverse_complement(window) + _dna(rng, 50)
    loci = enumerate_loci([_record("r", window)], {"a": genome})
    assert loci["r"] == [("a", 50, 70, "+"), ("a", 120, 140, "-")]


def test_pair_keeps_its_closest_placement_at_any_locus() -> None:
    loci = {
        "multi": [("a", 0, 81, "+"), ("a", 1000, 1081, "-")],
        "near": [("a", 1040, 1121, "+")],
        "gap": [("a", 1131, 1212, "+")],
        "far": [("a", 5000, 5081, "+")],
    }
    pairs = closest_pairs(loci, 81)
    assert pairs[("multi", "near")] == PairOverlap(41, False, True)
    assert pairs[("gap", "near")] == PairOverlap(-10, True, False)
    assert not any("far" in pair for pair in pairs)


def test_depth_counts_use_partition_scope_and_bin() -> None:
    pairs = {
        ("a", "b"): PairOverlap(70, True, False),
        ("a", "c"): PairOverlap(5, False, True),
        ("b", "c"): PairOverlap(-3, True, False),
        ("c", "d"): PairOverlap(30, True, False),
    }
    labels = {"a": 1, "b": 0, "c": 0, "d": 0}
    assignment = {"a": "test", "b": "train:0", "c": "train:1", "d": "train:1"}
    assert crossing_depth_counts(pairs, labels, assignment) == {
        ("train_test", "mixed", "unique", "65+", "same"): 1,
        ("train_test", "mixed", "multi_locus", "1-10", "opposite"): 1,
        ("inner_fold", "negative", "unique", "gap", "same"): 1,
    }


def test_pair_type_overlap_edges_apply_threshold_by_label_pair():
    from capsprom.data.genomic_overlap_audit import pair_type_overlap_edges, residual_crossings

    loci = {"p1": [("c", 0, 10, "+")], "p2": [("c", 8, 18, "-")], "n1": [("c", 15, 25, "+")],
            "n2": [("c", 20, 30, "+")], "n3": [("c", 21, 31, "+")], "far": [("c", 100, 110, "+")]}
    labels = {"p1": 1, "p2": 1, "n1": 0, "n2": 0, "n3": 0, "far": 0}
    thresholds = {"positive_positive": 1, "positive_negative": 1, "negative_negative": 8}
    edges, below = pair_type_overlap_edges(loci, labels, thresholds)
    assert edges == {("p1", "p2"), ("n1", "p2"), ("n2", "n3")}
    assert set(below) == {("n1", "n2"), ("n1", "n3")}
    assignment = {"n1": "test", "n2": "fold_1", "n3": "fold_1"}
    assert residual_crossings(below, labels, assignment, [1, 3]) == {"train_test|negative_negative|shared>=3": 2}


def test_pair_type_overlap_edges_requires_every_type():
    import pytest

    from capsprom.data.genomic_overlap_audit import pair_type_overlap_edges

    with pytest.raises(ValueError):
        pair_type_overlap_edges({}, {}, {"positive_positive": 1, "positive_negative": 1})
    with pytest.raises(ValueError):
        pair_type_overlap_edges({}, {}, {"positive_positive": 0, "positive_negative": 1, "negative_negative": 1})
