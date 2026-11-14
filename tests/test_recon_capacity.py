import numpy as np

from capsprom.data.recon_capacity import (
    WINDOW,
    anchor_tss,
    classify_positives,
    dataset_capacity,
    domain_window,
    free_slots,
    window_sequence,
)


def test_anchor_and_window_follow_transcription_orientation() -> None:
    assert anchor_tss(100, 181, "+", 60) == 160
    assert anchor_tss(100, 181, "-", 60) == 120
    assert domain_window(160, "+") == (100, 181)
    assert domain_window(120, "-") == (100, 181)
    genome = {"c": "A" * 100 + "C" * 81 + "T" * 100}
    assert window_sequence(genome, "c", 160, "+") == "C" * 81
    assert window_sequence(genome, "c", 120, "-") == "G" * 81


def test_classify_positives_keeps_every_locus_for_exclusion() -> None:
    records = [("a", [("c", 0, 81, "+")]), ("b", [("c", 200, 281, "+"), ("c", 500, 581, "-")]), ("n", [])]
    out = classify_positives(records, 60)
    assert out["single"] == [("a", ("c", 60, "+"))]
    assert out["multiple"] == ["b"] and out["none"] == ["n"]
    assert len(out["exclusion"]) == 3


def test_free_slots_counts_disjoint_windows_in_runs() -> None:
    assert free_slots(np.array([], dtype=np.int64)) == 0
    assert free_slots(np.arange(0, 1)) == 1
    assert free_slots(np.arange(0, WINDOW)) == 1
    assert free_slots(np.arange(0, WINDOW + 1)) == 2
    assert free_slots(np.concatenate([np.arange(0, 5), np.arange(100, 105)])) == 2


def test_dataset_capacity_applies_margin_blocking_and_caliper() -> None:
    rng = np.random.default_rng(0)
    contig = "".join(rng.choice(list("ACGT"), 20_000))
    genome = {"c": contig, "p": "N" * 50}
    single = [("a", ("c", 1_000, "+"))]
    exclusion = [("c", 1_000, "+"), ("c", 10_000, "-")]
    blocked = [("c", 15_000, 15_100)]
    report = dataset_capacity(genome, single, exclusion, blocked, radius=100, max_gc=4)
    rep = report["replicons"]["c"]
    assert "p" not in report["replicons"]
    assert rep["excluded"]["tss_overlap"] == 2 * (WINDOW + 2 * 100)
    assert rep["excluded"]["blocked_overlap"] == 100 + WINDOW - 1
    assert report["single_locus_positives_on_assembly"] == 1
    assert report["positives_without_window_within_caliper"] == 0
    assert report["free_slots"] > 200
