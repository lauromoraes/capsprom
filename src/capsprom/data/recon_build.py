"""Genomic GC-matched controls for one dataset under negative-control protocol v2.

Builds the ``recon`` pairs of ``specs/negative_control_protocol_v2.md``: one control per
single-locus positive, from the positive's replicon and strand, nearest GC first under the
caliper, outside the TSS margin and the blocked intervals. Each control inherits its
positive's group and partition. A control linked by an edge to a record of another
partition is replaced by the next admissible candidate of its own positive (R-185); a
positive left without one leaves the panel with a reason. Labels never change.

Edges are supplied by the caller (``edge_fn``), so fixtures can test the rule without
MMseqs2; the real builder composes the homology grouping v2 edges.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .ecoli_genomic_pilot import admissible_windows, cross_partition_links, select_nearest_gc_controls
from .graphpro_reconstruction import TssLocus
from .recon_capacity import WINDOW, window_sequence


@dataclass(frozen=True)
class ReconPositive:
    record_id: str
    sequence: str
    contig: str
    tss: int
    strand: str
    group: str
    partition: str
    e9_status: str = ""


@dataclass(frozen=True)
class ReconPair:
    positive: ReconPositive
    control_id: str
    control_sequence: str
    control_start: int
    gc_distance: int
    replacements: int


@dataclass
class ReconBuild:
    pairs: list[ReconPair] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)  # positive id -> reason
    rounds: int = 0
    replacements: int = 0


EdgeFn = Callable[[Sequence[ReconPair]], Iterable[tuple[str, str]]]


def resolve_loci(loci: Sequence[tuple[str, int, int, str]]) -> tuple[str, tuple[str, int, int, str] | None]:
    """Locus status and chosen locus of one positive (protocol v2, R-194).

    One locus is used as is. Several loci on one replicon resolve to the lowest start,
    then the + strand; loci on several replicons, or none, are not resolved.
    """

    if not loci:
        return "no_locus", None
    if len(loci) == 1:
        return "single", loci[0]
    if len({locus[0] for locus in loci}) > 1:
        return "multiple_loci_cross_replicon", None
    return "multiple_resolved_same_replicon", min(loci, key=lambda x: (x[1], x[3] != "+"))


def control_id(positive_id: str) -> str:
    return f"{positive_id}|genomic-control"


def build_pairs(
    genome: Mapping[str, str],
    positives: Sequence[ReconPositive],
    exclusion_tss: Mapping[str, Iterable[int]],
    blocked: Mapping[str, Iterable[tuple[int, int]]],
    native_partition: Mapping[str, str],
    edge_fn: EdgeFn,
    *,
    seed: int,
    radius: int,
    max_gc: int,
    forbidden_sequences: Iterable[str] = (),
    max_rounds: int = 100,
) -> ReconBuild:
    """Select, check partitions, and replace until no control crosses a partition."""

    build = ReconBuild()
    usable: dict[str, list[ReconPositive]] = {}
    for p in positives:
        if p.contig not in genome:
            build.excluded[p.record_id] = "contig_not_in_assembly"
        elif window_sequence(genome, p.contig, p.tss, p.strand) != p.sequence.upper():
            build.excluded[p.record_id] = "sequence_differs_from_locus"
        else:
            usable.setdefault(p.contig, []).append(p)
    forbidden = [s.upper() for s in forbidden_sequences]
    windows = {
        contig: admissible_windows(contig, genome[contig], exclusion_tss.get(contig, ()), radius, blocked.get(contig, ()), WINDOW)
        for contig in usable
    }
    banned: dict[str, set[int]] = {}
    while True:
        build.rounds += 1
        pairs, failures = [], []
        for contig, members in usable.items():
            by_id = {p.record_id: p for p in members}
            loci = [TssLocus(p.record_id, contig, p.tss, p.strand) for p in members if p.record_id not in build.excluded]
            chosen, failed = select_nearest_gc_controls(
                genome[contig], loci, windows[contig], seed=seed, maximum_gc_count_difference=max_gc,
                forbidden_sequences=forbidden, banned=banned,
            )
            failures.extend(f.identifier for f in failed)
            for c in chosen:
                pid = c.pair.positive_locus.identifier
                pairs.append(ReconPair(by_id[pid], control_id(pid), c.pair.negative.sequence, c.pair.negative_start,
                                       c.gc_distance, len(banned.get(pid, ()))))
        for pid in failures:
            build.excluded[pid] = "no_partition_safe_control" if banned.get(pid) else "no_admissible_control"
        partition = dict(native_partition)
        partition.update({pair.control_id: pair.positive.partition for pair in pairs})
        links = cross_partition_links(partition, [p.control_id for p in pairs], edge_fn(pairs))
        if not links:
            build.pairs = pairs
            build.replacements = sum(len(v) for v in banned.values())
            return build
        if build.rounds >= max_rounds:
            raise RuntimeError(f"cross-partition controls remain after {max_rounds} rounds")
        for pair in pairs:
            if pair.control_id in links:
                banned.setdefault(pair.positive.record_id, set()).add(pair.control_start)


def pair_rows(build: ReconBuild) -> list[dict]:
    """Positive and control rows of the retained pairs; the control inherits group and partition."""

    rows = []
    for pair in build.pairs:
        p = pair.positive
        common = {"group": p.group, "partition": p.partition, "pair_id": p.record_id, "e9_status": p.e9_status}
        rows.append({"record_id": p.record_id, "sequence": p.sequence.upper(), "label": 1, **common})
        rows.append({"record_id": pair.control_id, "sequence": pair.control_sequence, "label": 0, **common})
    return rows
