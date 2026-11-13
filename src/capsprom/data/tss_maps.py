"""Read published primary TSS tables and classify positives against them (E9 v4).

Used by ``scripts/audit_tss_verification.py`` under
``configs/prokaryotic_eligibility_audit_v4.yaml``. Tables come from article
supplements (xlsx, xls, or GFF inside zip bundles); the xlsx reader uses only
the standard library.
"""

from __future__ import annotations

import bisect
import io
import re
import zipfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from xml.etree import ElementTree

STATUSES = (
    "independently_verified",
    "extraction_verified",
    "no_tss_in_tolerance",
    "ambiguous_locus",
    "no_map",
)
ROLE_STATUS = {"independent": "independently_verified", "source": "extraction_verified"}
DEFAULT_STRANDS = {
    "+": "+",
    "-": "-",
    "plus": "+",
    "minus": "-",
    "fwd": "+",
    "rev": "-",
    "forward": "+",
    "reverse": "-",
    "+'": "+",
    "-'": "-",
    "'+'": "+",
    "'-'": "-",
}
_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def read_member(bundle: bytes, member: str) -> bytes:
    """Bytes of ``member`` in a zip bundle; ``!`` separates nested archives."""

    data = bundle
    for part in member.split("!"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            data = archive.read(part)
    return data


def xlsx_rows(data: bytes) -> dict[str, list[list[str]]]:
    """All sheets of an xlsx workbook as rows of cell strings."""

    archive = zipfile.ZipFile(io.BytesIO(data))
    shared = []
    if "xl/sharedStrings.xml" in archive.namelist():
        for item in ElementTree.fromstring(archive.read("xl/sharedStrings.xml")).findall(
            "m:si", _NS
        ):
            shared.append("".join(text.text or "" for text in item.iter(f"{{{_NS['m']}}}t")))
    targets = {
        rel.get("Id"): rel.get("Target")
        for rel in ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    }
    sheets = {}
    for sheet in ElementTree.fromstring(archive.read("xl/workbook.xml")).find("m:sheets", _NS):
        target = targets[sheet.get(f"{{{_NS['r']}}}id")].lstrip("/")
        target = target if target.startswith("xl/") else f"xl/{target}"
        rows = []
        for row in ElementTree.fromstring(archive.read(target)).iter(f"{{{_NS['m']}}}row"):
            cells = {}
            for cell in row.findall("m:c", _NS):
                kind, value = cell.get("t"), cell.find("m:v", _NS)
                if kind == "inlineStr":
                    text = "".join(t.text or "" for t in cell.iter(f"{{{_NS['m']}}}t"))
                elif value is None:
                    continue
                else:
                    text = shared[int(value.text)] if kind == "s" else value.text or ""
                cells[_column(cell.get("r"))] = text
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
        sheets[sheet.get("name")] = rows
    return sheets


def xls_rows(data: bytes) -> dict[str, list[list[str]]]:
    """All sheets of a legacy xls workbook as rows of cell strings."""

    import pandas as pd

    frames = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=str)
    return {
        name: [["" if pd.isna(v) else str(v) for v in row] for row in frame.values.tolist()]
        for name, frame in frames.items()
    }


def parse_table(
    rows: Sequence[Sequence[str]], spec: Mapping, with_base: bool = False
) -> tuple[list[tuple], Counter]:
    """TSSs ``(contig, zero_based_position, strand)`` from a sheet, following ``spec``.

    ``spec`` keys: ``header`` (cell values that identify the header row),
    ``position`` and optional ``position_occurrence`` (column name and which
    repeat of it), optional ``position_minus``/``position_minus_occurrence``
    (another column for minus-strand rows), ``strand``, optional
    ``strand_map``, and either ``contig`` (a column) or ``contig_value``, with
    optional ``contig_map`` to rename table contigs to assembly contigs.
    With ``with_base``, each TSS also carries the base declared in
    ``base_column`` (its first character, or its last with ``base_at: last``).
    """

    header_cells = [str(cell).strip() for cell in spec["header"]]
    start = next(
        (
            i
            for i, row in enumerate(rows)
            if all(c in [str(v).strip() for v in row] for c in header_cells)
        ),
        None,
    )
    if start is None:
        raise ValueError(f"header {header_cells} not found")
    header = [str(v).strip() for v in rows[start]]

    def column(name: str, occurrence: int = 0) -> int:
        hits = [i for i, value in enumerate(header) if value == name]
        if len(hits) <= occurrence:
            raise ValueError(f"column {name!r} occurrence {occurrence} not found")
        return hits[occurrence]

    position = column(spec["position"], spec.get("position_occurrence", 0))
    minus = (
        column(spec["position_minus"], spec.get("position_minus_occurrence", 0))
        if "position_minus" in spec
        else position
    )
    strand_col = column(spec["strand"])
    contig_col = column(spec["contig"]) if "contig" in spec else None
    strands = {str(k).lower(): v for k, v in (spec.get("strand_map") or DEFAULT_STRANDS).items()}
    contig_map = spec.get("contig_map", {})
    base_col = column(spec["base_column"]) if with_base else None
    out, skipped = [], Counter()
    for row in rows[start + 1 :]:
        cell = lambda i: str(row[i]).strip() if i < len(row) else ""  # noqa: E731
        strand = strands.get(cell(strand_col).lower())
        if strand is None:
            skipped["strand"] += 1
            continue
        raw = cell(minus if strand == "-" else position)
        if not re.fullmatch(r"\d+(\.0)?", raw):
            skipped["position"] += 1
            continue
        contig = cell(contig_col) if contig_col is not None else spec["contig_value"]
        contig = contig_map.get(contig, contig)
        if contig is None or contig == "":
            skipped["contig"] += 1
            continue
        found = (contig, int(float(raw)) - 1, strand)
        if base_col is not None:
            declared = cell(base_col)
            found += (
                (declared[-1] if spec.get("base_at") == "last" else declared[0])
                if declared
                else "",
            )
        out.append(found)
    return out, skipped


def parse_gff(text: str, feature: str, contig_map: Mapping[str, str]) -> list[tuple[str, int, str]]:
    """TSSs from GFF lines of type ``feature``; the TSS is the 5' end on its strand."""

    out = []
    for line in text.splitlines():
        fields = line.rstrip("\r").split("\t")
        if line.startswith("#") or len(fields) < 9 or fields[2] != feature or fields[6] not in "+-":
            continue
        start, end = int(fields[3]) - 1, int(fields[4]) - 1
        out.append(
            (contig_map.get(fields[0], fields[0]), start if fields[6] == "+" else end, fields[6])
        )
    return out


def base_concordance(
    tss: Iterable[tuple[str, int, str, str]], genome: Mapping[str, str]
) -> dict[str, int]:
    """Count TSSs whose genomic base (on their strand) equals a table-declared base."""

    counts = Counter()
    for contig, pos, strand, declared in tss:
        sequence = genome.get(contig)
        if sequence is None or not 0 <= pos < len(sequence) or not declared:
            counts["not_checked"] += 1
            continue
        base = (
            sequence[pos].upper() if strand == "+" else _COMPLEMENT.get(sequence[pos].upper(), "N")
        )
        counts["match" if base == declared[0].upper().replace("U", "T") else "mismatch"] += 1
    return dict(counts)


def carry_positions(
    tss: Iterable[tuple[str, int, str]],
    source: Mapping[str, str],
    target: Mapping[str, str],
    flank: int,
) -> tuple[list[tuple[str, int, str]], Counter]:
    """Carry TSSs to ``target`` by an exact, unique match of the ``±flank`` window (either strand)."""

    out, counts = [], Counter()
    for contig, pos, strand in tss:
        sequence = source.get(contig, "")
        if pos - flank < 0 or pos + flank + 1 > len(sequence):
            counts["edge"] += 1
            continue
        probe = sequence[pos - flank : pos + flank + 1].upper()
        hits = []
        for name, other in target.items():
            upper = other.upper()
            for oriented, flip in ((probe, False), (_revcomp(probe), True)):
                at = upper.find(oriented)
                while at != -1 and len(hits) < 2:
                    hits.append(
                        (name, at + flank, ("-" if strand == "+" else "+") if flip else strand)
                    )
                    at = upper.find(oriented, at + 1)
        if len(hits) == 1:
            out.append(hits[0])
            counts["carried"] += 1
        else:
            counts["not_unique" if hits else "not_found"] += 1
    return out, counts


def classify(
    records: Iterable[tuple[str, Sequence[tuple[str, int, int, str]]]],
    maps: Mapping[str, Iterable[tuple[str, int, str]]],
    index: int,
    tolerance: int,
) -> list[dict]:
    """One status per record; ``maps`` is keyed by role (``independent`` or ``source``).

    The signed offset is TSS minus record anchor, oriented on the record's
    strand (positive = the map TSS lies downstream of the anchor).
    """

    lookup = {role: _index_by_strand(tss) for role, tss in maps.items()}
    rows = []
    for record_id, loci in records:
        row = {"record_id": record_id, "status": "", "offset": "", "role": ""}
        if not lookup:
            row["status"] = "no_map"
        elif len(loci) != 1:
            row["status"] = "ambiguous_locus"
        else:
            contig, start, end, strand = loci[0]
            anchor = start + index if strand == "+" else end - 1 - index
            row["status"] = "no_tss_in_tolerance"
            for role in ("independent", "source"):
                positions = lookup.get(role, {}).get((contig, strand), [])
                nearest = _nearest(positions, anchor)
                if nearest is not None and abs(nearest - anchor) <= tolerance:
                    delta = nearest - anchor
                    row.update(
                        status=ROLE_STATUS[role],
                        offset=delta if strand == "+" else -delta,
                        role=role,
                    )
                    break
        rows.append(row)
    return rows


def _index_by_strand(tss: Iterable[tuple[str, int, str]]) -> dict[tuple[str, str], list[int]]:
    out: dict[tuple[str, str], list[int]] = {}
    for contig, pos, strand in tss:
        out.setdefault((contig, strand), []).append(pos)
    return {key: sorted(set(values)) for key, values in out.items()}


def _nearest(positions: Sequence[int], value: int) -> int | None:
    i = bisect.bisect_left(positions, value)
    candidates = [positions[j] for j in (i - 1, i) if 0 <= j < len(positions)]
    return min(candidates, key=lambda p: (abs(p - value), p)) if candidates else None


def _column(reference: str) -> int:
    number = 0
    for char in re.match(r"[A-Z]+", reference).group():
        number = number * 26 + ord(char) - 64
    return number - 1


_COMPLEMENT = {"A": "T", "C": "G", "G": "C", "T": "A", "N": "N"}


def _revcomp(sequence: str) -> str:
    return "".join(_COMPLEMENT.get(base, "N") for base in reversed(sequence))
