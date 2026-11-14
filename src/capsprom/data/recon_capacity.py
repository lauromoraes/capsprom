"""Static capacity of genomic GC-matched controls per dataset, without generating any.

Implements the inventory step of ``specs/negative_control_protocol_v2.md`` (gate 2):
TSS anchors from mapped loci, the exclusion set of the protocol, admissible windows
(``ecoli_genomic_pilot.admissible_windows``), and the static checks the builder will
repeat. Partition-blind: it reads no build, partition, or model output.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

import numpy as np

from .ecoli_genomic_pilot import admissible_windows
from .exact_mapping import reverse_complement

UPSTREAM, DOWNSTREAM = 60, 20
WINDOW = UPSTREAM + DOWNSTREAM + 1

Locus = tuple[str, int, int, str]  # contig, start, end (half-open, zero-based), strand


def anchor_tss(start: int, end: int, strand: str, index: int) -> int:
    """Zero-based TSS of a mapped record whose TSS sits at ``index`` in transcription order."""

    return start + index if strand == "+" else end - 1 - index


def domain_window(tss: int, strand: str) -> tuple[int, int]:
    """Half-open genomic interval of the 81-nt window (-60..+20) around a TSS."""

    start = tss - UPSTREAM if strand == "+" else tss - DOWNSTREAM
    return start, start + WINDOW


def window_sequence(genome: Mapping[str, str], contig: str, tss: int, strand: str) -> str:
    start, end = domain_window(tss, strand)
    raw = genome[contig][start:end].upper()
    return raw if strand == "+" else reverse_complement(raw)


def classify_positives(records: Iterable[tuple[str, Sequence[Locus]]], index: int) -> dict[str, list]:
    """Split positives by locus count; every locus of every positive enters the exclusion set."""

    out: dict[str, list] = {"single": [], "multiple": [], "none": [], "exclusion": []}
    for record_id, loci in records:
        anchors = [(c, anchor_tss(s, e, st, index), st) for c, s, e, st in loci]
        out["exclusion"].extend(anchors)
        key = "single" if len(loci) == 1 else "multiple" if loci else "none"
        out[key].append((record_id, anchors[0]) if key == "single" else record_id)
    return out


def free_slots(starts: np.ndarray, window: int = WINDOW) -> int:
    """Maximum number of disjoint windows among sorted admissible starts."""

    if len(starts) == 0:
        return 0
    starts = np.sort(starts)
    breaks = np.flatnonzero(np.diff(starts) != 1)
    run_starts = np.concatenate(([0], breaks + 1))
    run_ends = np.concatenate((breaks, [len(starts) - 1]))
    return int(sum((run_ends - run_starts) // window + 1))


def contig_capacity(
    contig: str,
    sequence: str,
    exclusion_tss: Iterable[int],
    blocked: Iterable[tuple[int, int]],
    positive_gc: Sequence[int],
    radius: int,
    max_gc: int,
) -> dict:
    """Admissible windows, disjoint slots, and nearest-GC distances on one replicon."""

    windows = admissible_windows(contig, sequence, exclusion_tss, radius, blocked, WINDOW)
    available = np.array(sorted(windows.starts_by_gc), dtype=np.int64)
    distances = Counter()
    for target in positive_gc:
        distances[int(np.abs(available - target).min()) if len(available) else -1] += 1
    all_starts = np.concatenate(list(windows.starts_by_gc.values())) if windows.starts_by_gc else np.array([], dtype=np.int64)
    within = Counter()
    by_gc = {gc: len(v) for gc, v in windows.starts_by_gc.items()}
    for target in positive_gc:
        within[sum(n for gc, n in by_gc.items() if abs(gc - target) <= max_gc) > 0] += 1
    return {
        "length": len(sequence),
        "positives": len(positive_gc),
        "excluded": dict(windows.excluded),
        "free_slots": free_slots(all_starts),
        "nearest_gc_distance": {str(k): v for k, v in sorted(distances.items())},
        "positives_without_window_within_caliper": within.get(False, 0),
    }


def dataset_capacity(
    genome: Mapping[str, str],
    single: Sequence[tuple[str, tuple[str, int, str]]],
    exclusion: Iterable[tuple[str, int, str]],
    blocked: Iterable[tuple[str, int, int]],
    radius: int,
    max_gc: int,
) -> dict:
    """Capacity per replicon and in total; positives are matched on their own replicon."""

    tss_by_contig: dict[str, list[int]] = {}
    for contig, tss, _ in exclusion:
        if contig in genome and 0 <= tss < len(genome[contig]):
            tss_by_contig.setdefault(contig, []).append(tss)
    blocked_by_contig: dict[str, list[tuple[int, int]]] = {}
    for contig, start, end in blocked:
        blocked_by_contig.setdefault(contig, []).append((start, end))
    gc_by_contig: dict[str, list[int]] = {}
    outside = 0
    for _, (contig, tss, strand) in single:
        start, end = domain_window(tss, strand)
        if contig not in genome or start < 0 or end > len(genome[contig]):
            outside += 1
            continue
        window = window_sequence(genome, contig, tss, strand)
        gc_by_contig.setdefault(contig, []).append(window.count("G") + window.count("C"))
    replicons = {
        contig: contig_capacity(
            contig, genome[contig], tss_by_contig.get(contig, []), blocked_by_contig.get(contig, []),
            gc_by_contig.get(contig, []), radius, max_gc,
        )
        for contig in genome
        if len(genome[contig]) >= WINDOW
    }
    positives = sum(r["positives"] for r in replicons.values())
    slots = sum(r["free_slots"] for r in replicons.values())
    return {
        "replicons": replicons,
        "single_locus_positives_on_assembly": positives,
        "single_locus_positives_window_outside_contig": outside,
        "admissible_windows": sum(r["excluded"]["admissible"] for r in replicons.values()),
        "free_slots": slots,
        "free_slots_per_positive": round(slots / positives, 2) if positives else None,
        "positives_without_window_within_caliper": sum(r["positives_without_window_within_caliper"] for r in replicons.values()),
        "min_replicon_slots_per_positive": min(
            (round(r["free_slots"] / r["positives"], 2) for r in replicons.values() if r["positives"]), default=None
        ),
    }
