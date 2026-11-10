from capsprom.data.eukaryotic_build import build_loci, reconstruct

GENOME = {"chr1": "AAAACCCCGGGGTTTT" + "ACGTNACGTA"}
COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


def fetch(contig, start, end, reverse):
    window = GENOME[contig][start:end]
    return window.translate(COMPLEMENT)[::-1] if reverse else window


def test_build_loci_unions_exact_and_accepted_b3():
    exact = [{"record_id": "a", "contig_accession": "chr1", "start": "0", "end": "4", "strand": "+", "match_class": "exact"}]
    b3 = [
        {"record_id": "b", "contig": "chr1", "start": "4", "end": "8", "strand": "-", "match_class": "divergent"},
        {"record_id": "b", "contig": "chr1", "start": "9", "end": "13", "strand": "+", "match_class": "above_threshold"},
    ]
    assert build_loci(["a", "b", "c"], exact, b3) == {"a": [("chr1", 0, 4, "+")], "b": [("chr1", 4, 8, "-")], "c": []}


def test_reconstruct_exact_keeps_sequence():
    result = reconstruct("a", "AAAA", "inconsistent", [("chr1", 0, 4, "+")], None, [], fetch)
    assert (result.outcome, result.reason, result.sequence, result.differences) == ("identical", "exact_b2_locus", "AAAA", 0)


def test_reconstruct_single_b3_reads_reference_on_strand():
    result = reconstruct("b", "GGGA", "unmapped", [], "inconsistent", [("chr1", 4, 8, "-")], fetch)
    assert (result.outcome, result.sequence, result.differences) == ("changed", "GGGG", 1)


def test_reconstruct_exclusions():
    assert reconstruct("c", "AAAA", "unmapped", [], "unmapped", [], fetch).reason == "unmapped_after_b3"
    assert reconstruct("c", "AAAA", "unmapped", [], None, [], fetch).reason == "unmapped_after_b3"
    two = [("chr1", 0, 4, "+"), ("chr1", 8, 12, "+")]
    assert reconstruct("c", "AAAA", "unmapped", [], "ambiguous", two, fetch).reason == "b3_multiple_or_truncated"
    assert reconstruct("c", "AAAA", "unmapped", [], "ambiguous", two[:1], fetch).reason == "b3_multiple_or_truncated"
    assert reconstruct("c", "AAAA", "unmapped", [], "inconsistent", [("chr1", 0, 5, "+")], fetch).reason == "b3_locus_span_differs_from_window"
    assert reconstruct("c", "ACGTA", "unmapped", [], "inconsistent", [("chr1", 16, 21, "+")], fetch).reason == "reference_window_not_acgt"
    assert reconstruct("c", "AAAA", "ambiguous", [], None, [], fetch).reason == "v5_status_ambiguous_without_exact_locus"
