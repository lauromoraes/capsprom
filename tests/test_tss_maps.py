import io
import zipfile

from capsprom.data.tss_maps import (
    base_concordance,
    carry_positions,
    classify,
    parse_gff,
    parse_table,
    read_member,
    xlsx_rows,
)


def _xlsx(rows):
    """Minimal one-sheet workbook with inline strings."""

    def cell(ref, value):
        return f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'

    body = "".join(
        f'<row r="{i}">'
        + "".join(cell(f"{chr(65 + j)}{i}", v) for j, v in enumerate(row))
        + "</row>"
        for i, row in enumerate(rows, 1)
    )
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook {ns} {rel}><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        z.writestr(
            "xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>"
        )
    return buffer.getvalue()


def test_xlsx_rows_and_nested_member():
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("t.xlsx", _xlsx([["Pos", "Strand"], ["10", "+"]]))
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("in.zip", inner.getvalue())
    assert xlsx_rows(read_member(outer.getvalue(), "in.zip!t.xlsx"))["S"] == [
        ["Pos", "Strand"],
        ["10", "+"],
    ]


def test_parse_table_header_strand_contig_and_minus_column():
    rows = [
        ["Table S2"],
        ["id", "Position", "", "Strand", "Replicon", "First"],
        ["a", "5", "9", "+", "R1", "GTC"],
        ["b", "5", "9", "-", "R1", "ACT"],
        ["c", "x", "9", "+", "R1", ""],
        ["d", "7", "8", "?", "R1", ""],
    ]
    spec = {
        "header": ["Position", "Strand"],
        "position": "Position",
        "position_minus": "",
        "strand": "Strand",
        "contig": "Replicon",
        "contig_map": {"R1": "NC_1.1"},
        "base_column": "First",
    }
    tss, skipped = parse_table(rows, spec, with_base=True)
    assert tss == [("NC_1.1", 4, "+", "G"), ("NC_1.1", 8, "-", "A")]
    assert skipped == {"position": 1, "strand": 1}


def test_parse_table_quoted_and_numeric_strands():
    rows = [["Pos", "Strand"], ["3", "'-'"], ["4", "1"]]
    assert parse_table(
        rows, {"header": ["Pos"], "position": "Pos", "strand": "Strand", "contig_value": "c"}
    )[0] == [("c", 2, "-")]
    numeric = {
        "header": ["Pos"],
        "position": "Pos",
        "strand": "Strand",
        "contig_value": "c",
        "strand_map": {"1": "+", "0": "-"},
    }
    assert parse_table(rows, numeric)[0] == [("c", 3, "+")]


def test_parse_gff_uses_five_prime_end():
    text = "##gff\nNC\tx\tTSS\t10\t11\t.\t+\t.\tid=1\nNC\tx\tTSS\t20\t21\t.\t-\t.\tid=2\nNC\tx\tgene\t1\t5\t.\t+\t.\t."
    assert parse_gff(text, "TSS", {"NC": "NC.1"}) == [("NC.1", 9, "+"), ("NC.1", 20, "-")]


def test_base_concordance_on_both_strands():
    genome = {"c": "ACGT"}
    counts = base_concordance(
        [("c", 0, "+", "A"), ("c", 0, "-", "T"), ("c", 1, "+", "U"), ("x", 0, "+", "A")], genome
    )
    assert counts == {"match": 2, "mismatch": 1, "not_checked": 1}


def test_carry_positions_unique_match_and_strand_flip():
    source = {"m": "AAAACGTTGCAAAA"}
    target = {"t": "GGGG" + "TTGCAACGT" + "GGGG"}  # reverse complement of source[3:12]
    carried, counts = carry_positions([("m", 7, "+")], source, target, 4)
    assert counts == {"carried": 1}
    assert carried == [("t", 8, "-")]
    _, edge = carry_positions([("m", 1, "+")], source, target, 4)
    assert edge == {"edge": 1}


def test_classify_statuses_offsets_and_precedence():
    records = [
        ("plus", [("c", 100, 181, "+")]),  # anchor 160
        ("minus", [("c", 100, 181, "-")]),  # anchor 120
        ("far", [("c", 300, 381, "+")]),  # anchor 360
        ("multi", [("c", 1, 82, "+"), ("c", 5, 86, "+")]),
    ]
    maps = {
        "source": [("c", 161, "+"), ("c", 119, "-"), ("c", 400, "+")],
        "independent": [("c", 160, "+")],
    }
    rows = {r["record_id"]: r for r in classify(records, maps, 60, 1)}
    assert rows["plus"]["status"] == "independently_verified" and rows["plus"]["offset"] == 0
    assert rows["minus"]["status"] == "extraction_verified" and rows["minus"]["offset"] == 1
    assert rows["far"]["status"] == "no_tss_in_tolerance"
    assert rows["multi"]["status"] == "ambiguous_locus"
    assert classify([("x", [("c", 0, 81, "+")])], {}, 60, 1)[0]["status"] == "no_map"


def test_classify_wide_window_gives_descriptive_offsets():
    # The E9 v7 descriptive report reuses classify with a wider window; the status tolerance stays 1.
    records = [("plus", [("c", 100, 181, "+")]), ("minus", [("c", 100, 181, "-")])]  # anchors 160, 120
    maps = {"independent": [("c", 175, "+"), ("c", 105, "-"), ("c", 400, "+")]}
    assert {r["status"] for r in classify(records, maps, 60, 1)} == {"no_tss_in_tolerance"}
    wide = {r["record_id"]: r["offset"] for r in classify(records, maps, 60, 22)}
    assert wide == {"plus": 15, "minus": 15}
