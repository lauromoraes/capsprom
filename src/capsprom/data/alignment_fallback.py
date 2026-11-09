"""Stage B3 of the reference coordinate mapping protocol: classify Bowtie 2 end-to-end alignments.

Only records that stage B2 left without an exact locus are aligned. Each SAM
alignment is classed by the protocol's version-1 acceptance rule:

- ``exact``: edit distance 0 (not expected, since B2 found none);
- ``iupac_compatible``: every difference is a substitution against a non-ACGT
  reference base (read from the ``MD:Z`` tag);
- ``divergent``: ``1 <= NM <= max(1, floor(0.02 x length))``;
- ``above_threshold``: aligned end to end but with more edits. This class is
  diagnostic and is not an accepted candidate.

Coordinates are 0-based half-open on the forward strand, as in B2; strand ``-``
means the read aligned as its reverse complement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ACCEPTED = ("exact", "iupac_compatible", "divergent")
_CIGAR = re.compile(r"(\d+)([MIDNSHP=X])")
_MD = re.compile(r"(\d+)|(\^[A-Za-z]+)|([A-Za-z])")


@dataclass(frozen=True)
class Alignment:
    read: str
    contig: str
    start: int
    end: int
    strand: str
    edit_distance: int
    match_class: str


def max_edits(length: int, fraction: float = 0.02) -> int:
    return max(1, int(length * fraction))


def reference_span(cigar: str) -> int:
    return sum(int(size) for size, op in _CIGAR.findall(cigar) if op in "MDN=X")


def has_clipping(cigar: str) -> bool:
    return any(op in "SH" for _, op in _CIGAR.findall(cigar))


def md_mismatch_bases(md: str) -> list[str]:
    """Reference bases at substitutions (deletions excluded)."""

    return [mismatch.upper() for _, deletion, mismatch in _MD.findall(md) if mismatch]


def classify_alignment(edit_distance: int, md: str, cigar: str, length: int, fraction: float = 0.02) -> str:
    if edit_distance == 0:
        return "exact"
    substitutions = md_mismatch_bases(md)
    indels = any(op in "ID" for _, op in _CIGAR.findall(cigar))
    if not indels and len(substitutions) == edit_distance and all(base not in "ACGT" for base in substitutions):
        return "iupac_compatible"
    if edit_distance <= max_edits(length, fraction):
        return "divergent"
    return "above_threshold"


def parse_sam_line(line: str, lengths: dict[str, int], fraction: float = 0.02) -> Alignment | None:
    """One SAM alignment line, or ``None`` for headers and unaligned reads."""

    if line.startswith("@"):
        return None
    fields = line.rstrip("\n").split("\t")
    flag = int(fields[1])
    if flag & 4:
        return None
    cigar = fields[5]
    if has_clipping(cigar):
        raise ValueError(f"clipped alignment in end-to-end mode: {fields[0]}")
    tags = {field[:2]: field[5:] for field in fields[11:]}
    edit_distance = int(tags["NM"])
    start = int(fields[3]) - 1
    return Alignment(
        read=fields[0],
        contig=fields[2],
        start=start,
        end=start + reference_span(cigar),
        strand="-" if flag & 16 else "+",
        edit_distance=edit_distance,
        match_class=classify_alignment(edit_distance, tags.get("MD", ""), cigar, lengths[fields[0]], fraction),
    )


def record_result(alignments: list[Alignment], cap: int, assembly_evidence: str, label_conflict: bool) -> dict:
    """Protocol record status after B3 for one record that B2 left unmapped."""

    accepted = [a for a in alignments if a.match_class in ACCEPTED]
    truncated = len(alignments) >= cap
    reasons = ["label_conflict"] if label_conflict else []
    if truncated:
        reasons.insert(0, "search_truncated")
    if not accepted:
        status, reasons = "unmapped", ["no_candidate", *reasons]
    elif len(accepted) > 1 or truncated:
        status = "ambiguous"
        if len(accepted) > 1:
            reasons.insert(0, "multiple_loci")
    elif accepted[0].match_class == "divergent":
        status, reasons = "inconsistent", ["sequence_divergence", *reasons]
    elif assembly_evidence in ("declared", "verified"):
        status = "verified"
    else:
        status = "inconsistent"
        reasons = ["assembly_inferred" if assembly_evidence == "inferred" else "assembly_mismatch", *reasons]
    best = min((a.edit_distance for a in alignments), default="")
    return {
        "status": status,
        "status_reason": ";".join(reasons),
        "n_alignments": len(alignments),
        "n_candidates": len(accepted),
        "n_candidates_truncated": truncated,
        "n_divergent": sum(a.match_class == "divergent" for a in alignments),
        "n_iupac_compatible": sum(a.match_class == "iupac_compatible" for a in alignments),
        "n_above_threshold": sum(a.match_class == "above_threshold" for a in alignments),
        "min_edit_distance": best,
    }
