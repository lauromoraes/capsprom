"""Pilot V (configs/modeling_pilot_v_v1.yaml): strand-swapped label augmentation.

This module holds the divergent-TSS exclusion of the contract (augmentation.divergent_exclusion):
a training positive is not augmented if an annotated TSS on the opposite strand lies within 25 bp
of its own. The annotated TSSs are the positive records of the dataset's own source collection,
placed by their single reference locus and the canonical TSS index. The runner comes later.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping

from .data.eligibility_audit import tss_index_position

DIVERGENT_WINDOW_BP = 25

Locus = tuple[str, int, int, str]  # contig, 0-based start, end (exclusive), strand


def positive_tss(
    positives: Iterable[tuple[str, int]], loci: Mapping[str, list[Locus]]
) -> tuple[dict[str, tuple[str, int, str]], list[str]]:
    """TSS (contig, position, strand) of each positive ``(record_id, tss_index)`` with exactly one locus,
    and the record_ids that have none or several."""

    placed, unplaced = {}, []
    for record_id, index in positives:
        candidates = loci.get(record_id, [])
        if len(candidates) != 1:
            unplaced.append(record_id)
            continue
        contig, start, end, strand = candidates[0]
        placed[record_id] = (contig, tss_index_position(start, end, strand, index), strand)
    return placed, unplaced


def divergent_exclusions(
    train_positives: Iterable[str],
    tss: Mapping[str, tuple[str, int, str]],
    window: int = DIVERGENT_WINDOW_BP,
) -> list[str]:
    """Training positives with an annotated TSS on the opposite strand of the same contig within ``window`` bp."""

    by_strand: dict[tuple[str, str], list[int]] = {}
    for contig, position, strand in tss.values():
        by_strand.setdefault((contig, strand), []).append(position)
    for positions in by_strand.values():
        positions.sort()
    opposite = {"+": "-", "-": "+"}
    excluded = []
    for record_id in train_positives:
        if record_id not in tss:
            continue
        contig, position, strand = tss[record_id]
        others = by_strand.get((contig, opposite[strand]), [])
        if bisect_right(others, position + window) > bisect_left(others, position - window):
            excluded.append(record_id)
    return sorted(excluded)
