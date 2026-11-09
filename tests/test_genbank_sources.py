from capsprom.data.alignment_fallback import Alignment
from capsprom.data.genbank_sources import best_cited, human_search_term, parse_human_header, parse_mouse_accessions


def test_parse_human_header_and_search_term():
    parsed = parse_human_header("HS14B7      36429 bp    DNA             PRI       24-MAY-1995")
    assert parsed == {"locus": "HS14B7", "length": 36429, "molecule": "DNA", "division": "PRI", "date": "1995/05/24"}
    assert human_search_term(parsed) == (
        '36429[SLEN] AND "Homo sapiens"[ORGN] AND biomol_genomic[PROP] AND 1980/01/01:1995/05/24[PDAT]')
    assert parse_human_header("free text") is None


def test_parse_mouse_accessions_single_list_and_version():
    assert parse_mouse_accessions("ADAMTS-1          [AB001735 ]") == ("AB001735",)
    assert parse_mouse_accessions("Stam2, OTT [AL928960 CT978680.2 AL845467 ]") == ("AL928960", "CT978680", "AL845467")
    assert parse_mouse_accessions("no accession") == ()


def _a(contig, nm):
    return Alignment("r", contig, 0, 251, "+", nm, "divergent")


def test_best_cited():
    assert best_cited([_a("AB1.1", 0), _a("X9.1", 0)], {"AB1"}) == ("exact_in_cited_entry", 0, False)
    assert best_cited([_a("AB1.2", 3), _a("X9.1", 1)], {"AB1"}) == ("divergent_from_cited_entry", 3, True)
    assert best_cited([_a("X9.1", 2)], {"AB1"}) == ("not_in_cited_entry", "", True)
    assert best_cited([], {"AB1"}) == ("not_in_cited_entry", "", False)
