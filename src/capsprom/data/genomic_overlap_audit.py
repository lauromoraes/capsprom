"""Count overlapping genomic windows across the partitions of a grouped build.

Records are placed by unique exact both-strand search over every contig of one
assembly. A record found once on each of two contigs is multi-locus, so it stays
without coordinates, as in the homology protocol. The depth measurement instead
evaluates every locus and keeps each pair's closest placement. Nothing here
changes a build.
"""

from __future__ import annotations

import collections
from dataclasses import dataclass
from typing import Mapping, Sequence

from .exact_mapping import reverse_complement
from .homology_grouping import GroupingRecord, _occurrences, genomic_overlap_edges, place_unique_windows

PAIRS = ("positive", "negative", "mixed")
BOUNDARIES = ("train_test", "inner_fold")
SHARED_BINS = ((65, "65+"), (41, "41-64"), (21, "21-40"), (11, "11-20"), (1, "1-10"))
Locus = tuple[str, int, int, str]


@dataclass(frozen=True)
class PairOverlap:
    """Closest placement of two records; ``shared`` is negative for a gap between windows."""

    shared: int
    same_strand: bool
    involves_multi_locus: bool


def place_on_assembly(
    records: Sequence[GroupingRecord], contigs: Mapping[str, str]
) -> tuple[list[GroupingRecord], dict[str, int]]:
    """Return records with coordinates where the assembly-wide match is unique."""

    reverse = {name: reverse_complement(genome) for name, genome in contigs.items()}
    unique: dict[str, list[GroupingRecord]] = collections.defaultdict(list)
    counts = {"records": len(records), "placed": 0, "multi_locus": 0, "unplaced": 0}
    for record in records:
        hits = {
            name: len(_occurrences(contigs[name], record.sequence)) + len(_occurrences(reverse[name], record.sequence))
            for name in contigs
        }
        total = sum(hits.values())
        if total == 0:
            counts["unplaced"] += 1
        elif total > 1:
            counts["multi_locus"] += 1
        else:
            unique[next(name for name, found in hits.items() if found)].append(record)
    placed = {
        record.record_id: record
        for name, members in unique.items()
        for record in place_unique_windows(members, name, contigs[name])
    }
    counts["placed"] = len(placed)
    return [placed.get(record.record_id, record) for record in records], counts


def crossing_overlap_counts(records: Sequence[GroupingRecord], assignment: Mapping[str, str]) -> dict[str, int]:
    """Count overlap edges by boundary and pair type; ``assignment`` is a build's ``partition``."""

    counts = {"overlap_edges": 0}
    counts.update({f"{boundary}_{pair}": 0 for boundary in BOUNDARIES for pair in PAIRS})
    labels = {record.record_id: record.label for record in records}
    for left, right in genomic_overlap_edges(records):
        counts["overlap_edges"] += 1
        a, b = assignment[left], assignment[right]
        if a == b:
            continue
        boundary = "train_test" if "test" in (a, b) else "inner_fold"
        pair = "mixed" if labels[left] != labels[right] else "positive" if labels[left] == 1 else "negative"
        counts[f"{boundary}_{pair}"] += 1
    for boundary in BOUNDARIES:
        counts[f"{boundary}_total"] = sum(counts[f"{boundary}_{pair}"] for pair in PAIRS)
    return counts


def enumerate_loci(records: Sequence[GroupingRecord], contigs: Mapping[str, str]) -> dict[str, list[Locus]]:
    """Return every exact locus of each record, over all contigs and both strands."""

    reverse = {name: reverse_complement(genome) for name, genome in contigs.items()}
    loci: dict[str, list[Locus]] = {}
    for record in records:
        length = len(record.sequence)
        found: list[Locus] = []
        for name, genome in contigs.items():
            found += [(name, hit, hit + length, "+") for hit in _occurrences(genome, record.sequence)]
            found += [
                (name, len(genome) - hit - length, len(genome) - hit, "-")
                for hit in _occurrences(reverse[name], record.sequence)
            ]
        loci[record.record_id] = found
    return loci


def closest_pairs(loci: Mapping[str, Sequence[Locus]], reach: int) -> dict[tuple[str, str], PairOverlap]:
    """Find record pairs within ``reach`` bases at any locus, keeping their closest placement."""

    by_contig: dict[str, list[tuple[int, int, str, str]]] = collections.defaultdict(list)
    for record_id, found in loci.items():
        for contig, start, end, strand in found:
            by_contig[contig].append((start, end, strand, record_id))
    pairs: dict[tuple[str, str], PairOverlap] = {}
    for windows in by_contig.values():
        windows.sort()
        active: list[tuple[int, int, str, str]] = []
        for window in windows:
            start, end, strand, record_id = window
            active = [other for other in active if other[1] + reach >= start]
            for other in active:
                if other[3] == record_id:
                    continue
                key = (min(record_id, other[3]), max(record_id, other[3]))
                shared = min(end, other[1]) - start
                if key not in pairs or shared > pairs[key].shared:
                    multi = len(loci[record_id]) > 1 or len(loci[other[3]]) > 1
                    pairs[key] = PairOverlap(shared, strand == other[2], multi)
            active.append(window)
    return pairs


def every_locus_overlap_edges(loci: Mapping[str, Sequence[Locus]], min_shared: int = 1) -> set[tuple[str, str]]:
    """Edges of ``configs/homology_grouping_v2.yaml``: any locus of one record shares ``min_shared`` bases with any locus of another."""

    if min_shared < 1:
        raise ValueError("min_shared must be at least one base")
    return {pair for pair, overlap in closest_pairs(loci, 0).items() if overlap.shared >= min_shared}


def shared_bin(shared: int) -> str:
    if shared <= 0:
        return "gap"
    return next(label for low, label in SHARED_BINS if shared >= low)


def crossing_depth_counts(
    pairs: Mapping[tuple[str, str], PairOverlap], labels: Mapping[str, int], assignment: Mapping[str, str]
) -> collections.Counter:
    """Count crossing pairs by boundary, pair type, record scope, shared length, and strand."""

    counts: collections.Counter = collections.Counter()
    for (left, right), overlap in pairs.items():
        a, b = assignment[left], assignment[right]
        if a == b:
            continue
        boundary = "train_test" if "test" in (a, b) else "inner_fold"
        pair = "mixed" if labels[left] != labels[right] else "positive" if labels[left] == 1 else "negative"
        scope = "multi_locus" if overlap.involves_multi_locus else "unique"
        strand = "same" if overlap.same_strand else "opposite"
        counts[(boundary, pair, scope, shared_bin(overlap.shared), strand)] += 1
    return counts


PAIR_TYPES = ("positive_positive", "positive_negative", "negative_negative")


def pair_type(left: int, right: int) -> str:
    return PAIR_TYPES[2 - left - right]


def pair_type_overlap_edges(
    loci: Mapping[str, Sequence[Locus]], labels: Mapping[str, int], min_shared: Mapping[str, int]
) -> tuple[set[tuple[str, str]], dict[tuple[str, str], PairOverlap]]:
    """Edges of ``configs/homology_grouping_v4.yaml``: a pair is joined when its closest
    placement shares at least the bases set for its label pair type.

    Also returns the overlapping pairs left below their threshold, so a build can report
    which of them end up in different partitions.
    """

    if set(min_shared) != set(PAIR_TYPES) or min(min_shared.values()) < 1:
        raise ValueError(f"min_shared needs every pair type {PAIR_TYPES} with at least one base")
    edges: set[tuple[str, str]] = set()
    below: dict[tuple[str, str], PairOverlap] = {}
    for pair, overlap in closest_pairs(loci, 0).items():
        if overlap.shared < 1:
            continue
        if overlap.shared >= min_shared[pair_type(labels[pair[0]], labels[pair[1]])]:
            edges.add(pair)
        else:
            below[pair] = overlap
    return edges, below


def overlap_edges_for_rule(
    loci: Mapping[str, Sequence[Locus]], labels: Mapping[str, int], rule: Mapping
) -> tuple[set[tuple[str, str]], dict[tuple[str, str], PairOverlap]]:
    """Genomic-overlap edges of a homology grouping protocol (version 3 or 4)."""

    if "minimum_shared_bases_by_pair_type" in rule:
        return pair_type_overlap_edges(loci, labels, rule["minimum_shared_bases_by_pair_type"])
    return every_locus_overlap_edges(loci, rule["minimum_shared_bases"]), {}


def residual_crossings(
    below: Mapping[tuple[str, str], PairOverlap], labels: Mapping[str, int], assignment: Mapping[str, str],
    bins: Sequence[int],
) -> dict[str, int]:
    """Count below-threshold overlapping pairs in different partitions by boundary, pair type,
    and shared-length bin; ``bins`` are ascending lower bounds starting at 1."""

    counts: collections.Counter = collections.Counter()
    for (left, right), overlap in below.items():
        a, b = assignment[left], assignment[right]
        if a == b:
            continue
        boundary = "train_test" if "test" in (a, b) else "inner_fold"
        low = max(edge for edge in bins if overlap.shared >= edge)
        counts[f"{boundary}|{pair_type(labels[left], labels[right])}|shared>={low}"] += 1
    return dict(sorted(counts.items()))
