"""Genomic GC-matched controls for one dataset under negative-control protocol v2.

Builds the ``recon`` pairs of ``specs/negative_control_protocol_v2.md``: one control per
single-locus positive, from the positive's replicon and strand, nearest GC first under the
caliper, outside the TSS margin and the blocked intervals. Each control inherits its
positive's group and partition. A control linked by an edge to a record of another
partition is replaced by the next admissible candidate of its own positive (R-185); a
positive left without one leaves the panel with a reason. Labels never change.

Edges are supplied by the caller (``edge_fn``), so fixtures can test the rule without
MMseqs2; ``control_edges`` composes the homology grouping v2 edges from an alignment
function, and ``build_dataset`` writes one dataset's outputs atomically
(``scripts/build_recon_genomic_v1.py``).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .ecoli_genomic_pilot import admissible_windows, cross_partition_links, select_nearest_gc_controls
from .genomic_overlap_audit import every_locus_overlap_edges
from .graphpro_reconstruction import TssLocus
from .homology_grouping import GroupingRecord
from .recon_capacity import WINDOW, anchor_tss, window_sequence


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
    attempts: int = 0
    rejected_control_overlap: int = 0
    rejected_sequence_identity: int = 0


@dataclass
class ReconBuild:
    pairs: list[ReconPair] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)  # positive id -> reason
    rounds: int = 0
    replacements: int = 0
    replacement_log: list[dict] = field(default_factory=list)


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
    one_side: bool = False,
    family_kmer: int | None = None,
    max_replacements: int | None = None,
    dataset_identity: bool = False,
) -> ReconBuild:
    """Select, check partitions, and replace until no control crosses a partition.

    The defaults are the rule of build config v1. Build config v2 adds three options (F-199, R-206):
    ``one_side`` replaces one control of a control-control edge, chosen by a seeded hash of the
    control id and blind to partition, instead of both; ``family_kmer`` bans, with a replaced
    start, every candidate window sharing a canonical k-mer with it, so the next candidate comes
    from another repeat family; ``max_replacements`` excludes a positive with reason
    ``replacement_cap_reached`` once it has been replaced that often and is linked again.
    Build config v3 adds ``dataset_identity`` (R-209): the controls chosen on earlier contigs of a
    round are forbidden on later ones, so no two controls of a dataset are identical in either
    orientation. Selection is per contig, so without it the check stops at the contig.
    """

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
    count: Counter[str] = Counter()  # replacements per positive (equals len(banned[pid]) without a family ban)
    kmer_index: dict[str, KmerIndex] = {}
    while True:
        build.rounds += 1
        pairs, failures = [], []
        chosen_elsewhere: list[str] = []  # controls of earlier contigs this round (dataset_identity)
        for contig, members in usable.items():
            by_id = {p.record_id: p for p in members}
            loci = [TssLocus(p.record_id, contig, p.tss, p.strand) for p in members if p.record_id not in build.excluded]
            chosen, failed = select_nearest_gc_controls(
                genome[contig], loci, windows[contig], seed=seed, maximum_gc_count_difference=max_gc,
                forbidden_sequences=[*forbidden, *chosen_elsewhere] if dataset_identity else forbidden, banned=banned,
            )
            if dataset_identity:
                chosen_elsewhere.extend(c.pair.negative.sequence for c in chosen)
            failures.extend(f.identifier for f in failed)
            for c in chosen:
                pid = c.pair.positive_locus.identifier
                pairs.append(ReconPair(by_id[pid], control_id(pid), c.pair.negative.sequence, c.pair.negative_start,
                                       c.gc_distance, count[pid], c.pair.sampling_attempts,
                                       c.pair.rejected_control_overlap, c.pair.rejected_sequence_identity))
        for pid in failures:
            build.excluded[pid] = "no_partition_safe_control" if banned.get(pid) else "no_admissible_control"
        partition = dict(native_partition)
        partition.update({pair.control_id: pair.positive.partition for pair in pairs})
        controls = [p.control_id for p in pairs]
        edges = set(edge_fn(pairs))
        links = cross_partition_links(partition, controls, edges)
        if not links:
            build.pairs = pairs
            build.replacements = sum(count.values())
            return build
        if build.rounds >= max_rounds:
            raise RuntimeError(f"cross-partition controls remain after {max_rounds} rounds")
        targets = replacement_targets(partition, controls, edges, seed) if one_side else set(links)
        for pair in pairs:
            if pair.control_id not in targets:
                continue
            pid = pair.positive.record_id
            if max_replacements is not None and count[pid] >= max_replacements:
                build.excluded[pid] = "replacement_cap_reached"
                continue
            count[pid] += 1
            starts = {pair.control_start}
            if family_kmer:
                contig = pair.positive.contig
                if contig not in kmer_index:
                    kmer_index[contig] = KmerIndex(genome[contig], family_kmer)
                starts |= kmer_index[contig].family_starts(pair.control_start, WINDOW)
            row = {"round": build.rounds, "positive_id": pid, "replaced_start": pair.control_start,
                   "linked_partitions": ";".join(links[pair.control_id])}
            if family_kmer:
                row["family_banned_starts"] = len(starts - banned.get(pid, set()))
            banned.setdefault(pid, set()).update(starts)
            build.replacement_log.append(row)


def replacement_targets(partition: Mapping[str, str], controls: Sequence[str], edges: Iterable[tuple[str, str]],
                        seed: int) -> set[str]:
    """Controls to replace so that no edge crosses a partition, one side per control-control edge.

    A control with a cross-partition edge to a native record is always replaced. For an edge
    between two controls of different partitions, when neither side is already replaced, the
    side with the smaller seeded hash of its control id is replaced. The choice never looks at
    the partition, so neither the test nor the training side is favoured.
    """

    cset = set(controls)
    chosen: set[str] = set()
    between: list[tuple[str, str]] = []
    for x, y in sorted(tuple(sorted(e)) for e in edges):
        if x == y or partition[x] == partition[y]:
            continue
        if x in cset and y in cset:
            between.append((x, y))
        elif x in cset:
            chosen.add(x)
        elif y in cset:
            chosen.add(y)
    for x, y in between:
        if x not in chosen and y not in chosen:
            chosen.add(min((x, y), key=lambda c: _tie_hash(seed, c)))
    return chosen


def _tie_hash(seed: int, control: str) -> str:
    return hashlib.sha256(f"{seed}:{control}".encode()).hexdigest()


class KmerIndex:
    """Positions of every canonical (strand-invariant) k-mer of one contig."""

    def __init__(self, sequence: str, k: int) -> None:
        self.k = k
        self.length = len(sequence)
        self.code, self.valid = canonical_kmers(sequence, k)
        positions = np.flatnonzero(self.valid)
        self.positions = positions[np.argsort(self.code[positions], kind="stable")]
        self.sorted_codes = self.code[self.positions]

    def family_starts(self, start: int, window: int) -> set[int]:
        """Starts of every window sharing a canonical k-mer with the window at ``start``."""

        span = slice(start, start + window - self.k + 1)
        last = self.length - window
        starts: set[int] = set()
        for code in np.unique(self.code[span][self.valid[span]]):
            lo, hi = np.searchsorted(self.sorted_codes, code, "left"), np.searchsorted(self.sorted_codes, code, "right")
            for p in self.positions[lo:hi].tolist():
                starts.update(range(max(0, p + self.k - window), min(last, p) + 1))
        return starts


def canonical_kmers(sequence: str, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Canonical 2-bit code of the k-mer at each position, and whether it holds only A, C, G, T."""

    table = np.full(256, 4, dtype=np.int64)
    for i, base in enumerate(b"ACGT"):
        table[base] = i
    a = table[np.frombuffer(sequence.upper().encode("ascii"), dtype=np.uint8)]
    n = len(a) - k + 1
    if n <= 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=bool)
    forward = np.zeros(n, dtype=np.int64)
    reverse = np.zeros(n, dtype=np.int64)
    bad = np.zeros(n, dtype=bool)
    for j in range(k):
        x = a[j:j + n]
        bad |= x == 4
        x = np.where(x == 4, 0, x)
        forward = forward * 4 + x
        reverse = reverse + (3 - x) * 4**j
    return np.minimum(forward, reverse), ~bad


def pair_rows(build: ReconBuild) -> list[dict]:
    """Positive and control rows of the retained pairs; the control inherits group and partition."""

    rows = []
    for pair in build.pairs:
        p = pair.positive
        common = {"group": p.group, "partition": p.partition, "pair_id": p.record_id, "e9_status": p.e9_status}
        rows.append({"record_id": p.record_id, "sequence": p.sequence.upper(), "label": 1, **common})
        rows.append({"record_id": pair.control_id, "sequence": pair.control_sequence, "label": 0, **common})
    return rows


def resolve_positives(
    rows: Iterable[Mapping[str, str]],
    loci_of: Mapping[str, Sequence[tuple[str, int, int, str]]],
    tss_index: int,
    e9_status: Mapping[str, str],
) -> tuple[list[ReconPositive], dict[str, str], dict[str, str]]:
    """Positives of an ``orig-common-v1`` table with their locus (protocol v2 §2, R-194).

    Returns the positives that can receive a control, the excluded ones with a reason, and
    the locus status of every positive. ``loci_of`` holds the mapping loci of each source
    record; the TSS sits at ``tss_index`` of that record in transcription order.
    """

    positives, excluded, status = [], {}, {}
    for row in rows:
        if int(row["label"]) != 1:
            continue
        rid = row["record_id"]
        status[rid], locus = resolve_loci(loci_of.get(rid, []))
        if locus is None:
            excluded[rid] = status[rid]
            continue
        contig, start, end, strand = locus
        positives.append(ReconPositive(rid, row["sequence"], contig, anchor_tss(start, end, strand, tss_index), strand,
                                       row["group"], row["partition"], e9_status.get(rid, "")))
    return positives, excluded, status


AlignmentFn = Callable[[Sequence[GroupingRecord], int], set[tuple[str, str]]]


def aliased_alignment_edges(
    records: Sequence[GroupingRecord], search: Callable[[Sequence[GroupingRecord]], set[tuple[str, str]]]
) -> set[tuple[str, str]]:
    """Run ``search`` on positional aliases and map its edges back to record ids.

    MMseqs2 keeps a FASTA header only up to its first whitespace, and iPro-MP ids contain
    spaces (R-142), so the search sees ``r<index>`` instead.
    """

    alias = [GroupingRecord(f"r{i}", r.sequence, r.label, f"r{i}") for i, r in enumerate(records)]
    real = {a.record_id: r.record_id for a, r in zip(alias, records, strict=True)}
    return {tuple(sorted((real[a], real[b]))) for a, b in search(alias)}


def control_edges(
    natives: Sequence[GroupingRecord],
    native_loci: Mapping[str, Sequence[tuple[str, int, int, str]]],
    pairs: Sequence[ReconPair],
    alignment_fn: AlignmentFn,
    round_number: int,
    *,
    hamming_fraction: float,
    min_shared: int,
) -> dict[str, set[tuple[str, str]]]:
    """Homology grouping v2 edges that touch a control, by source.

    The edge records are every native record of the dataset plus every control
    (protocol v2 §4): alignment, strand-invariant Hamming, and every-locus genomic overlap.
    Native-to-native edges are left out, because the native split already holds them.
    """

    controls = [GroupingRecord(p.control_id, p.control_sequence, 0, p.positive.record_id) for p in pairs]
    ids = {c.record_id for c in controls}
    records = [*natives, *controls]
    loci = dict(native_loci)
    loci.update({p.control_id: [(p.positive.contig, p.control_start, p.control_start + WINDOW, p.positive.strand)]
                 for p in pairs})
    edges = {
        "alignment": alignment_fn(records, round_number),
        "hamming": control_hamming_edges(controls, natives, hamming_fraction),
        "genomic_overlap": every_locus_overlap_edges(loci, min_shared),
    }
    return {name: {e for e in found if (e[0] in ids or e[1] in ids) and e[0] != e[1]} for name, found in edges.items()}


def control_hamming_edges(
    controls: Sequence[GroupingRecord],
    natives: Sequence[GroupingRecord],
    max_fraction: float,
    *,
    device: str | None = None,
) -> set[tuple[str, str]]:
    """Strand-invariant Hamming edges with a control on at least one side.

    The same edges as ``homology_grouping.hamming_edges`` restricted to pairs that touch a
    control (equal-length records, at most ``floor(max_fraction * L)`` mismatches on either
    strand), computed exactly as one-hot matrix products (``gpu_hamming``) on a GPU when
    present, else on all CPU cores. Controls are the query rows, so native-to-native pairs
    are never computed.
    """

    from .gpu_hamming import cross_group_hamming_pairs

    if not controls:
        return set()
    length = len(controls[0].sequence)
    records = [*controls, *(n for n in natives if len(n.sequence) == length)]
    threshold = int(np.floor(max_fraction * length + 1e-9))
    ids = [r.record_id for r in records]
    edges = set()
    for _, _, _, found in cross_group_hamming_pairs([r.sequence for r in records], list(range(len(records))), threshold,
                                                    row_stop=len(controls), device=device):
        edges.update(tuple(sorted((ids[i], ids[j]))) for i, j, _ in found.tolist())
    return edges


RECORD_FIELDS = ["record_id", "sequence", "label", "group", "partition", "pair_id", "e9_status"]
LEDGER_FIELDS = ["positive_id", "control_id", "contig", "tss", "strand", "locus_status", "control_start", "control_end",
                 "gc_distance", "replacements", "attempts", "rejected_control_overlap", "rejected_sequence_identity",
                 "group", "partition", "e9_status"]
OUTPUT_FILES = ("records.csv", "pair_ledger.csv", "exclusions.csv", "replacement_log.csv")


def build_dataset(
    out_dir: Path,
    *,
    genome: Mapping[str, str],
    orig_rows: Sequence[Mapping[str, str]],
    loci_of: Mapping[str, Sequence[tuple[str, int, int, str]]],
    native_loci: Mapping[str, Sequence[tuple[str, int, int, str]]],
    e9_status: Mapping[str, str],
    tss_index: int,
    exclusion_tss: Mapping[str, Iterable[int]],
    blocked: Mapping[str, Iterable[tuple[int, int]]],
    forbidden_sequences: Iterable[str],
    alignment_fn: AlignmentFn,
    rules: Mapping[str, object],
    withhold_e9_status: bool,
    provenance: Mapping[str, object],
) -> dict:
    """Build one dataset's ``recon`` panel and write it atomically to ``out_dir``.

    Files go to a staging folder beside ``out_dir``, ``build_manifest.json`` last, and the
    folder is moved in one rename; an existing ``out_dir`` is never overwritten.
    ``withhold_e9_status`` keeps a RegulonDB-derived status out of ``records.csv`` (R-198);
    the local ledger keeps it.
    """

    out_dir = Path(out_dir)
    if out_dir.exists():
        raise FileExistsError(f"{out_dir} exists; outputs are immutable")
    staging = out_dir.parent / f".staging-{out_dir.name}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    positives, excluded, locus_status = resolve_positives(orig_rows, loci_of, tss_index, e9_status)
    natives = [GroupingRecord(r["record_id"], r["sequence"].upper(), int(r["label"]), r["record_id"]) for r in orig_rows]
    partition = {r["record_id"]: r["partition"] for r in orig_rows}
    edge_log: list[dict[str, int]] = []

    def edge_fn(pairs: Sequence[ReconPair]) -> set[tuple[str, str]]:
        by_source = control_edges(natives, native_loci, pairs, alignment_fn, len(edge_log) + 1,
                                  hamming_fraction=float(rules["hamming_fraction"]), min_shared=int(rules["min_shared"]))
        edge_log.append({name: len(found) for name, found in by_source.items()})
        return set().union(*by_source.values())

    build = build_pairs(genome, positives, exclusion_tss, blocked, partition, edge_fn,
                        seed=int(rules["seed"]), radius=int(rules["radius"]), max_gc=int(rules["max_gc"]),
                        forbidden_sequences=forbidden_sequences, max_rounds=int(rules["max_rounds"]),
                        one_side=bool(rules.get("one_side", False)), family_kmer=rules.get("family_kmer"),
                        max_replacements=rules.get("max_replacements"),
                        dataset_identity=bool(rules.get("dataset_identity", False)))
    excluded.update(build.excluded)

    rows = pair_rows(build)
    if withhold_e9_status:
        rows = [{**r, "e9_status": "withheld_local"} for r in rows]
    _write_csv(staging / "records.csv", rows, RECORD_FIELDS)
    _write_csv(staging / "pair_ledger.csv", [{
        "positive_id": p.positive.record_id, "control_id": p.control_id, "contig": p.positive.contig,
        "tss": p.positive.tss, "strand": p.positive.strand, "locus_status": locus_status[p.positive.record_id],
        "control_start": p.control_start, "control_end": p.control_start + WINDOW, "gc_distance": p.gc_distance,
        "replacements": p.replacements, "attempts": p.attempts, "rejected_control_overlap": p.rejected_control_overlap,
        "rejected_sequence_identity": p.rejected_sequence_identity, "group": p.positive.group,
        "partition": p.positive.partition, "e9_status": p.positive.e9_status,
    } for p in build.pairs], LEDGER_FIELDS)
    _write_csv(staging / "exclusions.csv", [{"positive_id": k, "reason": v} for k, v in sorted(excluded.items())],
               ["positive_id", "reason"])
    _write_csv(staging / "replacement_log.csv", build.replacement_log,
               ["round", "positive_id", "replaced_start", "linked_partitions",
                *(["family_banned_starts"] if rules.get("family_kmer") else [])])
    positives_total = len(locus_status)
    if len(build.pairs) + len(excluded) != positives_total:
        raise RuntimeError("every positive must end paired or excluded with a reason")
    manifest = {
        **provenance,
        "positives": positives_total,
        "pairs": len(build.pairs),
        "pairs_by_partition": dict(sorted(Counter(p.positive.partition for p in build.pairs).items())),
        "excluded_by_reason": dict(sorted(Counter(excluded.values()).items())),
        "locus_status": dict(sorted(Counter(locus_status.values()).items())),
        "gc_distance": {str(k): v for k, v in sorted(Counter(p.gc_distance for p in build.pairs).items())},
        "rounds": build.rounds,
        "replacements": build.replacements,
        "edges_touching_controls_by_round": edge_log,
        "e9_status_in_records": "withheld_local" if withhold_e9_status else "copied",
        "transferable_files": ["records.csv"] if withhold_e9_status else [*OUTPUT_FILES, "build_manifest.json"],
        "outputs": {name: _sha256(staging / name) for name in OUTPUT_FILES},
    }
    (staging / "build_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(staging, out_dir)
    return manifest


def _write_csv(path: Path, rows: Sequence[Mapping[str, object]], fields: Sequence[str]) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
