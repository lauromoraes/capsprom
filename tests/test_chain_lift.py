from capsprom.data.alignment_fallback import Alignment
from capsprom.data.assembly_divergence import explain, presence
from capsprom.data.chain_lift import Lift, lift, parse_chains

# chr1 [100, 400) -> chrA (+): blocks t100-200 -> q1000-1100, gap t+50 q+0, t250-400 -> q1100-1250
# chr2 [0, 100) -> chrB (-), q_size 1000: block t0-100 -> chain-strand q10-110 -> forward 890-990; t20-50 -> q30-60 -> forward 940-970
CHAINS = """chain 100 chr1 5000 + 100 400 chrA 9000 + 1000 1250 1
100 50 0
150

chain 50 chr2 500 + 0 100 chrB 1000 - 10 110 2
100
"""


def test_lift_plus_strand_inside_block():
    chains = parse_chains(CHAINS.splitlines())
    assert lift(chains, "chr1", 110, 160, "+") == Lift("chrA", 1010, 1060, "+", 1.0, 1)


def test_lift_across_target_gap_is_partial():
    result = lift(parse_chains(CHAINS.splitlines()), "chr1", 180, 280, "-")
    assert (result.contig, result.start, result.end, result.strand) == ("chrA", 1080, 1130, "-")
    assert result.mapped_fraction == 0.5


def test_lift_minus_query_strand_flips_strand_and_coordinates():
    result = lift(parse_chains(CHAINS.splitlines()), "chr2", 20, 50, "+")
    assert result == Lift("chrB", 940, 970, "-", 1.0, 1)


def test_lift_outside_chains_fails():
    chains = parse_chains(CHAINS.splitlines())
    assert lift(chains, "chr1", 0, 50, "+") is None
    assert lift(chains, "chr9", 0, 50, "+") is None


def test_presence():
    assert presence(1, 0) == "current_only"
    assert presence(0, 2) == "old_only"
    assert presence(0, 0) == "neither"


def _b3(start, strand="+", nm=1):
    return Alignment("r", "chrA", start, start + 251, strand, nm, "divergent")


def test_explain_categories():
    full = Lift("chrA", 1000, 1251, "+", 1.0, 1)
    assert explain(0, None, []) == ("old_absent", "")
    assert explain(2, None, []) == ("old_multiple_loci", "")
    assert explain(1, None, []) == ("old_single_lift_failed", "")
    assert explain(1, Lift("chrA", 1000, 1251, "+", 0.9, 1), []) == ("old_single_lifted_partially", "")
    assert explain(1, full, [_b3(5000)]) == ("old_single_lifted_without_b3_alignment", "")
    assert explain(1, full, [_b3(1000, "-")]) == ("old_single_lifted_without_b3_alignment", "")
    assert explain(1, full, [_b3(1004, nm=3), _b3(1000, nm=2)]) == ("old_single_lifted_to_b3_locus", 2)
