"""Explain records without an exact locus in the current assembly by the assembly that EPDnew used.

Each record has an exact-locus count in the current assembly (mapping v5,
stage B2) and in the old assembly (hg19 or mm9). A record that is exact at a
single old locus is lifted to the current assembly by the UCSC chain, and the
lifted interval is compared with the record's B3 alignments there.
"""

from __future__ import annotations

from typing import Sequence

from .alignment_fallback import Alignment
from .chain_lift import Lift

CATEGORIES = (
    "old_single_lifted_to_b3_locus",
    "old_single_lifted_without_b3_alignment",
    "old_single_lifted_partially",
    "old_single_lift_failed",
    "old_multiple_loci",
    "old_absent",
)


def presence(current_loci: int, old_loci: int) -> str:
    return {(True, True): "both", (True, False): "current_only", (False, True): "old_only", (False, False): "neither"}[
        (current_loci > 0, old_loci > 0)
    ]


def explain(old_loci: int, lifted: Lift | None, b3: Sequence[Alignment], tolerance: int = 8) -> tuple[str, int | str]:
    """Category of one record unmapped in the current assembly, and the B3 edit distance at the lifted locus."""

    if old_loci == 0:
        return "old_absent", ""
    if old_loci > 1:
        return "old_multiple_loci", ""
    if lifted is None:
        return "old_single_lift_failed", ""
    if lifted.mapped_fraction < 1:
        return "old_single_lifted_partially", ""
    near = [
        a for a in b3
        if a.contig == lifted.contig and a.strand == lifted.strand and abs(a.start - lifted.start) <= tolerance
    ]
    if not near:
        return "old_single_lifted_without_b3_alignment", ""
    return "old_single_lifted_to_b3_locus", min(a.edit_distance for a in near)
