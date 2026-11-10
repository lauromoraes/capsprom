"""Independent checks of a homology-grouped build.

Deliberately shares no search, overlap, or distance code with the builder
(``homology_grouping``, ``genomic_overlap_audit``, ``near_duplicate_audit``):
exact loci come from a regular-expression scan, overlaps from a bisect search,
and Hamming distances from a vectorized all-pairs comparison.
"""

from __future__ import annotations

import bisect
import collections
import re
from typing import Iterable, Mapping, Sequence

import numpy as np

_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")
Locus = tuple[str, int, int, str]


def reverse_complement(sequence: str) -> str:
    return sequence.translate(_COMPLEMENT)[::-1]


def scan_loci(sequence: str, contigs: Mapping[str, str]) -> list[Locus]:
    """Every exact occurrence of ``sequence`` on both strands of every contig (overlapping hits included)."""

    forward = re.compile(f"(?={re.escape(sequence)})")
    reverse_query = reverse_complement(sequence)
    reverse = re.compile(f"(?={re.escape(reverse_query)})")
    length = len(sequence)
    found: set[Locus] = set()
    for name, genome in contigs.items():
        found.update((name, m.start(), m.start() + length, "+") for m in forward.finditer(genome))
        if reverse_query != sequence:
            found.update((name, m.start(), m.start() + length, "-") for m in reverse.finditer(genome))
        else:
            found.update((name, m.start(), m.start() + length, "+") for m in reverse.finditer(genome))
    return sorted(found)


class LocusIndex:
    """Exact both-strand locator over a sorted index of 2-bit-packed forward k-mers (k <= 32).

    A reverse-strand locus is a forward occurrence of the query's reverse
    complement. Windows containing a base other than A, C, G, T are not indexed,
    so they can never match an ACGT query.
    """

    def __init__(self, contigs: Mapping[str, str], k: int = 32):
        if not 1 <= k <= 32:
            raise ValueError("k must be between 1 and 32")
        self.k, self.contigs = k, contigs
        keys, owners, positions = [], [], []
        self.names = list(contigs)
        for owner, name in enumerate(self.names):
            codes = _CODE[np.frombuffer(contigs[name].encode(), dtype=np.uint8)]
            count = len(codes) - k + 1
            if count <= 0:
                continue
            key = np.zeros(count, dtype=np.uint64)
            invalid = np.zeros(count, dtype=bool)
            for offset in range(k):
                window = codes[offset : offset + count]
                invalid |= window > 3
                key = (key << np.uint64(2)) | (window & 3).astype(np.uint64)
            valid = np.nonzero(~invalid)[0]
            keys.append(key[valid])
            owners.append(np.full(len(valid), owner, dtype=np.int32))
            positions.append(valid.astype(np.int64))
        key = np.concatenate(keys) if keys else np.zeros(0, dtype=np.uint64)
        order = np.argsort(key, kind="stable")
        self.keys = key[order]
        self.owner = np.concatenate(owners)[order] if owners else np.zeros(0, dtype=np.int32)
        self.position = np.concatenate(positions)[order] if positions else np.zeros(0, dtype=np.int64)

    def _starts(self, query: str) -> list[tuple[str, int]]:
        prefix = 0
        for base in query[: self.k]:
            prefix = (prefix << 2) | "ACGT".index(base)
        value = np.uint64(prefix)
        low, high = np.searchsorted(self.keys, value, "left"), np.searchsorted(self.keys, value, "right")
        hits = []
        for owner, start in zip(self.owner[low:high].tolist(), self.position[low:high].tolist()):
            name = self.names[owner]
            if self.contigs[name][start : start + len(query)] == query:
                hits.append((name, start))
        return hits

    def loci(self, sequence: str) -> list[Locus]:
        if len(sequence) < self.k or not set(sequence) <= set("ACGT"):
            raise ValueError("query must be ACGT and at least k bases long")
        length = len(sequence)
        found = {(name, start, start + length, "+") for name, start in self._starts(sequence)}
        reverse = reverse_complement(sequence)
        if reverse != sequence:
            found |= {(name, start, start + length, "-") for name, start in self._starts(reverse)}
        return sorted(found)


def overlapping_pairs(loci: Mapping[str, Sequence[Locus]], max_length: int) -> set[tuple[str, str]]:
    """Record pairs sharing at least one base at any locus, on either strand."""

    by_contig: dict[str, list[tuple[int, int, str]]] = collections.defaultdict(list)
    for record_id, found in loci.items():
        for contig, start, end, _strand in found:
            by_contig[contig].append((start, end, record_id))
    pairs = set()
    for windows in by_contig.values():
        windows.sort()
        starts = [start for start, _, _ in windows]
        for start, end, record_id in windows:
            low = bisect.bisect_right(starts, start - max_length)
            high = bisect.bisect_left(starts, end)
            for other_start, other_end, other_id in windows[low:high]:
                if other_id != record_id and other_start < end and start < other_end:
                    pairs.add((min(record_id, other_id), max(record_id, other_id)))
    return pairs


def boundary(a: str, b: str) -> str | None:
    """``train_test``, ``inner_fold``, or None when two partition labels agree."""

    if a == b:
        return None
    return "train_test" if "test" in (a, b) else "inner_fold"


def crossing_counts(pairs: Iterable[tuple[str, str]], partition: Mapping[str, str], group: Mapping[str, str]) -> dict[str, int]:
    counts = {"pairs": 0, "train_test": 0, "inner_fold": 0, "different_group": 0}
    for left, right in pairs:
        counts["pairs"] += 1
        side = boundary(partition[left], partition[right])
        if side:
            counts[side] += 1
        if group[left] != group[right]:
            counts["different_group"] += 1
    return counts


_CODE = np.full(256, 4, dtype=np.uint8)
for _index, _base in enumerate(b"ACGT"):
    _CODE[_base] = _index


def hamming_pairs(sequences: Sequence[str], max_distance: int, chunk: int = 256) -> set[tuple[int, int]]:
    """Index pairs ``i < j`` of equal-length sequences within ``max_distance`` on either strand of ``j``."""

    if len({len(s) for s in sequences}) > 1:
        raise ValueError("sequences must have equal length")
    forward = _CODE[np.frombuffer("".join(sequences).encode(), dtype=np.uint8)].reshape(len(sequences), -1)
    reverse = (3 - forward)[:, ::-1]
    found = set()
    for begin in range(0, len(sequences), chunk):
        block = forward[begin : begin + chunk]
        for other in (forward, reverse):
            distance = (block[:, None, :] != other[None, :, :]).sum(axis=2)
            rows, cols = np.nonzero(distance <= max_distance)
            for row, col in zip((rows + begin).tolist(), cols.tolist()):
                if row != col:
                    found.add((min(row, col), max(row, col)))
    return found


def alignment_pairs(lines: Iterable[str], min_identity: float, min_coverage: float) -> tuple[set[tuple[str, str]], int]:
    """Pairs from MMseqs2 tabular hits meeting identity and coverage of both sequences; also the largest hit count per query."""

    pairs, per_query = set(), collections.Counter()
    for line in lines:
        fields = line.rstrip("\n").split("\t")
        if len(fields) < 10:
            continue
        query, target, identity = fields[0], fields[1], float(fields[2])
        qstart, qend, tstart, tend, qlen, tlen = (int(x) for x in fields[4:10])
        per_query[query] += 1
        if query == target:
            continue
        coverage = min((abs(qend - qstart) + 1) / qlen, (abs(tend - tstart) + 1) / tlen)
        if identity >= min_identity and coverage >= min_coverage:
            pairs.add((min(query, target), max(query, target)))
    return pairs, max(per_query.values(), default=0)


def components(ids: Sequence[str], pairs: Iterable[tuple[str, str]]) -> dict[str, int]:
    """Connected-component index of every id under ``pairs`` (union-find, numbered by first member)."""

    parent = {i: i for i in ids}

    def root(i: str) -> str:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for left, right in pairs:
        a, b = root(left), root(right)
        if a != b:
            parent[max(a, b)] = min(a, b)
    numbers: dict[str, int] = {}
    return {i: numbers.setdefault(root(i), len(numbers)) for i in ids}


def same_partition(first: Mapping[str, object], second: Mapping[str, object]) -> bool:
    """True when two labelings of the same ids induce the same blocks, whatever the block names."""

    if set(first) != set(second):
        return False
    forward: dict[object, object] = {}
    backward: dict[object, object] = {}
    for key, block in first.items():
        other = second[key]
        if forward.setdefault(block, other) != other or backward.setdefault(other, block) != block:
            return False
    return True
