"""Capsule-side diagnostics of a trained CapsProm, read from its own forward pass.

Written for the residual block pilot (configs/capsprom_global_recon_residual_pilot_v2.yaml).
The older scripts (scripts/diagnose_g3_stem_relu.py, scripts/diagnose_g3_primary_redundancy.py)
rebuild the stem by hand and skip residual stem blocks; the routing coupling replay
(capsprom.g3_routing_coupling) refuses F1. Here every tensor comes from hooks on the model's
own modules and from DynamicRoutingCapsules.last_routing, so stem normalization, residual stem
blocks of any variant, and F1 enter exactly as in training. Read-only: no gradient, no update.
"""

from __future__ import annotations

from typing import Any

import torch
from torch import Tensor

from .models.capsprom import CapsProm, binary_capsule_predictions, squash

INACTIVE = 0.1  # post-squash norm below it, as R-441
PRUNE_TAU = 0.95  # OrthCaps-style duplicate threshold, as R-356


def _rms(features: Tensor) -> Tensor:
    """Per-row mean over positions of the per-position RMS over filters; features [b, F, L]."""
    return torch.linalg.vector_norm(features, dim=1).mean(dim=1) / features.shape[1] ** 0.5


def _squash_length(norm: Tensor) -> Tensor:
    return norm**2 / (1 + norm**2)


def _prunable_share(u: Tensor, norms: Tensor) -> Tensor:
    """Per row, the share of capsules with a larger-norm capsule at cosine above PRUNE_TAU."""
    unit = u / norms.clamp_min(1e-8).unsqueeze(-1)
    cos = unit @ unit.transpose(1, 2)
    larger = norms.unsqueeze(1) > norms.unsqueeze(2)  # [b, i, j]: j larger than i
    return ((cos > PRUNE_TAU) & larger).any(dim=2).float().mean(dim=1)


def measure(model: CapsProm, one_hot: Tensor, batch_size: int = 64) -> dict[str, Any]:
    """Stem, primary-capsule, vote, and routing measures over the rows of one_hot [n, L, 4]."""

    cfg, routing = model.config, model.digit_capsules
    if cfg.stem_dropout or getattr(routing, "readout_bias", None) is not None:
        raise ValueError("stem dropout and readout bias are not covered by this diagnostic")
    seen: dict[str, Tensor] = {}
    hooks = [model.primary_convolution.register_forward_hook(
        lambda _m, args, out: seen.update(stem_after=args[0].squeeze(2), primary=out))]
    if cfg.primary_normalization == "batch":  # R-706; the squash reads the normalized output
        hooks.append(model.primary_normalization.register_forward_hook(lambda _m, _a, out: seen.update(primary=out)))
    if cfg.stem_residual_blocks:
        hooks.append(model.stem_blocks.register_forward_hook(
            lambda _m, args, _out: seen.update(stem_before=args[0])))
    was_training, recording = model.training, routing.record_routing
    rows: dict[str, list[Tensor]] = {}
    try:
        model.eval()
        routing.record_routing = True
        with torch.no_grad():
            for start in range(0, len(one_hot), batch_size):
                out = model(one_hot[start : start + batch_size])
                stem_after = seen["stem_after"]
                stem_before = seen.get("stem_before", stem_after)
                b = stem_after.shape[0]
                p = seen["primary"].reshape(b, cfg.primary_channels, cfg.primary_dim, cfg.primary_positions)
                p = p.permute(0, 1, 3, 2).reshape(b, cfg.primary_capsules, cfg.primary_dim)
                u = squash(p)
                u_norm = torch.linalg.vector_norm(u, dim=-1)
                active = u_norm >= INACTIVE
                coupling, votes, summed = routing.last_routing
                ratio = torch.linalg.vector_norm(votes, dim=-1) / u_norm.clamp_min(1e-8).unsqueeze(-1)
                mask = active.unsqueeze(-1).expand_as(ratio)
                uniform = squash(votes.sum(dim=1) / routing.output_capsules * routing.vote_scale)  # coupling 1/K
                class_bias = routing._parameters.get("class_bias")
                agree = (
                    binary_capsule_predictions(torch.linalg.vector_norm(uniform, dim=-1))[1]
                    == binary_capsule_predictions(out.scores)[1]
                ).float() if class_bias is None else torch.full((b,), float("nan"))
                batch_rows = {
                    "stem_rms_before_blocks": _rms(stem_before),
                    "stem_rms_after_blocks": _rms(stem_after),
                    "stem_active_share": (stem_after > 0).float().mean(dim=(1, 2)),
                    "primary_presquash_norm_mean": torch.linalg.vector_norm(p, dim=-1).mean(dim=1),
                    "primary_norm_mean": u_norm.mean(dim=1),
                    "primary_inactive_fraction": (~active).float().mean(dim=1),
                    "primary_prunable_share": _prunable_share(u, u_norm),
                    "vote_norm_ratio_active": torch.stack([
                        r[m].median() if m.any() else r.new_tensor(float("nan")) for r, m in zip(ratio, mask)]),
                    "coupling_mean_abs_deviation": (coupling - 1 / routing.output_capsules).abs().mean(dim=(1, 2)),
                    "class_presquash_norm": torch.linalg.vector_norm(summed, dim=-1),
                    # R-731: share of class capsules whose squashed length exceeds 0.95 (as in R-719)
                    "class_saturated_share": (_squash_length(torch.linalg.vector_norm(summed, dim=-1)) > 0.95)
                    .float().mean(dim=1),
                    "uniform_decision_agreement": agree,
                }
                for key, value in batch_rows.items():
                    rows.setdefault(key, []).append(value)
    finally:
        for hook in hooks:
            hook.remove()
        routing.record_routing, routing.last_routing = recording, None
        model.train(was_training)
    result: dict[str, Any] = {"rows": len(one_hot), "primary_capsules": cfg.primary_capsules}
    for key, parts in rows.items():
        values = torch.cat(parts)
        if key == "class_presquash_norm":
            result["class_presquash_norm_median"] = values.median(dim=0).values.tolist()
        else:
            values = values[~values.isnan()]
            result[key] = values.mean().item() if len(values) else None
    return result
