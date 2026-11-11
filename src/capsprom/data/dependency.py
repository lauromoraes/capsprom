"""Cross-dataset sequence-dependency auditing."""

from __future__ import annotations

import csv
import re
from itertools import combinations
from pathlib import Path

from .graphpro_reconstruction import reverse_complement


def audit_cross_dataset_dependency(dataset_dir: Path) -> dict[str, object]:
    """Return deterministic pairwise overlap counts by source label."""

    datasets: dict[str, dict[int, set[str]]] = {}
    for train_path in sorted(dataset_dir.glob("*-train.csv")):
        dataset_id = re.sub(r"-p-\d+-n-\d+-train$", "", train_path.stem)
        test_paths = sorted(dataset_dir.glob(f"{dataset_id}-p-*-n-*-test.csv"))
        if len(test_paths) != 1:
            raise ValueError(f"{dataset_id} must have exactly one test partition")
        labels = {0: set(), 1: set()}
        for path in (train_path, test_paths[0]):
            with path.open("r", encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    labels[int(row["label"])].add(row["sequence"].strip().upper())
        datasets[dataset_id] = labels

    overlaps = []
    for left, right in combinations(sorted(datasets), 2):
        counts = {
            "same_label_0": len(datasets[left][0] & datasets[right][0]),
            "same_label_1": len(datasets[left][1] & datasets[right][1]),
            "left_0_right_1": len(datasets[left][0] & datasets[right][1]),
            "left_1_right_0": len(datasets[left][1] & datasets[right][0]),
        }
        total = sum(counts.values())
        if total:
            overlaps.append(
                {"left_dataset_id": left, "right_dataset_id": right, "total": total, **counts}
            )
    return {
        "schema_version": 1,
        "dataset_count": len(datasets),
        "overlapping_pair_count": len(overlaps),
        "overlaps": overlaps,
    }


def audit_named_sequence_dependencies(
    datasets: dict[str, dict[int, set[str]]],
) -> dict[str, object]:
    """Audit strand-invariant exact sharing across named labeled collections."""

    canonical = {
        dataset_id: {
            label: {min(sequence, reverse_complement(sequence)) for sequence in sequences}
            for label, sequences in labels.items()
        }
        for dataset_id, labels in datasets.items()
    }
    overlaps = []
    for left, right in combinations(sorted(canonical), 2):
        counts = {
            "same_label_0": len(canonical[left][0] & canonical[right][0]),
            "same_label_1": len(canonical[left][1] & canonical[right][1]),
            "left_0_right_1": len(canonical[left][0] & canonical[right][1]),
            "left_1_right_0": len(canonical[left][1] & canonical[right][0]),
        }
        total = sum(counts.values())
        if total:
            overlaps.append(
                {"left_dataset_id": left, "right_dataset_id": right, "total": total, **counts}
            )
    return {
        "schema_version": 2,
        "canonicalization": "minimum_forward_or_reverse_complement",
        "dataset_count": len(canonical),
        "overlapping_pair_count": len(overlaps),
        "overlaps": overlaps,
    }


def cross_dataset_pair_counts(
    dataset_of: dict[str, str],
    label_of: dict[str, int],
    sequence_of: dict[str, str],
    aligned_pairs: set[tuple[str, str]],
) -> dict[tuple[str, str], dict[str, int]]:
    """Counts per unordered dataset pair, for the dependency-v4 rule (R-033, R-053).

    A record has a neighbour in the other dataset when it is identical to one of its
    records on either strand, or when an alignment pair joins them. For each pair
    (left < right) the result holds records of each side with such a neighbour, records
    of each side with an exact neighbour, and neighbour pairs by label agreement.
    Same-dataset pairs are ignored.
    """

    def canonical(sequence: str) -> str:
        return min(sequence, reverse_complement(sequence))

    by_sequence: dict[str, list[str]] = {}
    for record_id, sequence in sequence_of.items():
        by_sequence.setdefault(canonical(sequence), []).append(record_id)
    exact = set()
    for members in by_sequence.values():
        for a, b in combinations(sorted(members), 2):
            if dataset_of[a] != dataset_of[b]:
                exact.add((a, b))
    neighbours = {(min(a, b), max(a, b)) for a, b in aligned_pairs if dataset_of[a] != dataset_of[b]} | exact
    counts: dict[tuple[str, str], dict[str, object]] = {}
    for a, b in sorted(neighbours):
        left, right = sorted((dataset_of[a], dataset_of[b]))
        entry = counts.setdefault((left, right), {
            "left_records": set(), "right_records": set(), "left_exact": set(), "right_exact": set(),
            "same_label_pairs": 0, "opposite_label_pairs": 0,
        })
        for record_id in (a, b):
            side = "left" if dataset_of[record_id] == left else "right"
            entry[f"{side}_records"].add(record_id)
            if (a, b) in exact:
                entry[f"{side}_exact"].add(record_id)
        entry["same_label_pairs" if label_of[a] == label_of[b] else "opposite_label_pairs"] += 1
    return {
        pair: {key: len(value) if isinstance(value, set) else value for key, value in entry.items()}
        for pair, entry in counts.items()
    }


def propose_clusters(
    base_cluster: dict[str, str],
    new_datasets: list[str],
    a_priori: dict[str, str],
    links: list[tuple[str, str]],
) -> dict[str, object]:
    """Extend fixed dependency clusters with new datasets, a priori joins, and observed links.

    ``base_cluster`` maps already-clustered datasets to their approved cluster, which is
    never changed. Each new dataset starts in its ``a_priori`` cluster or alone; ``links``
    then join clusters. A link that would join two approved clusters is not applied and is
    reported in ``conflicts``. A new cluster is named after its smallest dataset id.
    """

    cluster = {**base_cluster, **{d: a_priori.get(d, d) for d in new_datasets}}
    approved = set(base_cluster.values())
    conflicts = []
    for left, right in links:
        a, b = cluster[left], cluster[right]
        if a == b:
            continue
        if a in approved and b in approved:
            conflicts.append({"left": left, "right": right, "left_cluster": a, "right_cluster": b})
            continue
        keep, drop = (a, b) if a in approved else (b, a) if b in approved else tuple(sorted((a, b)))
        cluster = {d: keep if c == drop else c for d, c in cluster.items()}
    return {"cluster_of": cluster, "conflicts": conflicts}
