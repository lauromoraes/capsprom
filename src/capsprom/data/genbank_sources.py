"""Source GenBank entries cited in the headers of the CNNProm mammalian negatives.

Human negative headers are old GenBank LOCUS lines (name, length, molecule,
division, date); NCBI does not index those names, so an entry is resolved by
metadata only (length, organism, genomic molecule, published on or before the
header date) and accepted only when exactly one entry qualifies. Sequence is
never used to resolve, so the later sequence comparison is not circular. Mouse
negative headers end with a bracketed list of one or more accessions.
"""

from __future__ import annotations

import re
from datetime import datetime

HUMAN_HEADER = re.compile(r"^(\S+)\s+(\d+) bp\s+(\S+)\s+(\S+)\s+(\d\d-[A-Z]{3}-\d{4})$")
MOUSE_ACCESSIONS = re.compile(r"\[\s*((?:[A-Z]{1,2}_?\d{5,8}(?:\.\d+)?\s*)+)\]\s*$")


def parse_human_header(header: str) -> dict | None:
    match = HUMAN_HEADER.match(header.strip())
    if match is None:
        return None
    name, length, molecule, division, date = match.groups()
    return {"locus": name, "length": int(length), "molecule": molecule, "division": division,
            "date": datetime.strptime(date, "%d-%b-%Y").strftime("%Y/%m/%d")}


def parse_mouse_accessions(header: str) -> tuple[str, ...]:
    match = MOUSE_ACCESSIONS.search(header)
    return tuple(token.split(".")[0] for token in match.group(1).split()) if match else ()


def human_search_term(parsed: dict) -> str:
    return (f'{parsed["length"]}[SLEN] AND "Homo sapiens"[ORGN] AND biomol_genomic[PROP] '
            f'AND 1980/01/01:{parsed["date"]}[PDAT]')


def best_cited(alignments, cited: set[str]) -> tuple[str, int | str, bool]:
    """Class of a record against its cited entries: exact, divergent, or absent; plus whether another entry is closer."""

    own = [a.edit_distance for a in alignments if a.contig.split(".")[0] in cited]
    other = [a.edit_distance for a in alignments if a.contig.split(".")[0] not in cited]
    best = min(own, default="")
    closer_elsewhere = bool(other) and (best == "" or min(other) < best)
    if best == "":
        return "not_in_cited_entry", best, closer_elsewhere
    return ("exact_in_cited_entry" if best == 0 else "divergent_from_cited_entry"), best, closer_elsewhere
