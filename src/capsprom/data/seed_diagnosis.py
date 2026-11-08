"""Seed diagnosis of records without an exact genome locus.

Each record is tiled by k-mer seeds (non-overlapping, plus one seed ending at the
last base). Exact seed hits imply a placement of the whole record; seeds that
agree on contig, strand, and placement (within an indel tolerance) form a
cluster. A record whose best cluster holds two or more seeds is a probable
divergent copy at that place; a record with no seed hit does not come from the
searched genome as far as exact 32-mers can tell. This is a diagnostic only: it
assigns no locus and changes no mapping status.
"""

from __future__ import annotations

import collections
from typing import Mapping, Sequence

from .exact_mapping import Locus

CATEGORIES = ("colinear_all_seeds", "colinear_partial", "single_seed", "repeat_seeds_only", "no_seed_hit")


def seed_offsets(length: int, k: int = 32) -> list[int]:
    if length < k:
        raise ValueError("record shorter than one seed")
    offsets = list(range(0, length - k + 1, k))
    if offsets[-1] != length - k:
        offsets.append(length - k)
    return offsets


def implied_start(locus: Locus, offset: int, length: int, k: int) -> tuple[str, str, int]:
    """Contig, record strand, and forward start of the whole record implied by one seed hit."""

    if locus.strand == "-":
        return locus.contig, "-", locus.start - (length - offset - k)
    return locus.contig, "+", locus.start - offset


def classify(
    length: int,
    seed_hits: Mapping[int, Sequence[Locus]],
    repetitive: set[int],
    k: int = 32,
    tolerance: int = 8,
) -> dict:
    """Classify one record from its seed hits (``offset -> loci``); ``repetitive`` seeds were capped."""

    offsets = seed_offsets(length, k)
    anchors = collections.defaultdict(list)
    for offset in offsets:
        if offset in repetitive:
            continue
        for locus in seed_hits.get(offset, ()):
            contig, strand, start = implied_start(locus, offset, length, k)
            anchors[(contig, strand)].append((start, offset))
    best, best_place = 0, None
    for (contig, strand), found in anchors.items():
        found.sort()
        low = 0
        for high in range(len(found)):
            while found[high][0] - found[low][0] > tolerance:
                low += 1
            support = len({offset for _, offset in found[low : high + 1]})
            if support > best:
                best, best_place = support, (contig, strand, found[low][0])
    usable = [o for o in offsets if o not in repetitive]
    hit_seeds = sum(bool(seed_hits.get(o)) for o in usable)
    if best >= 2 and best == len(usable):
        category = "colinear_all_seeds"
    elif best >= 2:
        category = "colinear_partial"
    elif hit_seeds >= 1:
        category = "single_seed"
    elif any(o in repetitive for o in offsets):
        category = "repeat_seeds_only"
    else:
        category = "no_seed_hit"
    return {
        "category": category,
        "seeds": len(offsets),
        "repetitive_seeds": len(repetitive & set(offsets)),
        "seeds_with_hits": hit_seeds,
        "best_cluster_seeds": best,
        "best_place": best_place,
    }
