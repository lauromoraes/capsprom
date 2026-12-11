"""Corrected attribution reading XA2 (configs/corrected_attribution_xa2_v1.yaml), evidence level 2.

Integrated gradients with the per-position one-hot gradient correction (Majdandzic et al. 2023),
the G3 capsule vote decomposition, the cascade-randomization sanity check, and the 4.D agreement
with the E11 v2 stage 1b mutagenesis. Pure functions on torch modules and arrays; the stage
driver is capsprom.xa_run.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from .xa1_internals import WIDTH, derived_seed, receptive_field


def score_function(net: Any) -> Callable[[Any], Any]:
    """The differentiable score of each model's E11 v2 scorer: G3 relative positive capsule score,
    CNN models the normalized positive probability."""

    from .models.capsprom import CapsProm, binary_capsule_predictions
    from .models.cnnprom import cnnprom_log_probabilities

    if isinstance(net, CapsProm):
        # The forward is the same in both modes; "full" keeps the routing path in the gradient,
        # which a final_iteration checkpoint would otherwise drop from the IG integrand.
        net.digit_capsules.routing_gradient_mode = "full"
        return lambda x: binary_capsule_predictions(net(x).scores)[0]
    return lambda x: cnnprom_log_probabilities(net(x))[:, 1].exp()


def composition_baseline(probabilities: Sequence[float], count: int, width: int = WIDTH) -> Any:
    """Every position at the training mononucleotide composition (A, C, G, T)."""

    import torch

    row = torch.as_tensor(np.asarray(probabilities, dtype=np.float32))
    return row.expand(count, width, 4).clone()


def integrated_gradients(f: Callable[[Any], Any], x: Any, baseline: Any, steps: int) -> tuple[np.ndarray, np.ndarray]:
    """Corrected attributions `[batch, length, 4]` and the completeness error per sequence.

    Midpoint rule on the straight path; at each step the gradient loses its mean over the four
    nucleotides at each position. Completeness is |sum(attr) - (f(x) - f(b))| / |f(x) - f(b)|.
    With a baseline off the simplex (all zero), the correction removes part of the sum, so its
    completeness error is reported, not expected to vanish.
    """

    import torch

    total = torch.zeros_like(x)
    for k in range(steps):
        z = (baseline + (k + 0.5) / steps * (x - baseline)).requires_grad_(True)
        (grad,) = torch.autograd.grad(f(z).sum(), z)
        total += grad - grad.mean(dim=-1, keepdim=True)
    attr = (x - baseline) * total / steps
    with torch.no_grad():
        delta = f(x) - f(baseline)
        error = (attr.sum(dim=(1, 2)) - delta).abs() / delta.abs().clamp_min(1e-12)
    return attr.detach().cpu().numpy(), error.cpu().numpy()


def vote_decomposition(net: Any, x: Any) -> tuple[np.ndarray, np.ndarray]:
    """Per primary capsule, its coupled vote projected on the unit vector of the pre-squash positive
    class capsule: `[batch, primary_channels, primary_positions]`, and the projection of the bias terms.

    The contributions plus the bias projection add to the length of that capsule. The squash and
    the relative score after it are not decomposed.
    """

    import torch

    caps = net.digit_capsules
    caps.record_routing = True
    try:
        with torch.no_grad():
            net(x)
            coupling, votes, summed = caps.last_routing
            s = summed.clone()
            bias = torch.zeros_like(s)
            if caps.readout_bias is not None:
                bias = bias + caps.readout_bias
            if caps._parameters.get("class_bias") is not None:
                bias = bias + caps.class_bias
            s = s + bias
            unit = s[:, 1] / torch.linalg.vector_norm(s[:, 1], dim=-1, keepdim=True).clamp_min(1e-12)
            contributions = caps._scaled(coupling[:, :, 1, None] * votes[:, :, 1, :])
            per_capsule = (contributions * unit[:, None, :]).sum(dim=-1)
            bias_part = (bias[:, 1] * unit).sum(dim=-1)
    finally:
        caps.record_routing = False
    shaped = per_capsule.reshape(x.shape[0], net.config.primary_channels, -1)
    return shaped.cpu().numpy(), bias_part.cpu().numpy()


def per_base(per_position: np.ndarray, rf: tuple[int, int, int], width: int = WIDTH) -> np.ndarray:
    """Spread each position's value evenly over the bases of its receptive field: `[batch, width]`.

    shortcut: an even spread is this module's reading of "mapped by the receptive field"; a weighted
    spread would need a contract version.
    """

    w, jump, offset = rf
    out = np.zeros((per_position.shape[0], width))
    for p in range(per_position.shape[1]):
        lo, hi = p * jump + offset, p * jump + offset + w
        a, b = max(lo, 0), min(hi, width)
        if b > a:
            out[:, a:b] += per_position[:, p, None] / w
    return out


def primary_receptive_field(net: Any) -> tuple[int, int, int]:
    return receptive_field([net.convolution, net.primary_convolution])


def cascade_layers(net: Any) -> list[str]:
    """Leaf modules with parameters, from the output layer down to the stem; the decoder is excluded."""

    names = [n for n, m in net.named_modules()
             if n and not list(m.children()) and list(m.parameters(recurse=False)) and not n.startswith("decoder")]  # fmt: skip
    return names[::-1]


def cascade(net: Any, build: Callable[[], Any], layers: Sequence[str], key: tuple[Any, ...]) -> list[Any]:
    """Copies of the trained net with layers[:k] reinitialized, k = 1..len(layers).

    Each layer's fresh weights come from a new model built by its contract under the seed derived
    from key + (layer, "xa2-sanity"); its buffers are taken with it.
    """

    import torch

    modules = dict(net.named_modules())
    out, current = [], copy.deepcopy(net)
    for layer in layers:
        if layer not in modules:
            raise ValueError(f"unknown layer {layer}")
        torch.manual_seed(derived_seed((*key, layer, "xa2-sanity")))
        fresh = dict(build().named_modules())[layer]
        dict(current.named_modules())[layer].load_state_dict(fresh.state_dict())
        out.append(copy.deepcopy(current).eval())
    return out


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    from scipy.stats import spearmanr

    return float(spearmanr(np.ravel(a), np.ravel(b)).statistic)


def top_jaccard(a: np.ndarray, b: np.ndarray, k: int = 10) -> float:
    ta, tb = set(np.argsort(-a, kind="stable")[:k]), set(np.argsort(-b, kind="stable")[:k])
    return len(ta & tb) / len(ta | tb)


def agreement(signed: np.ndarray, absolute: np.ndarray, mutagenesis_mean: np.ndarray, mutagenesis_max: np.ndarray,
              votes: np.ndarray | None = None) -> dict[str, float]:
    """The 4.D table row: per-position profiles averaged over test promoters, all of length 81."""

    row = {"primary_spearman": spearman(signed, mutagenesis_mean), "primary_top10_jaccard": top_jaccard(signed, mutagenesis_mean),
           "secondary_spearman": spearman(absolute, mutagenesis_max),
           "secondary_top10_jaccard": top_jaccard(absolute, mutagenesis_max)}  # fmt: skip
    if votes is not None:
        row.update(votes_spearman=spearman(votes, signed), votes_top10_jaccard=top_jaccard(votes, signed))
    return row


def chosen_steps(errors: dict[int, np.ndarray], limit: float = 0.01) -> dict[str, Any]:
    """The step rule: the smallest candidate whose pooled median completeness error is within the limit."""

    medians = {int(k): float(np.median(v)) for k, v in sorted(errors.items())}
    passing = [k for k, m in medians.items() if m <= limit]
    steps = passing[0] if passing else max(medians)
    return {"medians": medians, "limit": limit, "steps": steps, "met": bool(passing)}
