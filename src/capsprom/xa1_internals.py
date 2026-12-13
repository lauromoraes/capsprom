"""Capsule internals reading XA1 (configs/capsule_internals_xa1_v1.yaml), evidence level 1.

Unit maps of equal depth (pair S: stem; pair P: primary capsule lengths in G3, grouped layer-2
norms in G2a), maximum-response windows with the C2-derived threshold, PFM/PPM/IC per unit, and
the cross-fit stability readout against the C1 (randomized-weights) null. Pure functions on torch
modules and numpy arrays; the stage driver is capsprom.xa_run.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

BASES = "ACGT"
WIDTH = 81


def derived_seed(key: tuple[Any, ...]) -> int:
    """First 8 bytes of SHA-256 of repr(key), as an unsigned integer (the contracts' seed rule)."""

    return int.from_bytes(hashlib.sha256(repr(key).encode("utf-8")).digest()[:8], "big")


def dinucleotide_shuffle(sequence: str, rng: np.random.Generator) -> str:
    """Uniform random sequence with the same first base and dinucleotide counts (Altschul-Erickson walk)."""

    if len(sequence) < 3:
        return sequence
    edges: dict[str, list[str]] = {}
    for a, b in zip(sequence, sequence[1:]):
        edges.setdefault(a, []).append(b)
    last = sequence[-1]
    while True:  # a random last exit edge per vertex, kept only if they form a tree rooted at the last base
        chosen = {v: outs[rng.integers(len(outs))] for v, outs in edges.items() if v != last}
        if all(_reaches(v, last, chosen) for v in chosen):
            break
    order = {}
    for v, outs in edges.items():
        rest = list(outs)
        if v in chosen:
            rest.remove(chosen[v])
        rng.shuffle(rest)
        order[v] = rest + ([chosen[v]] if v in chosen else [])
    out, u = [sequence[0]], sequence[0]
    for _ in range(len(sequence) - 1):
        u = order[u].pop(0)
        out.append(u)
    return "".join(out)


def _reaches(v: str, last: str, chosen: Mapping[str, str]) -> bool:
    seen = set()
    while v != last:
        if v in seen or v not in chosen:
            return False
        seen.add(v)
        v = chosen[v]
    return True


def receptive_field(convolutions: Sequence[Any]) -> tuple[int, int, int]:
    """(width, jump, offset) of the last layer of a conv chain: position p covers input [p*jump + offset, +width)."""

    width, jump, offset = 1, 1, 0
    for conv in convolutions:
        k = _last(conv.kernel_size)
        s, d, pad = _last(conv.stride), _last(conv.dilation), _last(conv.padding)
        if not isinstance(pad, int):
            raise ValueError("string padding is not supported")
        offset -= pad * jump
        width += (k - 1) * d * jump
        jump *= s
    return width, jump, offset


def _last(value: Any) -> Any:
    return value[-1] if isinstance(value, tuple) else value


def unit_maps(net: Any, one_hot: Any, settings: Any) -> dict[str, tuple[Any, tuple[int, int, int]]]:
    """Pair S and pair P maps `[batch, units, positions]` with the receptive field of each, no gradient."""

    import torch
    from torch import nn

    from .models.capsprom import CapsProm

    with torch.no_grad():
        if isinstance(net, CapsProm):
            if net.config.stem_residual_blocks:
                raise ValueError("stem residual blocks change the receptive field; not implemented")
            features = net.convolution(net._channels_first(one_hot))
            if net.config.stem_normalization == "batch_fixed":
                features = net.stem_normalization(features)
            stem = net.stem_activation(features).squeeze(2)
            primary = net.primary_capsules(one_hot)  # [batch, channels * positions, dim], index c * P + p
            lengths = torch.linalg.vector_norm(primary, dim=-1)
            lengths = lengths.reshape(one_hot.shape[0], net.config.primary_channels, -1)
            convs = [net.convolution, net.primary_convolution]
        else:
            x = one_hot.transpose(1, 2)
            outputs, convs, pending = [], [], False
            for module in net.features:
                if isinstance(module, nn.Conv1d):
                    convs.append(module)
                    pending = True
                elif not isinstance(module, nn.ReLU) and len(outputs) < 2:
                    raise ValueError(f"{type(module).__name__} before layer 2; rule D3 has none")
                x = module(x)
                if pending and isinstance(module, nn.ReLU):
                    outputs.append(x)
                    pending = False
                if len(outputs) == 2:
                    break
            stem, layer2 = outputs
            channels, dim = settings.capsule.primary_channels, settings.capsule.primary_dim
            if channels * dim != layer2.shape[1]:
                raise ValueError("layer 2 does not have primary_channels x primary_dim filters")
            # groups in the channel order of the G3 reshape: channel k = c * dim + d
            lengths = torch.linalg.vector_norm(layer2.reshape(layer2.shape[0], channels, dim, -1), dim=2)
    return {"s": (stem.cpu().numpy(), receptive_field(convs[:1])), "p": (lengths.cpu().numpy(), receptive_field(convs[:2]))}


def max_windows(maps: np.ndarray, rf: tuple[int, int, int], width: int = WIDTH) -> tuple[np.ndarray, np.ndarray]:
    """Per sequence and unit, the maximum response over positions whose window lies inside the sequence,
    and that window's start: two `[sequences, units]` arrays."""

    w, jump, offset = rf
    starts = np.arange(maps.shape[2]) * jump + offset
    inside = (starts >= 0) & (starts + w <= width)
    if not inside.any():
        raise ValueError("no unit window lies inside the sequence")
    masked = np.where(inside[None, None, :], maps, -np.inf)
    best = masked.argmax(axis=2)
    return np.take_along_axis(masked, best[..., None], axis=2)[..., 0], starts[best]


def thresholds(c2_responses: np.ndarray, percentile: float = 99.0) -> np.ndarray:
    """Per unit, the percentile of the per-sequence maximum response on the shuffled input."""

    return np.percentile(c2_responses, percentile, axis=0)


def unit_matrices(sequences: Sequence[str], responses: np.ndarray, starts: np.ndarray, threshold: np.ndarray,
                  rf_width: int, *, cap: int = 500, pseudocount: float = 0.25) -> dict[str, np.ndarray]:
    """PFM, PPM and information content per unit from at most `cap` windows above its threshold."""

    index = {b: i for i, b in enumerate(BASES)}
    codes = np.array([[index[c] for c in s] for s in sequences])
    units = responses.shape[1]
    pfm = np.zeros((units, rf_width, 4))
    count = np.zeros(units, dtype=int)
    median_start = np.full(units, np.nan)
    for u in range(units):
        above = np.flatnonzero((responses[:, u] >= threshold[u]) & (responses[:, u] > 0))  # a silent unit has threshold 0
        chosen = above[np.argsort(-responses[above, u], kind="stable")][:cap]
        count[u] = len(chosen)
        if not len(chosen):
            continue
        cols = starts[chosen, u][:, None] + np.arange(rf_width)[None, :]
        np.add.at(pfm[u], (np.broadcast_to(np.arange(rf_width), cols.shape), codes[chosen[:, None], cols]), 1)
        median_start[u] = float(np.median(starts[chosen, u]))
    ppm = (pfm + pseudocount) / (pfm.sum(axis=2, keepdims=True) + 4 * pseudocount)
    ic = 2.0 + (ppm * np.log2(ppm)).sum(axis=2)  # bits against a uniform background
    return {"pfm": pfm, "ppm": ppm, "ic": ic, "windows": count, "median_start": median_start}


def best_alignment(a: np.ndarray, b: np.ndarray, min_overlap: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """For PPM stacks a `[U, w, 4]` and b `[V, w', 4]`: the best mean column Pearson correlation over
    ungapped offsets with at least `min_overlap` columns, and that offset (b column j on a column j + o).
    A constant column contributes correlation 0."""

    def standard(m: np.ndarray) -> np.ndarray:
        centred = m - m.mean(axis=2, keepdims=True)
        norm = np.linalg.norm(centred, axis=2, keepdims=True)
        return np.divide(centred, norm, out=np.zeros_like(centred), where=norm > 0)

    sa, sb = standard(a), standard(b)
    wa, wb = a.shape[1], b.shape[1]
    best = np.full((a.shape[0], b.shape[0]), -np.inf)
    where = np.zeros(best.shape, dtype=int)
    for o in range(-(wb - min_overlap), wa - min_overlap + 1):
        lo, hi = max(0, o), min(wa, o + wb)
        if hi - lo < min_overlap:
            continue
        sim = np.einsum("ujk,vjk->uv", sa[:, lo:hi], sb[:, lo - o:hi - o]) / (hi - lo)
        better = sim > best
        best[better], where[better] = sim[better], o
    return best, where


def stability(real: Sequence[Mapping[str, np.ndarray]], null: Sequence[Mapping[str, np.ndarray]], *,
              quantile: float = 95.0) -> dict[str, Any]:
    """Cross-fit stability of one dataset, model and pair.

    `real` and `null` hold one matrix set per fold-seed fit (15), in the same order. The match
    threshold is the quantile of the best-match similarities among null logos of different fits;
    a real unit matches in another fit when its best similarity there exceeds it.
    """

    def usable(m):
        return np.flatnonzero(m["windows"] > 0)

    null_sims = []
    for i, a in enumerate(null):
        for j, b in enumerate(null):
            if i != j and len(usable(a)) and len(usable(b)):
                null_sims.append(best_alignment(a["ppm"][usable(a)], b["ppm"][usable(b)])[0].max(axis=1))
    threshold = float(np.percentile(np.concatenate(null_sims), quantile)) if null_sims else float("inf")
    units = []
    for i, a in enumerate(real):
        ua = usable(a)
        matched = np.ones(len(ua), dtype=int)  # the fit itself
        sims = [[] for _ in ua]
        shifts = [[] for _ in ua]
        ics = [[float(a["ic"][u].sum())] for u in ua]
        for j, b in enumerate(real):
            ub = usable(b)
            if i == j or not len(ua) or not len(ub):
                continue
            sim, offset = best_alignment(a["ppm"][ua], b["ppm"][ub])
            k = sim.argmax(axis=1)
            for n in range(len(ua)):
                s = float(sim[n, k[n]])
                if s > threshold:
                    matched[n] += 1
                    sims[n].append(s)
                    v = ub[k[n]]
                    shifts[n].append(float(b["median_start"][v] - (a["median_start"][ua[n]] + offset[n, k[n]])))
                    ics[n].append(float(b["ic"][v].sum()))
        for n, u in enumerate(ua):
            units.append({"fit": i, "unit": int(u), "matched_fits": int(matched[n]),
                          "median_similarity": float(np.median(sims[n])) if sims[n] else None,
                          "median_displacement": float(np.median(shifts[n])) if shifts[n] else None,
                          "total_ic": ics[n][0], "median_ic": float(np.median(ics[n]))})  # fmt: skip
    empty = [{"fit": i, "unit": int(u)} for i, m in enumerate(real) for u in np.flatnonzero(m["windows"] == 0)]
    return {"threshold": threshold, "fits": len(real), "units": units, "units_without_windows": empty}


def logo_subset(units_by_dataset: Mapping[str, Sequence[Mapping[str, Any]]], clusters: Mapping[str, str], *,
                minimum_fits: int = 8, per_cluster: int = 3) -> dict[str, list[dict[str, Any]]]:
    """Per cluster, the units with the highest median IC among those matched in at least `minimum_fits` fits."""

    out: dict[str, list[dict[str, Any]]] = {}
    for dataset, units in units_by_dataset.items():
        for unit in units:
            if unit["matched_fits"] >= minimum_fits:
                out.setdefault(clusters[dataset], []).append({"dataset": dataset, **unit})
    return {c: sorted(v, key=lambda u: -u["median_ic"])[:per_cluster] for c, v in sorted(out.items())}
