"""Model-free statistics for the eligible-scope EDA (specs/eda_feature_interpretability_v2.md).

Callers pass non-test rows for every content statistic; group sizes may cover all rows.
"""

from __future__ import annotations

import bisect
import gzip
import re
from pathlib import Path
from typing import Sequence

import numpy as np

from capsprom.eda import panel_analysis as pa


def information_content(frequencies: np.ndarray) -> np.ndarray:
    """Per-position information in bits, 2 minus the Shannon entropy of the base frequencies."""

    with np.errstate(divide="ignore", invalid="ignore"):
        terms = np.where(frequencies > 0, frequencies * np.log2(frequencies), 0.0)
    return 2.0 + terms.sum(axis=1)


def auroc(scores: np.ndarray, labels: np.ndarray) -> float:
    """Area under the ROC curve of a raw score for label 1, with midranks for ties."""

    scores = np.asarray(scores, dtype=float)
    labels = np.asarray(labels)
    positives = int((labels == 1).sum())
    negatives = labels.size - positives
    if positives == 0 or negatives == 0:
        return float("nan")
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(scores.size)
    sorted_scores = scores[order]
    start = 0
    while start < scores.size:
        stop = start
        while stop + 1 < scores.size and sorted_scores[stop + 1] == sorted_scores[start]:
            stop += 1
        ranks[order[start : stop + 1]] = (start + stop) / 2 + 1
        start = stop + 1
    rank_sum = ranks[labels == 1].sum()
    return float((rank_sum - positives * (positives + 1) / 2) / (positives * negatives))


def cpg_observed_to_expected(sequences: Sequence[str]) -> np.ndarray:
    """CpG count over C count times G count divided by length; zero when C or G is absent."""

    values = []
    for sequence in sequences:
        c, g = sequence.count("C"), sequence.count("G")
        values.append(sequence.count("CG") * len(sequence) / (c * g) if c and g else 0.0)
    return np.array(values)


def expected_cross_split_fraction(group_sizes: Sequence[int], test_fraction: float) -> float:
    """Expected share of test records with a homologous training record under a random split.

    Each record enters the test set independently with probability p; a test record in a
    group of size s has a training homolog unless all s-1 others are also in the test set.
    """

    sizes = np.asarray(group_sizes, dtype=float)
    return float((sizes * (1 - test_fraction ** (sizes - 1))).sum() / sizes.sum())


def trimer_differences(codes: np.ndarray, labels: np.ndarray, k: int = 3) -> np.ndarray:
    """Mean promoter minus mean non-promoter k-mer frequency, in pa.kmer_names(k) order."""

    frequencies = pa.kmer_frequencies(codes, k)
    return frequencies[labels == 1].mean(axis=0) - frequencies[labels == 0].mean(axis=0)


def read_cds_intervals(path: Path) -> dict[str, tuple[list[int], list[int]]]:
    """Merged CDS intervals per contig from a GFF, both strands, 0-based half-open."""

    raw: dict[str, list[tuple[int, int]]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            parts = line.split("\t")
            if len(parts) > 6 and parts[2] == "CDS":
                raw.setdefault(parts[0], []).append((int(parts[3]) - 1, int(parts[4])))
    return _merge(raw)


def read_cds_intervals_genbank(path: Path) -> dict[str, tuple[list[int], list[int]]]:
    """Merged CDS intervals of a GenBank flat file, keyed by its VERSION accession."""

    contig = ""
    raw: list[tuple[int, int]] = []
    location = ""
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("VERSION"):
                contig = line.split()[1]
            elif line.startswith("     CDS "):
                location = line[21:].strip()
            elif location and line.startswith(" " * 21) and not line[21:].startswith("/"):
                location += line[21:].strip()
            elif location:
                for first, last in re.findall(r"<?(\d+)\.\.>?(\d+)", location):
                    raw.append((int(first) - 1, int(last)))
                location = ""
    return _merge({contig: raw})


def _merge(raw: dict[str, list[tuple[int, int]]]) -> dict[str, tuple[list[int], list[int]]]:
    merged: dict[str, tuple[list[int], list[int]]] = {}
    for contig, intervals in raw.items():
        starts: list[int] = []
        ends: list[int] = []
        for start, end in sorted(intervals):
            if ends and start <= ends[-1]:
                ends[-1] = max(ends[-1], end)
            else:
                starts.append(start)
                ends.append(end)
        merged[contig] = (starts, ends)
    return merged


def coding_fraction(intervals: tuple[list[int], list[int]], start: int, end: int) -> float:
    """Fraction of the window [start, end) covered by merged CDS intervals."""

    starts, ends = intervals
    covered = 0
    index = max(bisect.bisect_right(starts, start) - 1, 0)
    while index < len(starts) and starts[index] < end:
        covered += max(0, min(end, ends[index]) - max(start, starts[index]))
        index += 1
    return covered / (end - start)


def spacer_lengths(
    codes: np.ndarray,
    minus_10: tuple[int, int],
    spacers: tuple[int, int],
    max_mismatches: tuple[int, int] = (1, 2),
) -> np.ndarray:
    """Spacer between the -35 and -10 hexamers of each window, or -1 when none or ambiguous.

    minus_10 bounds the window indices the -10 hexamer may cover (both inclusive); the -35
    hexamer ends `spacer` bases before the -10 start, for spacer in the inclusive range.
    Pairs within the mismatch limits (-10, -35) compete on total mismatches; a window keeps
    its spacer only when every best pair shares one spacer value.
    """

    ten = np.array([pa._CODE[base] for base in "TATAAT"], dtype=np.int8)
    five = np.array([pa._CODE[base] for base in "TTGACA"], dtype=np.int8)
    best = np.full(len(codes), 99)
    found = np.full(len(codes), -1)
    for start10 in range(minus_10[0], minus_10[1] - 4):
        mm10 = (codes[:, start10 : start10 + 6] != ten).sum(axis=1)
        for spacer in range(spacers[0], spacers[1] + 1):
            start35 = start10 - spacer - 6
            if start35 < 0:
                continue
            mm35 = (codes[:, start35 : start35 + 6] != five).sum(axis=1)
            ok = (mm10 <= max_mismatches[0]) & (mm35 <= max_mismatches[1])
            total = np.where(ok, mm10 + mm35, 99)
            tie = (total == best) & (total < 99) & (found != spacer)
            better = total < best
            found = np.where(better, spacer, np.where(tie, -2, found))
            best = np.minimum(best, total)
    return np.where(found == -2, -1, found)
