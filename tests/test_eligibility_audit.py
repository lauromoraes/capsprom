from capsprom.data.eligibility_audit import (
    designation_tokens,
    e7_check,
    e9_check,
    header_organism,
    tss_index_position,
)

SPELLINGS = {"klebisiella": "Klebsiella"}
SYNONYMS = {"Anabaena": "Nostoc", "Chlamydophila": "Chlamydia"}


def test_designation_tokens_apply_spelling_and_synonym():
    assert designation_tokens("Anabaena sp. (CP034058.1)", SPELLINGS, SYNONYMS) == ("nostoc", "sp.")
    assert designation_tokens("klebisiella pneumoniae MGH 78578 (CP000647.1)", SPELLINGS, SYNONYMS) == ("klebsiella", "pneumoniae")


def test_header_organism():
    assert header_organism(">NC_003272.1 Nostoc sp. PCC 7120 = FACHB-418, complete sequence") == "Nostoc sp. PCC 7120 = FACHB-418"
    assert header_organism(">NC_000964.3 Bacillus subtilis subsp. subtilis str. 168 complete genome") == "Bacillus subtilis subsp. subtilis str. 168"


def test_e7_passes_and_reports_blocking_statuses():
    ok = e7_check(
        "Salmonella enterica Typhimurium SL1344 (CP133487.1)",
        "Salmonella enterica subsp. enterica serovar Typhimurium str. SL1344",
        {("verified", ""): 10, ("not_evaluated", "ambiguous_bases"): 1},
        SPELLINGS,
        SYNONYMS,
    )
    assert ok["passed"] and ok["strain_tokens_found"] == ["Typhimurium", "SL1344"]
    bad = e7_check("Anabaena sp. (CP034058.1)", "Nostoc sp. PCC 7120", {("inconsistent", "assembly_conflicting"): 3}, SPELLINGS, SYNONYMS)
    assert not bad["passed"] and bad["blocking_statuses"] == {"inconsistent:assembly_conflicting": 3}
    other = e7_check("Bacillus subtilis 168", "Bacillus amyloliquefaciens XH7", {("verified", ""): 1}, SPELLINGS, SYNONYMS)
    assert not other["species_match"]


def test_tss_index_position_both_strands():
    assert tss_index_position(100, 110, "+", 3) == 103
    assert tss_index_position(100, 110, "-", 3) == 106


def test_e9_counts_each_outcome():
    windows = {("c", 103, "+"): "TG", ("c", 206, "-"): "AA"}
    records = [
        ("ok", "ACGTGACGTA", [("c", 100, 110, "+")]),  # index 3 -> 103, window [3, 5) = "TG"
        ("mismatch", "ACGTTACGTA", [("c", 200, 210, "-")]),  # index 3 -> 206, window "TT" != "AA"
        ("absent", "ACGTGACGTA", [("c", 300, 310, "+")]),
        ("multi", "ACGTGACGTA", [("c", 100, 110, "+"), ("d", 0, 10, "+")]),
    ]
    result = e9_check(records, windows, 3, (3, 5))
    assert result["counts"] == {"verified": 1, "no_single_locus": 1, "tss_not_in_table": 1, "window_mismatch": 1}
    assert not result["verified"] and result["unverified_record_ids"] == ["absent", "mismatch", "multi"]
    assert e9_check(records[:1], windows, 3, (3, 5))["verified"]


def test_species_synonym_and_reported_exclusions():
    species = {"bradyrhizobium japonicum": "bradyrhizobium diazoefficiens"}
    assert designation_tokens("Bradyrhizobium japonicum USDA 110 (NC_004463.1)", SPELLINGS, SYNONYMS, species) == (
        "bradyrhizobium",
        "diazoefficiens",
    )
    result = e7_check(
        "Bradyrhizobium japonicum USDA 110 (NC_004463.1)",
        "Bradyrhizobium diazoefficiens USDA 110",
        {("verified", ""): 5},
        SPELLINGS,
        SYNONYMS,
        species,
        {"no_exact_locus": 1},
    )
    assert result["passed"] and result["excluded_records"] == {"no_exact_locus": 1}
    assert "excluded_records" not in e7_check("Bacillus subtilis 168", "Bacillus subtilis 168", {}, SPELLINGS, SYNONYMS)
    mismatch = e7_check("Bacillus subtilis 168", "Bacillus subtilis 168", {("exclusion_status_mismatch", "verified"): 1}, SPELLINGS, SYNONYMS, None, {})
    assert not mismatch["passed"]
