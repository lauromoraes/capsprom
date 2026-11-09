"""Lift intervals across assemblies with UCSC chain files (liftOver semantics, base by base).

A chain maps target (old assembly) blocks to query (new assembly) blocks; the
target strand is always ``+``. For one 0-based half-open interval, every chain
overlapping it is scored by the number of interval bases that fall in its
aligned blocks; the best chain gives the lifted interval (from the first to the
last mapped base) and the mapped fraction. A ``-`` query strand flips the
record strand, and its coordinates are converted to the forward strand.
"""

from __future__ import annotations

import bisect
import collections
import gzip
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass
class Chain:
    t_name: str
    t_start: int
    t_end: int
    q_name: str
    q_size: int
    q_strand: str
    blocks: list[tuple[int, int, int]] = field(default_factory=list)  # (t_start, q_start, size), q on chain strand
    _starts: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class Lift:
    contig: str
    start: int
    end: int
    strand: str
    mapped_fraction: float
    chains_overlapping: int


def parse_chains(lines: Iterable[str]) -> dict[str, list[Chain]]:
    chains: dict[str, list[Chain]] = collections.defaultdict(list)
    current: Chain | None = None
    t_pos = q_pos = 0
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "chain":
            current = Chain(fields[2], int(fields[5]), int(fields[6]), fields[7], int(fields[8]), fields[9])
            if fields[4] != "+":
                raise ValueError("target strand must be +")
            t_pos, q_pos = int(fields[5]), int(fields[10])
            chains[current.t_name].append(current)
            continue
        size = int(fields[0])
        current.blocks.append((t_pos, q_pos, size))
        current._starts.append(t_pos)
        if len(fields) == 3:
            t_pos += size + int(fields[1])
            q_pos += size + int(fields[2])
    for per in chains.values():
        per.sort(key=lambda chain: chain.t_start)
    return dict(chains)


def read_chains(path: Path) -> dict[str, list[Chain]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as handle:
        return parse_chains(handle)


def _map(chain: Chain, start: int, end: int) -> tuple[int, int, int] | None:
    """Mapped base count and the first/last mapped query positions (chain strand) of [start, end)."""

    index = max(bisect.bisect_right(chain._starts, start) - 1, 0)
    mapped, first, last = 0, None, None
    for t_start, q_start, size in chain.blocks[index:]:
        if t_start >= end:
            break
        low, high = max(start, t_start), min(end, t_start + size)
        if low >= high:
            continue
        mapped += high - low
        if first is None:
            first = q_start + (low - t_start)
        last = q_start + (high - t_start) - 1
    return None if mapped == 0 else (mapped, first, last)


def lift(chains: dict[str, list[Chain]], contig: str, start: int, end: int, strand: str) -> Lift | None:
    best, overlapping = None, 0
    for chain in chains.get(contig, ()):
        if chain.t_start >= end:
            break
        if chain.t_end <= start:
            continue
        result = _map(chain, start, end)
        if result is None:
            continue
        overlapping += 1
        if best is None or result[0] > best[1][0]:
            best = (chain, result)
    if best is None:
        return None
    chain, (mapped, first, last) = best
    if chain.q_strand == "+":
        q_start, q_end, lifted_strand = first, last + 1, strand
    else:
        q_start, q_end = chain.q_size - last - 1, chain.q_size - first
        lifted_strand = {"+": "-", "-": "+"}.get(strand, strand)
    return Lift(chain.q_name, q_start, q_end, lifted_strand, mapped / (end - start), overlapping)
