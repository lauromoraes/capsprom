"""Independent audit of one ``recon-genomic-v3`` panel (negative-control protocol v2, gate 6).

The audit re-derives every rule from the inputs instead of trusting the builder:

- output hashes and accounting (every positive paired or excluded with a declared reason);
- positive rows unchanged from ``orig-common-v1``; each control inherits its pair's group
  and partition, with label 0;
- each control is the genome window at its ledger coordinates, on its positive's replicon
  and strand, in strict DNA, within the GC caliper, outside the TSS margin and the blocked
  intervals, and overlapping no other control;
- no control equals, in either orientation, a positive of the 36 datasets or another control;
- zero edges between a control and a record of another partition, from a fresh run of the
  homology grouping v2 edges;
- replacement and failure counts agree with the manifest, and no positive exceeds the
  replacement cap of build config v2 (R-206).

Distributions (GC and per-position composition) are descriptive and computed on training
pairs only, so no test content enters a statistic; test pairs are checked only by rule.
"""

from __future__ import annotations

import bisect
import csv
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import numpy as np

from .exact_mapping import reverse_complement
from .homology_grouping import GroupingRecord
from .recon_build import OUTPUT_FILES, AlignmentFn, ReconPair, ReconPositive, control_edges
from .recon_capacity import WINDOW, window_sequence

REASONS = {"multiple_loci_cross_replicon", "no_locus", "contig_not_in_assembly", "sequence_differs_from_locus",
           "no_admissible_control", "no_partition_safe_control", "replacement_cap_reached"}


def audit_dataset(
    build_dir: Path,
    *,
    genome: Mapping[str, str],
    orig_rows: Sequence[Mapping[str, str]],
    native_loci: Mapping[str, Sequence[tuple[str, int, int, str]]],
    exclusion_tss: Mapping[str, Iterable[int]],
    blocked: Mapping[str, Iterable[tuple[int, int]]],
    forbidden_sequences: Iterable[str],
    alignment_fn: AlignmentFn,
    rules: Mapping[str, object],
    withhold_e9_status: bool,
) -> dict:
    """Check one built panel; returns violation counts per check and training-only distributions."""

    build_dir = Path(build_dir)
    manifest = json.loads((build_dir / "build_manifest.json").read_text(encoding="utf-8"))
    tables = {name: _read(build_dir / name) for name in OUTPUT_FILES}
    records, ledger, exclusions, replacements = (tables[n] for n in OUTPUT_FILES)
    radius, max_gc = int(rules["radius"]), int(rules["max_gc"])
    v: Counter = Counter()

    v["output_hash_mismatch"] = sum(_sha256(build_dir / n) != manifest["outputs"][n] for n in OUTPUT_FILES)
    orig = {r["record_id"]: r for r in orig_rows}
    positives = {rid for rid, r in orig.items() if r["label"] == "1"}
    paired = [row["positive_id"] for row in ledger]
    excluded = {row["positive_id"]: row["reason"] for row in exclusions}
    v["positive_not_accounted"] = len(positives - set(paired) - set(excluded))
    v["positive_twice_or_unknown"] = (len(paired) - len(set(paired))) + len(set(paired) & set(excluded)) + len(
        (set(paired) | set(excluded)) - positives)
    v["undeclared_exclusion_reason"] = sum(reason not in REASONS for reason in excluded.values())

    by_pair: dict[str, list[dict]] = {}
    for row in records:
        by_pair.setdefault(row["pair_id"], []).append(row)
    v["records_not_two_per_pair"] = sum(len(rows) != 2 for rows in by_pair.values()) + len(set(by_pair) ^ set(paired))

    forbidden = {_key(s.upper()) for s in forbidden_sequences}
    control_keys: Counter = Counter()
    intervals: dict[str, list[tuple[int, int]]] = {}
    tss = {c: sorted(t) for c, t in exclusion_tss.items()}
    spans = {c: sorted(b) for c, b in blocked.items()}
    longest = {c: max((b - a for a, b in s), default=0) for c, s in spans.items()}
    pairs: list[ReconPair] = []
    v["control_contig_not_in_assembly"] = 0  # reported even when no pair reaches it
    for row in ledger:
        pid, contig, strand, start = row["positive_id"], row["contig"], row["strand"], int(row["control_start"])
        rows = {int(r["label"]): r for r in by_pair.get(pid, [])}
        pos, ctl, src = rows.get(1), rows.get(0), orig.get(pid)
        if pos is None or ctl is None or src is None:
            continue
        v["positive_row_changed"] += any(pos[k] != src[k] for k in ("sequence", "group", "partition")) or pos["record_id"] != pid
        v["control_not_inheriting"] += (ctl["group"], ctl["partition"]) != (src["group"], src["partition"]) or \
            ctl["record_id"] != row["control_id"] or row["partition"] != src["partition"]
        if contig not in genome:
            v["control_contig_not_in_assembly"] += 1
            continue
        v["positive_window_mismatch"] += window_sequence(genome, contig, int(row["tss"]), strand) != src["sequence"].upper()
        raw = genome[contig][start:start + WINDOW].upper()
        window = raw if strand == "+" else reverse_complement(raw)
        v["control_not_genome_window"] += ctl["sequence"] != window or int(row["control_end"]) != start + WINDOW
        v["control_not_strict_dna"] += len(window) != WINDOW or set(window) - set("ACGT") != set()
        gc_gap = abs(_gc(window) - _gc(src["sequence"].upper()))
        v["gc_distance_mismatch"] += gc_gap != int(row["gc_distance"])
        v["gc_caliper_exceeded"] += gc_gap > max_gc
        v["tss_margin_violation"] += _any_in(tss.get(contig, []), start - radius, start + WINDOW + radius)
        v["blocked_overlap"] += _overlaps(spans.get(contig, []), longest.get(contig, 0), start, start + WINDOW)
        key = _key(window)
        v["identity_with_a_positive"] += key in forbidden
        control_keys[key] += 1
        intervals.setdefault(contig, []).append((start, start + WINDOW))
        pairs.append(ReconPair(ReconPositive(pid, src["sequence"], contig, int(row["tss"]), strand, src["group"],
                                             src["partition"]), row["control_id"], window, start, gc_gap, 0))
    v["identity_between_controls"] = sum(n - 1 for n in control_keys.values() if n > 1)
    v["control_overlap"] = sum(_self_overlaps(s) for s in intervals.values())
    v["e9_status_not_withheld"] = withhold_e9_status and any(r["e9_status"] != "withheld_local" for r in records)

    natives = [GroupingRecord(r["record_id"], r["sequence"].upper(), int(r["label"]), r["record_id"]) for r in orig_rows]
    edges = control_edges(natives, native_loci, pairs, alignment_fn, 1, hamming_fraction=float(rules["hamming_fraction"]),
                          min_shared=int(rules["min_shared"]))
    partition = {r["record_id"]: r["partition"] for r in orig_rows} | {p.control_id: p.positive.partition for p in pairs}
    crossing = {e for found in edges.values() for e in found if partition[e[0]] != partition[e[1]]}
    v["cross_partition_edges"] = len(crossing)

    v["replacement_count_mismatch"] = (len(replacements) != manifest["replacements"]) + (
        sum(int(r["replacements"]) for r in ledger) > len(replacements))
    cap = rules.get("max_replacements")
    per_positive = Counter(r["positive_id"] for r in replacements)
    v["replacement_cap_exceeded"] = 0 if cap is None else sum(n > int(cap) for n in per_positive.values()) + sum(
        per_positive[pid] != int(cap) for pid, reason in excluded.items() if reason == "replacement_cap_reached")
    v["manifest_count_mismatch"] = (manifest["pairs"] != len(ledger)) + (
        manifest["excluded_by_reason"] != dict(sorted(Counter(excluded.values()).items())))

    train = [p for p in pairs if p.positive.partition != "test"]
    violations = {k: int(n) for k, n in sorted(v.items())}
    return {
        "identity": manifest.get("identity"),
        "passed": not any(violations.values()),
        "violations": violations,
        "counts": {
            "positives": len(positives), "pairs": len(ledger), "excluded_by_reason": dict(sorted(Counter(excluded.values()).items())),
            "replacements": len(replacements), "rounds": manifest["rounds"],
            "edges_touching_controls": {k: len(found) for k, found in edges.items()},
        },
        "training_distributions": _distributions(train),
    }


def _distributions(pairs: Sequence[ReconPair]) -> dict:
    """GC and per-position composition of training pairs (descriptive)."""

    if not pairs:
        return {"pairs": 0}
    pos = [p.positive.sequence.upper() for p in pairs]
    ctl = [p.control_sequence for p in pairs]
    gaps = Counter(p.gc_distance for p in pairs)
    profile = {}
    for base in "ACGT":
        fp = np.array([[s[i] == base for i in range(WINDOW)] for s in pos]).mean(axis=0)
        fc = np.array([[s[i] == base for i in range(WINDOW)] for s in ctl]).mean(axis=0)
        diff = fp - fc
        profile[base] = {"max_abs_difference": round(float(np.abs(diff).max()), 4),
                         "position_of_max": int(np.abs(diff).argmax()) - 60}
    distance = np.array([abs(p.control_start - p.positive.tss) for p in pairs])
    return {
        "pairs": len(pairs),
        "gc_fraction_mean": {"positive": round(float(np.mean([_gc(s) for s in pos])) / WINDOW, 4),
                             "control": round(float(np.mean([_gc(s) for s in ctl])) / WINDOW, 4)},
        "gc_distance": {str(k): n for k, n in sorted(gaps.items())},
        "per_position_composition": profile,
        "control_to_positive_distance_nt_quantiles": {
            q: int(np.quantile(distance, float(q))) for q in ("0.0", "0.25", "0.5", "0.75", "1.0")},
    }


def _read(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _gc(sequence: str) -> int:
    return sequence.count("G") + sequence.count("C")


def _key(sequence: str) -> str:
    return min(sequence, reverse_complement(sequence))


def _any_in(sorted_points: Sequence[int], low: int, high: int) -> bool:
    """Any point with ``low <= t < high``."""

    i = bisect.bisect_left(sorted_points, low)
    return i < len(sorted_points) and sorted_points[i] < high


def _overlaps(sorted_spans: Sequence[tuple[int, int]], longest: int, start: int, end: int) -> bool:
    """Any span ``[a, b)`` sharing a base with ``[start, end)``; spans may overlap each other."""

    i = bisect.bisect_left(sorted_spans, (start - longest, -1))
    while i < len(sorted_spans) and sorted_spans[i][0] < end:
        if sorted_spans[i][1] > start:
            return True
        i += 1
    return False


def _self_overlaps(spans: Sequence[tuple[int, int]]) -> int:
    spans = sorted(spans)
    return sum(spans[i + 1][0] < spans[i][1] for i in range(len(spans) - 1))
