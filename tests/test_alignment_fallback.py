import pytest

from capsprom.data.alignment_fallback import (
    Alignment,
    classify_alignment,
    max_edits,
    md_mismatch_bases,
    parse_sam_line,
    record_result,
    reference_span,
)


def test_max_edits_floor_with_minimum_one():
    assert max_edits(251) == 5
    assert max_edits(20) == 1


def test_reference_span_counts_deletions_not_insertions():
    assert reference_span("100M2D50M") == 152
    assert reference_span("100M2I49M") == 149


def test_md_mismatch_bases_skip_deletions():
    assert md_mismatch_bases("10A5^GT3N0c") == ["A", "N", "C"]


@pytest.mark.parametrize(
    ("nm", "md", "cigar", "expected"),
    [
        (0, "251", "251M", "exact"),
        (2, "10N50N190", "251M", "iupac_compatible"),
        (2, "10N50A190", "251M", "divergent"),
        (1, "100^A151", "100M1D151M", "divergent"),
        (5, "1A1A1A1A1A246", "251M", "divergent"),
        (6, "1A1A1A1A1A1A244", "251M", "above_threshold"),
    ],
)
def test_classify_alignment(nm, md, cigar, expected):
    assert classify_alignment(nm, md, cigar, 251) == expected


def _sam(flag, pos, cigar, nm, md):
    return f"r1\t{flag}\tchr2\t{pos}\t42\t{cigar}\t*\t0\t0\tACGT\tIIII\tAS:i:-5\tNM:i:{nm}\tMD:Z:{md}\n"


def test_parse_sam_line_reverse_strand_and_zero_based():
    alignment = parse_sam_line(_sam(16, 1001, "251M", 1, "100A150"), {"r1": 251})
    assert alignment == Alignment("r1", "chr2", 1000, 1251, "-", 1, "divergent")


def test_parse_sam_line_skips_headers_and_unaligned():
    assert parse_sam_line("@HD\tVN:1.0\n", {}) is None
    assert parse_sam_line("r1\t4\t*\t0\t0\t*\t*\t0\t0\tACGT\tIIII\n", {"r1": 4}) is None


def test_parse_sam_line_rejects_clipping():
    with pytest.raises(ValueError):
        parse_sam_line(_sam(0, 1, "5S246M", 0, "246"), {"r1": 251})


def _hit(start, nm, match_class):
    return Alignment("r", "chr1", start, start + 251, "+", nm, match_class)


def test_record_result_single_divergent_is_inconsistent():
    result = record_result([_hit(0, 2, "divergent"), _hit(500, 9, "above_threshold")], 100, "inferred", False)
    assert result["status"] == "inconsistent"
    assert result["status_reason"] == "sequence_divergence"
    assert result["n_candidates"] == 1
    assert result["min_edit_distance"] == 2


def test_record_result_iupac_single_follows_assembly_evidence():
    assert record_result([_hit(0, 1, "iupac_compatible")], 100, "verified", False)["status"] == "verified"
    inferred = record_result([_hit(0, 1, "iupac_compatible")], 100, "inferred", True)
    assert (inferred["status"], inferred["status_reason"]) == ("inconsistent", "assembly_inferred;label_conflict")


def test_record_result_multiple_and_truncated():
    multiple = record_result([_hit(0, 1, "divergent"), _hit(900, 3, "divergent")], 100, "inferred", False)
    assert (multiple["status"], multiple["status_reason"]) == ("ambiguous", "multiple_loci")
    capped = record_result([_hit(0, 1, "divergent"), _hit(900, 9, "above_threshold")], 2, "inferred", False)
    assert (capped["status"], capped["status_reason"]) == ("ambiguous", "search_truncated")


def test_record_result_without_accepted_candidate_is_unmapped():
    result = record_result([_hit(0, 8, "above_threshold")], 100, "inferred", False)
    assert (result["status"], result["status_reason"]) == ("unmapped", "no_candidate")
    assert record_result([], 100, "inferred", False)["min_edit_distance"] == ""
