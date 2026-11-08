"""Exact both-strand search of many equal-purpose queries over a large twoBit genome.

The bacterial mapping loads whole genomes as strings, which does not fit a
mammalian assembly in workstation memory. This scanner keeps only the queries'
32-mer prefixes in memory, decodes one contig at a time into base codes, and
streams its k-mers in chunks. Every candidate is verified over the full query
length. Only A/C/G/T reference bases are matched: windows containing N are
never candidates, so IUPAC-compatible matches are not searched (declared in the
mapping config). Results follow the conventions of ``exact_mapping.find_exact``:
0-based half-open forward-strand coordinates, a ``-`` locus for a forward
occurrence of the reverse complement, and ``.`` for a palindromic interval.
"""

from __future__ import annotations

import collections
from typing import Iterable, Mapping

import numpy as np

from .exact_mapping import Locus, reverse_complement
from .twobit import TwoBitGenome

_TWOBIT_TO_ACGT = np.array([3, 1, 0, 2], dtype=np.uint8)  # twoBit order T, C, A, G
_ASCII = np.full(256, 4, dtype=np.uint8)
for _code, _base in enumerate(b"ACGT"):
    _ASCII[_base] = _code


def contig_codes(genome: TwoBitGenome, name: str) -> np.ndarray:
    """Base codes of one contig (A=0, C=1, G=2, T=3, N=4); soft-masking is ignored."""

    metadata = genome._metadata_for(name)
    packed_size = (metadata.dna_size + 3) // 4
    genome._handle.seek(metadata.packed_offset)
    packed = np.frombuffer(genome._handle.read(packed_size), dtype=np.uint8)
    if len(packed) != packed_size:
        raise ValueError(f"truncated packed DNA for {name}")
    codes = np.empty(packed_size * 4, dtype=np.uint8)
    for slot in range(4):
        codes[slot::4] = (packed >> (6 - 2 * slot)) & 3
    codes = _TWOBIT_TO_ACGT[codes[: metadata.dna_size]]
    for start, size in metadata.n_blocks:
        codes[start : start + size] = 4
    return codes


def encode(sequence: str) -> np.ndarray:
    return _ASCII[np.frombuffer(sequence.encode("ascii"), dtype=np.uint8)]


class ExactScanner:
    """Collects every exact locus of a fixed set of A/C/G/T queries."""

    def __init__(self, queries: Iterable[str], k: int = 32, max_hits: int | None = None):
        if not 1 <= k <= 32:
            raise ValueError("k must be between 1 and 32")
        self.k = k
        self.max_hits = max_hits
        self.truncated: set[str] = set()
        self.targets: dict[int, list[tuple[str, np.ndarray, str]]] = collections.defaultdict(list)
        self.hits: dict[str, set[Locus]] = {}
        for query in sorted(set(queries)):
            if len(query) < k or not set(query) <= set("ACGT"):
                raise ValueError("queries must be A/C/G/T and at least k bases long")
            self.hits[query] = set()
            reverse = reverse_complement(query)
            if reverse == query:
                self.targets[self._key(query)].append((query, encode(query), "."))
            else:
                self.targets[self._key(query)].append((query, encode(query), "+"))
                self.targets[self._key(reverse)].append((query, encode(reverse), "-"))
        self.keys = np.array(sorted(self.targets), dtype=np.uint64)

    def _key(self, sequence: str) -> int:
        value = 0
        for base in sequence[: self.k]:
            value = (value << 2) | "ACGT".index(base)
        return value

    def scan(self, name: str, codes: np.ndarray, chunk: int = 1 << 24) -> int:
        """Add the loci found on one contig; return the number of candidate windows."""

        k, size = self.k, len(codes)
        candidates = 0
        for begin in range(0, max(size - k + 1, 0), chunk):
            end = min(begin + chunk, size - k + 1)
            window = codes[begin : end + k - 1]
            count = end - begin
            invalid = np.convolve((window == 4).astype(np.int32), np.ones(k, dtype=np.int32), "valid")[:count] > 0
            key = np.zeros(count, dtype=np.uint64)
            for offset in range(k):
                key = (key << np.uint64(2)) | (window[offset : offset + count] & 3).astype(np.uint64)
            position = np.searchsorted(self.keys, key)
            position[position == len(self.keys)] = 0
            found = np.nonzero((self.keys[position] == key) & ~invalid)[0]
            candidates += len(found)
            for index in found.tolist():
                start = begin + index
                for query, target, strand in self.targets[int(key[index])]:
                    stop = start + len(target)
                    if stop <= size and np.array_equal(codes[start:stop], target):
                        if self.max_hits is not None and len(self.hits[query]) >= self.max_hits:
                            self.truncated.add(query)
                        else:
                            self.hits[query].add(Locus(name, start, stop, strand))
        return candidates

    def loci(self, query: str) -> tuple[Locus, ...]:
        return tuple(sorted(self.hits[query], key=lambda locus: (locus.contig, locus.start, locus.strand)))


def scan_genome(genome: TwoBitGenome, queries: Iterable[str], k: int = 32) -> tuple[ExactScanner, dict[str, int]]:
    """Scan every contig of ``genome`` and return the scanner plus per-contig candidate counts."""

    scanner = ExactScanner(queries, k)
    candidates = {}
    for name in sorted(genome.sequence_names):
        candidates[name] = scanner.scan(name, contig_codes(genome, name))
    return scanner, candidates


def status_for(n_loci: int, assembly_evidence: str, label_conflict: bool) -> tuple[str, list[str]]:
    """Record status of the mapping protocol, naming `inferred` assembly evidence explicitly."""

    reasons = ["label_conflict"] if label_conflict else []
    if n_loci == 0:
        return "unmapped", ["no_candidate", *reasons]
    if n_loci > 1:
        return "ambiguous", ["multiple_loci", *reasons]
    if assembly_evidence in ("declared", "verified"):
        return "verified", reasons
    reason = {"conflicting": "assembly_conflicting", "inferred": "assembly_inferred"}.get(assembly_evidence, "assembly_mismatch")
    return "inconsistent", [reason, *reasons]


def contig_counts(loci: Mapping[str, Iterable[Locus]]) -> dict[str, int]:
    found = collections.Counter(locus.contig for hits in loci.values() for locus in hits)
    return dict(sorted(found.items()))
