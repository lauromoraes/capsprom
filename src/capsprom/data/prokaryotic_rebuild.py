"""Canonical rebuild of the prokaryotic 81-nt datasets with a filtering ledger.

Grouped build v3 rebuilds each prokaryotic dataset from its canonical
collection instead of pooling the regenerated-v3 files, so that every kept row
carries its acquired ``record_id`` and every removal is listed by rule
(``specs/dataset_condition_policy.md`` §5). The stage order reproduces the v3
builders: declared length exclusion, crop to the domain window, removal of
every occurrence of a cropped sequence carried by both labels, one record per
cropped sequence and label (first in ``record_index`` order), then strict DNA
on the cropped sequence. ``sequence_equivalence`` then compares the result with
the pooled v3 records.
"""

from __future__ import annotations

import collections
import hashlib
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

STRICT_DNA = frozenset("ACGT")
RULES = (
    "length_exclusion",
    "crop_to_domain_window",
    "cross_label_collision",
    "within_class_duplicate",
    "strict_dna",
)


@dataclass(frozen=True)
class CropRule:
    """Half-open window ``[start, end)`` taken from records of one source class."""

    start: int
    end: int

    def apply(self, sequence: str) -> str:
        if len(sequence) < self.end:
            raise ValueError(f"sequence of {len(sequence)} nt is shorter than the crop end {self.end}")
        return sequence[self.start : self.end]


@dataclass(frozen=True)
class KeptRecord:
    record_id: str
    record_index: int
    source_class: str
    label: int
    sequence: str


@dataclass(frozen=True)
class Removal:
    rule: str
    record_id: str
    label: int
    detail: str


def rebuild_rows(
    rows: Iterable[Mapping[str, str]],
    crops: Mapping[str, CropRule],
    excluded: Mapping[str, str] | None = None,
) -> tuple[list[KeptRecord], list[Removal], dict[str, dict[str, int]]]:
    """Return kept records, every removal, and per-label counts after each stage.

    ``excluded`` maps record IDs to the reason of a declared exclusion (for
    example a record without a genomic locus); when given, those records are
    removed first, as stage ``declared_exclusion``, and every listed ID must
    occur in ``rows``.
    """

    ordered = sorted(rows, key=lambda row: int(row["record_index"]))
    removals: list[Removal] = []
    counts: dict[str, dict[str, int]] = {"input": _by_label(int(row["label"]) for row in ordered)}
    if excluded is not None:
        missing = set(excluded) - {row["record_id"] for row in ordered}
        if missing:
            raise ValueError(f"{len(missing)} declared exclusions are not in the input rows")
        remaining = []
        for row in ordered:
            if row["record_id"] in excluded:
                removals.append(Removal("declared_exclusion", row["record_id"], int(row["label"]), excluded[row["record_id"]]))
            else:
                remaining.append(row)
        ordered = remaining
        counts["after_declared_exclusion"] = _by_label(int(row["label"]) for row in ordered)

    staged = []
    for row in ordered:
        if row["length_matches_expected"] != "true":
            removals.append(Removal("length_exclusion", row["record_id"], int(row["label"]), f"length={row['length']}"))
            continue
        if row["source_class"] not in crops:
            raise ValueError(f"no crop rule for source class {row['source_class']!r}")
        cropped = crops[row["source_class"]].apply(row["sequence"].strip().upper())
        staged.append(KeptRecord(row["record_id"], int(row["record_index"]), row["source_class"], int(row["label"]), cropped))
    counts["after_length_exclusion"] = _by_label(record.label for record in staged)

    labels_of = collections.defaultdict(set)
    for record in staged:
        labels_of[record.sequence].add(record.label)
    collisions = {sequence for sequence, found in labels_of.items() if len(found) > 1}
    after_collision = []
    for record in staged:
        if record.sequence in collisions:
            removals.append(Removal("cross_label_collision", record.record_id, record.label, _sha1(record.sequence)))
        else:
            after_collision.append(record)
    counts["after_cross_label_collision"] = _by_label(record.label for record in after_collision)

    first: dict[tuple[int, str], str] = {}
    after_duplicates = []
    for record in after_collision:
        key = (record.label, record.sequence)
        if key in first:
            removals.append(Removal("within_class_duplicate", record.record_id, record.label, f"duplicate_of={first[key]}"))
        else:
            first[key] = record.record_id
            after_duplicates.append(record)
    counts["after_within_class_duplicate"] = _by_label(record.label for record in after_duplicates)

    kept = []
    for record in after_duplicates:
        if set(record.sequence) <= STRICT_DNA:
            kept.append(record)
        else:
            removals.append(Removal("strict_dna", record.record_id, record.label, "non_acgt_in_window"))
    counts["after_strict_dna"] = _by_label(record.label for record in kept)
    return kept, removals, counts


def sequence_equivalence(kept: Sequence[KeptRecord], reference: Iterable[tuple[int, str]]) -> dict:
    """Compare per-label sequence multisets of a rebuild with reference ``(label, sequence)`` rows."""

    rebuilt = collections.Counter((record.label, record.sequence) for record in kept)
    expected = collections.Counter((label, sequence.strip().upper()) for label, sequence in reference)
    only_rebuilt = rebuilt - expected
    only_reference = expected - rebuilt
    return {
        "equal": not only_rebuilt and not only_reference,
        "rebuilt_records": sum(rebuilt.values()),
        "reference_records": sum(expected.values()),
        "only_in_rebuild": sum(only_rebuilt.values()),
        "only_in_reference": sum(only_reference.values()),
    }


def ledger_interventions(removals: Sequence[Removal], counts: Mapping[str, Mapping[str, int]], rules: Mapping[str, dict]) -> list[dict]:
    """One ledger entry per declared rule, with counts before and after and the removed record IDs."""

    stages = list(counts)
    entries = []
    for rule_id, declaration in rules.items():
        removed = [removal for removal in removals if removal.rule == rule_id]
        entry = {"rule_id": rule_id, **declaration, "removed_by_label": _by_label(removal.label for removal in removed)}
        if rule_id in ("declared_exclusion", "length_exclusion", "cross_label_collision", "within_class_duplicate", "strict_dna"):
            stage = {
                "declared_exclusion": "after_declared_exclusion",
                "length_exclusion": "after_length_exclusion",
                "cross_label_collision": "after_cross_label_collision",
                "within_class_duplicate": "after_within_class_duplicate",
                "strict_dna": "after_strict_dna",
            }[rule_id]
            entry["records_before"] = dict(counts[stages[stages.index(stage) - 1]])
            entry["records_after"] = dict(counts[stage])
            entry["removed"] = [
                {"record_id": removal.record_id, "label": removal.label, "detail": removal.detail} for removal in removed
            ]
        entries.append(entry)
    return entries


def partition_counts(kept: Sequence[KeptRecord], assignment: Mapping[str, str]) -> dict[str, dict[str, int]]:
    """Rows per label in test and in each inner training fold."""

    table: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for record in kept:
        table[assignment[record.record_id]][str(record.label)] += 1
    return {partition: dict(sorted(found.items())) for partition, found in sorted(table.items())}


def _by_label(labels: Iterable[int]) -> dict[str, int]:
    found = collections.Counter(str(label) for label in labels)
    return {label: found.get(label, 0) for label in ("0", "1")}


def _sha1(sequence: str) -> str:
    return hashlib.sha1(sequence.encode()).hexdigest()
