from capsprom.data.build_audit import (
    LocusIndex,
    alignment_pairs,
    boundary,
    components,
    crossing_counts,
    hamming_pairs,
    overlapping_pairs,
    reverse_complement,
    same_partition,
    scan_loci,
)


def test_scan_loci_both_strands_and_overlapping_hits():
    contigs = {"c1": "AAAAACGTTT", "c2": "GGAACGG"}
    assert scan_loci("AAA", contigs) == [("c1", 0, 3, "+"), ("c1", 1, 4, "+"), ("c1", 2, 5, "+"), ("c1", 7, 10, "-")]
    # ACG is the reverse complement of CGT
    assert scan_loci("CGT", contigs) == [("c1", 4, 7, "-"), ("c1", 5, 8, "+"), ("c2", 3, 6, "-")]
    assert scan_loci("ACGT", {"c": "TACGTA"}) == [("c", 1, 5, "+")]  # palindrome stored once
    assert reverse_complement("AACG") == "CGTT"


def test_locus_index_agrees_with_regex_scan():
    import random

    rng = random.Random(7)
    contigs = {f"c{i}": "".join(rng.choice("ACGT") for _ in range(400)) for i in range(3)}
    contigs["c1"] = contigs["c1"][:100] + "N" + contigs["c1"][101:]
    contigs["c2"] += reverse_complement(contigs["c0"][50:70])  # planted reverse copy
    index = LocusIndex(contigs, k=8)
    for name, start in [("c0", 50), ("c0", 10), ("c2", 390), ("c1", 95)]:
        query = contigs[name][start : start + 12]
        if set(query) <= set("ACGT"):
            assert index.loci(query) == scan_loci(query, contigs)
    assert len(index.loci(contigs["c0"][50:70])) == 2
    assert index.loci("ACGTACGT") == scan_loci("ACGTACGT", contigs)


def test_overlapping_pairs_any_locus():
    loci = {
        "a": [("c", 0, 10, "+"), ("d", 50, 60, "-")],
        "b": [("d", 59, 69, "+")],
        "c": [("c", 10, 20, "+")],
    }
    assert overlapping_pairs(loci, 10) == {("a", "b")}


def test_crossing_counts_and_boundary():
    partition = {"a": "test", "b": "train:0", "c": "train:1", "d": "train:1"}
    group = {"a": "1", "b": "1", "c": "2", "d": "3"}
    assert boundary("train:0", "train:0") is None
    assert crossing_counts([("a", "b"), ("b", "c"), ("c", "d")], partition, group) == {
        "pairs": 3, "train_test": 1, "inner_fold": 1, "different_group": 2,
    }


def test_hamming_pairs_reverse_complement():
    sequences = ["AAAACCCC", "AAAACCCG", "GGGGTTTT", "ACGTACGT"]
    assert hamming_pairs(sequences, 1, chunk=2) == {(0, 1), (0, 2), (1, 2)}


def test_alignment_pairs_thresholds():
    lines = [
        "a\ta\t1.0\t81\t1\t81\t1\t81\t81\t81\t0\t100",
        "a\tb\t0.9\t70\t1\t70\t81\t12\t81\t81\t0\t90",
        "a\tc\t0.9\t40\t1\t40\t1\t40\t81\t81\t0\t50",
    ]
    pairs, largest = alignment_pairs(lines, 0.8, 0.8)
    assert pairs == {("a", "b")} and largest == 3


def test_components_and_same_partition():
    ids = ["a", "b", "c", "d", "e"]
    found = components(ids, [("b", "c"), ("d", "c")])
    assert found["b"] == found["c"] == found["d"] and len({found["a"], found["b"], found["e"]}) == 3
    assert same_partition(found, {"a": "g1", "b": "g2", "c": "g2", "d": "g2", "e": "g3"})
    assert not same_partition(found, {"a": "g1", "b": "g2", "c": "g2", "d": "g3", "e": "g3"})
    assert not same_partition(found, {"a": "g1", "b": "g1", "c": "g1", "d": "g1", "e": "g3"})
