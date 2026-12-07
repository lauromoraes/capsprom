"""Geometry and verdicts of the genomic_offset admissibility check."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

pytest.importorskip("numpy")

from capsprom.data.recon_capacity import WINDOW, domain_window  # noqa: E402

offset_module = pytest.importorskip(
    "inventory_genomic_offset_admissibility",
    reason="script imports the audit helpers, which need the audit config on this machine",
)
contig_masks = offset_module.contig_masks
dataset_admissibility = offset_module.dataset_admissibility
offset_window = offset_module.offset_window
verdict = offset_module.verdict
native_negative_offsets = offset_module.native_negative_offsets


def test_offset_window_moves_the_anchor_in_transcription_order():
    tss = 5_000
    # On the plus strand the window slides downstream in genomic coordinates.
    assert offset_window(tss, "+", 300) == domain_window(tss + 300, "+")
    # On the minus strand transcription runs the other way, so the sign flips.
    assert offset_window(tss, "-", 300) == domain_window(tss - 300, "-")


def test_offset_above_the_window_length_is_disjoint_from_the_positive():
    tss, offset = 5_000, 150
    own_start, own_end = domain_window(tss, "+")
    start, end = offset_window(tss, "+", offset)
    assert offset > WINDOW
    assert start >= own_end or end <= own_start


def test_verdict_attributes_each_rejection_to_one_rule():
    sequence = "ACGT" * 1_000 + "N" * WINDOW + "ACGT" * 1_000
    masks = contig_masks("c", sequence, [3_000], [(5, 5 + WINDOW)], radius=100)
    assert verdict(masks, 1_000, 1_000 + WINDOW, len(sequence)) == "admissible"
    assert verdict(masks, 4_000, 4_000 + WINDOW, len(sequence)) == "invalid_dna"
    assert verdict(masks, 3_000 - 10, 3_000 - 10 + WINDOW, len(sequence)) == "tss_margin"
    assert verdict(masks, 0, WINDOW, len(sequence)) == "native_negative_overlap"
    assert verdict(masks, -1, WINDOW - 1, len(sequence)) == "outside_contig"
    assert verdict(masks, len(sequence) - 1, len(sequence) + WINDOW - 1, len(sequence)) == "outside_contig"


def test_the_offset_the_anchor_margin_allows_is_not_symmetric():
    """The window is -60..+20, so the margin bites sooner downstream than upstream.

    A positive's own anchor must stay more than ``radius`` nt from the shifted window.
    Downstream the window starts at ``offset - 60``, so the offset must exceed
    ``radius + 60``; upstream the window ends at ``offset - 20``, so it must reach
    ``radius + 21``. With the protocol's 100-nt radius that is 161 nt downstream and
    121 nt upstream: the one-nt asymmetry is the half-open end of the excluded span.
    """

    genome = {"c": "ACGT" * 2_000}
    single = [("p1", ("c", 4_000, "+"))]
    own = [("c", 4_000, "+")]

    def sides(offset: int) -> dict:
        result = dataset_admissibility(genome, single, own, [], radius=100, offsets=(offset,))
        return {d: next(iter(c)) for d, c in result["per_offset"].items()}

    assert sides(150) == {"150": "tss_margin", "-150": "admissible"}
    assert sides(160) == {"160": "tss_margin", "-160": "admissible"}
    assert sides(161) == {"161": "admissible", "-161": "admissible"}
    assert sides(120) == {"120": "tss_margin", "-120": "tss_margin"}
    assert sides(121) == {"121": "tss_margin", "-121": "admissible"}


def test_dataset_admissibility_counts_sides_and_magnitudes():
    genome = {"c": "ACGT" * 2_000}
    # One positive far from both ends; its own locus is the only exclusion anchor.
    single = [("p1", ("c", 4_000, "+"))]
    result = dataset_admissibility(genome, single, [("c", 4_000, "+")], [], radius=100, offsets=(300, 3_950))
    assert result["single_locus_positives_on_assembly"] == 1
    # 300 nt clears the anchor margin on both sides.
    assert result["per_magnitude"]["300"] == {"both_sides": 1}
    # 3,950 nt runs off an 8,000-nt contig on the upstream side only.
    assert result["per_magnitude"]["3950"] == {"one_side": 1}
    assert result["per_offset"]["-3950"]["outside_contig"] == 1
    assert result["admissible_fraction_per_offset"]["300"] == 1.0
    assert result["usable_fraction_per_magnitude"]["3950"] == 1.0


def test_common_subset_counts_only_positives_that_survive_every_offset():
    genome = {"c": "ACGT" * 2_000}
    single = [("p1", ("c", 4_000, "+")), ("p2", ("c", 200, "+"))]
    own = [("c", 4_000, "+"), ("c", 200, "+")]
    # p2 sits 200 nt from the contig start, so the 1,000-nt upstream window runs off it.
    result = dataset_admissibility(genome, single, own, [], radius=100, offsets=(300, 1_000))
    assert result["per_offset"]["-1000"]["outside_contig"] == 1
    assert result["common_subset"] == {
        "usable_at_every_offset": 2,
        "both_sides_at_every_offset": 1,
        "usable_fraction": 1.0,
    }


def test_colliding_counts_both_windows_of_each_overlapping_pair():
    colliding = offset_module.colliding
    assert colliding([]) == 0
    assert colliding([0]) == 0
    # 81 nt apart is exactly disjoint; 80 overlaps.
    assert colliding([0, WINDOW]) == 0
    assert colliding([0, WINDOW - 1]) == 2
    # A run of three within one window length is three collisions, not two.
    assert colliding([0, 40, 79]) == 3
    assert colliding([0, 40, 1_000]) == 2


def test_collisions_are_reported_per_signed_offset():
    genome = {"c": "ACGT" * 2_000}
    # Two positives 50 nt apart: their windows collide at every offset, same shift.
    single = [("p1", ("c", 4_000, "+")), ("p2", ("c", 4_050, "+"))]
    own = [("c", 4_000, "+"), ("c", 4_050, "+")]
    result = dataset_admissibility(genome, single, own, [], radius=100, offsets=(300,))
    assert result["collisions"]["among_admissible"] == {"300": 2, "-300": 2}


def test_collision_counts_only_windows_that_passed_the_margin():
    genome = {"c": "ACGT" * 2_000}
    # p2 is 50 nt from p1, so their offset windows would overlap; but p3 sits next to
    # p2's -300 window and kills it by margin, which must not also count as a collision.
    single = [("p1", ("c", 4_000, "+")), ("p2", ("c", 4_050, "+"))]
    own = [("c", 4_000, "+"), ("c", 4_050, "+"), ("c", 3_750, "+")]
    result = dataset_admissibility(genome, single, own, [], radius=100, offsets=(300,))
    assert result["per_offset"]["-300"]["tss_margin"] == 2
    assert result["per_offset"]["-300"].get("admissible", 0) == 0
    assert result["collisions"]["among_admissible"]["-300"] == 0
    assert result["per_offset"]["300"]["admissible"] == 2
    assert result["collisions"]["among_admissible"]["300"] == 2


def test_the_two_collision_quantities_are_not_the_same_number():
    """`any_window` counts neighbour density; `among_admissible` costs the collision rule."""

    genome = {"c": "ACGT" * 2_000}
    single = [("p1", ("c", 4_000, "+")), ("p2", ("c", 4_050, "+"))]
    # A third anchor kills both -300 windows by margin; their overlap survives only in
    # the density quantity, which is why the two must never be reported under one name.
    own = [("c", 4_000, "+"), ("c", 4_050, "+"), ("c", 3_750, "+")]
    result = dataset_admissibility(genome, single, own, [], radius=100, offsets=(300,))
    assert result["collisions"]["among_admissible"]["-300"] == 0
    assert result["collisions"]["any_window"]["-300"] == 2


def _negative(anchor: int, strand: str, index: int = 60) -> tuple[str, int, int, str]:
    """A native-negative locus whose anchor sits at ``anchor``, by `anchor_tss`."""

    start = anchor - index if strand == "+" else anchor - (WINDOW - 1 - index)
    return ("c", start, start + WINDOW, strand)


def test_native_negative_offsets_read_the_nearest_positive_and_both_conventions():
    # One positive on the minus strand: a negative at a higher coordinate is upstream of
    # it in transcription order, so the two conventions disagree in sign.
    exclusion = [("c", 10_000, "-")]
    result = native_negative_offsets([_negative(10_200, "+")], exclusion, 60)
    assert result["offset_nt"]["positive_strand"]["median"] == -200.0
    assert result["offset_nt"]["own_strand"]["median"] == 200.0
    assert result["same_strand_as_nearest_positive"] == 0.0


def test_native_negative_offsets_pick_the_nearest_positive_and_count_the_bands():
    exclusion = [("c", 10_000, "+"), ("c", 50_000, "+")]
    negatives = [_negative(10_050, "+"), _negative(49_600, "+"), _negative(20_000, "+")]
    result = native_negative_offsets(negatives, exclusion, 60)
    offsets = result["offset_nt"]["positive_strand"]
    assert offsets["n"] == 3
    # +50 from the first, -400 from the second, +10,000 from the first.
    assert offsets["range"] == [-400, 10_000]
    assert offsets["within_fraction"]["100"] == round(1 / 3, 4)
    assert offsets["within_fraction"]["350"] == round(1 / 3, 4)
    assert offsets["within_fraction"]["1000"] == round(2 / 3, 4)
    assert result["without_positive_on_replicon"] == 0


def test_native_negative_offsets_skip_a_replicon_without_positives():
    result = native_negative_offsets([("other", 0, WINDOW, "+")], [("c", 10_000, "+")], 60)
    assert result == {
        "native_negative_loci": 1,
        "without_positive_on_replicon": 1,
        "same_strand_as_nearest_positive": None,
        "offset_nt": {"positive_strand": {"n": 0}, "own_strand": {"n": 0}},
    }
