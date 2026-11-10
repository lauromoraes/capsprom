from capsprom.data.genomic_overlap_audit import every_locus_overlap_edges
from capsprom.data.prokaryotic_rebuild import (
    CropRule,
    KeptRecord,
    ledger_interventions,
    partition_counts,
    rebuild_rows,
    sequence_equivalence,
)

CROPS = {"positive": CropRule(2, 6), "negative": CropRule(0, 4)}


def _row(index, source_class, label, sequence, length_ok=True):
    return {
        "record_id": f"r{index}",
        "record_index": str(index),
        "source_class": source_class,
        "label": str(label),
        "sequence": sequence,
        "length": str(len(sequence)),
        "length_matches_expected": "true" if length_ok else "false",
    }


def test_stages_follow_v3_order_and_list_every_removal():
    rows = [
        _row(5, "positive", 1, "xxACGTyy"),  # crop ACGT, collides with negative r6
        _row(6, "negative", 0, "ACGTzzzz"),
        _row(1, "positive", 1, "nnTTTTnn"),  # N outside the window is not a strict-DNA failure
        _row(2, "positive", 1, "aattttcc"),  # duplicate of r1 after crop and upper-casing
        _row(3, "negative", 0, "GGNC"),  # N inside the window
        _row(4, "negative", 0, "GGCC", length_ok=False),
        _row(7, "negative", 0, "CCCCAAAA"),
    ]
    kept, removals, counts = rebuild_rows(rows, CROPS)
    assert [record.record_id for record in kept] == ["r1", "r7"]
    assert kept[0].sequence == "TTTT"
    assert {(r.rule, r.record_id) for r in removals} == {
        ("length_exclusion", "r4"),
        ("cross_label_collision", "r5"),
        ("cross_label_collision", "r6"),
        ("within_class_duplicate", "r2"),
        ("strict_dna", "r3"),
    }
    assert counts["input"] == {"0": 4, "1": 3}
    assert counts["after_strict_dna"] == {"0": 1, "1": 1}


def test_crop_shorter_than_window_fails():
    try:
        rebuild_rows([_row(1, "positive", 1, "ACG")], CROPS)
    except ValueError:
        return
    raise AssertionError("a short record must not be cropped")


def test_sequence_equivalence_detects_differences():
    kept = [KeptRecord("a", 0, "positive", 1, "ACGT"), KeptRecord("b", 1, "negative", 0, "TTTT")]
    assert sequence_equivalence(kept, [(1, "acgt"), (0, "TTTT")])["equal"]
    result = sequence_equivalence(kept, [(1, "ACGT"), (1, "TTTT")])
    assert not result["equal"] and result["only_in_rebuild"] == 1 and result["only_in_reference"] == 1


def test_ledger_and_partition_counts():
    rows = [_row(1, "positive", 1, "xxAAAAyy"), _row(2, "negative", 0, "CCCC", length_ok=False), _row(3, "negative", 0, "GGGG")]
    kept, removals, counts = rebuild_rows(rows, CROPS)
    rules = {"length_exclusion": {"class": "filtering"}, "strict_dna": {"class": "filtering"}}
    entries = ledger_interventions(removals, counts, rules)
    length = entries[0]
    assert length["records_before"] == {"0": 2, "1": 1} and length["records_after"] == {"0": 1, "1": 1}
    assert length["removed"] == [{"record_id": "r2", "label": 0, "detail": "length=4"}]
    assert partition_counts(kept, {"r1": "test", "r3": "train:0"}) == {"test": {"1": 1}, "train:0": {"0": 1}}


def test_every_locus_overlap_joins_through_any_locus():
    loci = {
        "multi": [("c1", 0, 10, "+"), ("c2", 100, 110, "-")],
        "near_second": [("c2", 109, 119, "+")],  # shares one base with the second locus
        "adjacent": [("c1", 10, 20, "+")],  # touches without sharing a base
        "other_contig": [("c3", 0, 10, "+")],
    }
    assert every_locus_overlap_edges(loci) == {("multi", "near_second")}
    assert every_locus_overlap_edges(loci, min_shared=2) == set()


def test_declared_exclusion_runs_first_and_is_ledgered():
    rows = [_row(1, "positive", 1, "nnTTTTnn"), _row(2, "positive", 1, "nnAAAAnn"), _row(3, "negative", 0, "CCCCAAAA")]
    kept, removals, counts = rebuild_rows(rows, CROPS, {"r2": "no_exact_locus"})
    assert [record.record_id for record in kept] == ["r1", "r3"]
    assert list(counts)[:3] == ["input", "after_declared_exclusion", "after_length_exclusion"]
    assert counts["after_declared_exclusion"] == {"0": 1, "1": 1}
    entries = ledger_interventions(removals, counts, {"declared_exclusion": {"criterion": "E7"}, "length_exclusion": {}})
    assert entries[0]["removed"] == [{"record_id": "r2", "label": 1, "detail": "no_exact_locus"}]
    assert entries[0]["records_before"] == {"0": 1, "1": 2} and entries[1]["records_before"] == {"0": 1, "1": 1}
    try:
        rebuild_rows(rows, CROPS, {"absent": "no_exact_locus"})
    except ValueError:
        return
    raise AssertionError("an exclusion missing from the rows must fail")
