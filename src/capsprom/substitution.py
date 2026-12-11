"""Model-agnostic substitution sensitivity (E11, configs/substitution_sensitivity_v2.yaml).

A scorer maps a list of 81-nt sequences to the model's own promoter scores. Everything here works
on any scorer: window substitution (Umarov and Solovyev 2017), single-base in-silico mutagenesis,
the repetition rule, per-base profiles, regional summaries and the diagnostic flags.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Mapping, Sequence

import numpy as np

Scorer = Callable[[Sequence[str]], np.ndarray]
BASES = "ACGT"
_INDEX = {b: i for i, b in enumerate(BASES)}


def composition(sequences: Iterable[str]) -> np.ndarray:
    """Mononucleotide frequencies (A, C, G, T) of the training partition."""

    counts = np.zeros(4)
    for sequence in sequences:
        for base in sequence:
            counts[_INDEX[base]] += 1
    if counts.sum() == 0:
        raise ValueError("no bases to count")
    return counts / counts.sum()


def draw_seed(*key: object) -> int:
    """A reproducible 64-bit seed from the contract's seed key (dataset, model, seed, fold, length, start, rep)."""

    return int.from_bytes(hashlib.sha256(repr(key).encode()).digest()[:8], "big")


def _encode(sequences: Sequence[str]) -> np.ndarray:
    lengths = {len(s) for s in sequences}
    if len(lengths) != 1:
        raise ValueError("sequences must share one length")
    table = np.frombuffer(b"".join(s.encode() for s in sequences), dtype=np.uint8).reshape(len(sequences), -1)
    codes = np.full(table.shape, -1, dtype=np.int8)
    for base, i in _INDEX.items():
        codes[table == ord(base)] = i
    if (codes < 0).any():
        raise ValueError("sequences must be ACGT only")
    return codes


def _decode(codes: np.ndarray) -> list[str]:
    letters = np.frombuffer(BASES.encode(), dtype=np.uint8)[codes]
    return [row.tobytes().decode() for row in letters]


def window_profile(sequences: Sequence[str], score: Scorer, *, length: int, repetitions: int,
                   probabilities: np.ndarray, key: tuple, threshold: float = 0.5) -> dict[str, np.ndarray]:
    """Score every full window of `length` replaced by random draws, `repetitions` times per start.

    Returns per start and repetition the mean perturbed score and the fraction above the threshold,
    with the unperturbed mean and fraction, all over the given sequences (the promoters).
    """

    codes = _encode(sequences)
    n, width = codes.shape
    if not 1 <= length <= width:
        raise ValueError("window length out of range")
    original = np.asarray(score(list(sequences)), dtype=float)
    starts = width - length + 1  # full windows only
    mean = np.empty((starts, repetitions))
    above = np.empty((starts, repetitions))
    for start in range(starts):
        for rep in range(repetitions):
            rng = np.random.default_rng(draw_seed(*key, length, start, rep))
            perturbed = codes.copy()
            perturbed[:, start:start + length] = rng.choice(4, size=(n, length), p=probabilities)
            values = np.asarray(score(_decode(perturbed)), dtype=float)
            mean[start, rep] = values.mean()
            above[start, rep] = (values > threshold).mean()
    return {"original_mean": np.float64(original.mean()), "original_above": np.float64((original > threshold).mean()),
            "mean": mean, "above": above}  # fmt: skip


def relative_drop(profile: Mapping[str, np.ndarray]) -> np.ndarray:
    """Primary metric per start and repetition: (original mean - perturbed mean) / original mean."""

    return (profile["original_mean"] - profile["mean"]) / profile["original_mean"]


def monte_carlo_se(profile: Mapping[str, np.ndarray]) -> np.ndarray:
    """Monte Carlo standard error of the primary metric at each start (across repetitions)."""

    drops = relative_drop(profile)
    return drops.std(axis=1, ddof=1) / np.sqrt(drops.shape[1])


def choose_repetitions(max_se_by_candidate: Mapping[int, float], limit: float) -> int:
    """The smallest candidate whose largest standard error over all starts is at or below the limit."""

    for candidate in sorted(max_se_by_candidate):
        if max_se_by_candidate[candidate] <= limit:
            return candidate
    raise ValueError("no repetition candidate meets the Monte Carlo limit")


def per_base(by_start: np.ndarray, length: int) -> tuple[np.ndarray, np.ndarray]:
    """Mean of the covering windows at each base, with the coverage count."""

    width = len(by_start) + length - 1
    total, coverage = np.zeros(width), np.zeros(width, dtype=int)
    for start, value in enumerate(by_start):
        total[start:start + length] += value
        coverage[start:start + length] += 1
    return total / coverage, coverage


def region_starts(region: Sequence[int], *, length: int, width: int, tss_index: int,
                  overlap_fraction: float = 0.5) -> list[int]:
    """Window starts that overlap a region (TSS-relative, -1 the base before the TSS) by at least
    `overlap_fraction` of the window length."""

    low, high = tss_index + region[0], tss_index + region[1]  # inclusive indices
    out = []
    for start in range(width - length + 1):
        overlap = min(high, start + length - 1) - max(low, start) + 1
        if overlap >= overlap_fraction * length:
            out.append(start)
    return out


def regional_summary(by_start: np.ndarray, regions: Mapping[str, Sequence[int]], *, length: int, width: int,
                     tss_index: int) -> dict[str, float]:
    """Mean primary metric over the overlapping starts of each region, and over all regions."""

    out, pooled = {}, []
    for name, region in regions.items():
        starts = region_starts(region, length=length, width=width, tss_index=tss_index)
        out[name] = float(np.mean(by_start[starts]))
        pooled += starts
    out["all_regions"] = float(np.mean(by_start[sorted(set(pooled))]))
    return out


def flags(by_start: np.ndarray, *, length: int, flat_limit: float = 0.05) -> dict[str, bool]:
    """Diagnostics, reported and never used for selection."""

    peak = int(np.argmax(by_start))
    return {"flat_profile": bool(by_start.max() < flat_limit),
            "edge_dominant": bool(peak < length or peak >= len(by_start) - length)}  # fmt: skip


def mutagenesis(sequences: Sequence[str], score: Scorer) -> np.ndarray:
    """Score change of every single-base substitution: (n, width, 3), the three other bases cyclic from the original."""

    codes = _encode(sequences)
    n, width = codes.shape
    original = np.asarray(score(list(sequences)), dtype=float)
    effects = np.empty((n, width, 3))
    for position in range(width):
        for k in range(3):
            mutated = codes.copy()
            mutated[:, position] = (codes[:, position] + 1 + k) % 4  # the three other bases
            effects[:, position, k] = np.asarray(score(_decode(mutated)), dtype=float) - original
    return effects


def mutagenesis_summary(effects: np.ndarray) -> dict[str, np.ndarray]:
    """Positional summaries over sequences: mean score drop, and mean of the largest drop per sequence."""

    drop = -effects
    return {"mean": drop.mean(axis=(0, 2)), "max": drop.max(axis=2).mean(axis=0)}
