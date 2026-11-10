"""Checks for eligibility criteria E7 (organism by accession) and E9 (crop anchor).

E7 compares a dataset's verbatim source designation with the organism named in
the FASTA header of the assembly its records map to, at genus and species
level after declared synonyms and spellings, and checks that the mapping left
no strict-DNA record inconsistent or unmapped. E9 checks a declared TSS index
of a long source record against an independent TSS table through the record's
single exact locus.
"""

from __future__ import annotations

import re
from typing import Iterable, Mapping, Sequence

ACCEPTED_STATUSES = frozenset({"verified", "ambiguous"})
_ACCESSION = re.compile(r"\s*\([^)]*\)\s*$")


def designation_tokens(
    designation: str,
    spellings: Mapping[str, str],
    synonyms: Mapping[str, str],
    species_synonyms: Mapping[str, str] | None = None,
) -> tuple[str, str]:
    """Return ``(genus, species)`` of a source designation, normalized for comparison.

    ``species_synonyms`` maps a lower-case "genus species" designation to the
    "genus species" name the assembly uses (a reclassified species).
    """

    words = _ACCESSION.sub("", designation).split()
    if len(words) < 2:
        raise ValueError(f"designation without genus and species: {designation!r}")
    genus = spellings.get(words[0].lower(), words[0])
    genus = synonyms.get(genus, genus)
    pair = f"{genus.lower()} {words[1].lower()}"
    renamed = (species_synonyms or {}).get(pair, pair).split()
    return renamed[0], renamed[1]


def header_organism(header: str) -> str:
    """Organism part of an NCBI FASTA header (after the accession, before the first comma)."""

    text = header.lstrip(">").split(maxsplit=1)
    if len(text) < 2:
        raise ValueError(f"FASTA header without description: {header!r}")
    return re.split(r",| complete genome| complete sequence", text[1])[0].strip()


def strain_tokens_found(designation: str, organism: str) -> list[str]:
    """Designation tokens after genus and species that also occur in the assembly organism."""

    words = _ACCESSION.sub("", designation).split()[2:]
    return [word for word in words if word in organism]


def e7_check(
    designation: str,
    organism: str,
    status_counts: Mapping[tuple[str, str], int],
    spellings: Mapping[str, str],
    synonyms: Mapping[str, str],
    species_synonyms: Mapping[str, str] | None = None,
    excluded: Mapping[str, int] | None = None,
) -> dict:
    """E7 result for one dataset.

    ``status_counts`` covers the strict-DNA records left after the declared
    exclusions; ``excluded`` (reason -> records) is reported, never blocking.
    """

    expected = designation_tokens(designation, spellings, synonyms, species_synonyms)
    found = tuple(word.lower() for word in organism.split()[:2])
    blocking = {
        f"{status}:{reason}": count
        for (status, reason), count in status_counts.items()
        if status not in ACCEPTED_STATUSES and not (status == "not_evaluated" and reason == "ambiguous_bases")
    }
    species_match = expected == found
    result = {
        "source_designation": designation,
        "assembly_organism": organism,
        "species_match": species_match,
        "strain_tokens_found": strain_tokens_found(designation, organism),
        "status_counts": {f"{s}:{r}" if r else s: n for (s, r), n in sorted(status_counts.items())},
        "blocking_statuses": blocking,
        "passed": species_match and not blocking,
    }
    if excluded is None:
        return result
    return {**result, "excluded_records": dict(sorted(excluded.items()))}


def tss_index_position(start: int, end: int, strand: str, index: int) -> int:
    """Genomic 0-based position of ``index`` in a record placed at ``[start, end)`` on ``strand``."""

    if not 0 <= index < end - start:
        raise ValueError("index outside the record")
    if strand == "+":
        return start + index
    if strand == "-":
        return end - 1 - index
    raise ValueError(f"unsupported strand {strand!r}")


def e9_check(
    records: Iterable[tuple[str, str, Sequence[tuple[str, int, int, str]]]],
    tss_windows: Mapping[tuple[str, int, str], str],
    index: int,
    window: tuple[int, int],
) -> dict:
    """Verify a TSS index for ``(record_id, sequence, loci)`` positives against ``(contig, tss, strand) -> window``."""

    outcome: dict[str, list[str]] = {"verified": [], "no_single_locus": [], "tss_not_in_table": [], "window_mismatch": []}
    for record_id, sequence, loci in records:
        if len(loci) != 1:
            outcome["no_single_locus"].append(record_id)
            continue
        contig, start, end, strand = loci[0]
        key = (contig, tss_index_position(start, end, strand, index), strand)
        if key not in tss_windows:
            outcome["tss_not_in_table"].append(record_id)
        elif sequence[window[0] : window[1]].upper() != tss_windows[key].upper():
            outcome["window_mismatch"].append(record_id)
        else:
            outcome["verified"].append(record_id)
    total = sum(len(ids) for ids in outcome.values())
    return {
        "positives": total,
        "counts": {name: len(ids) for name, ids in outcome.items()},
        "unverified_record_ids": sorted(r for name, ids in outcome.items() if name != "verified" for r in ids),
        "verified": total > 0 and len(outcome["verified"]) == total,
    }
