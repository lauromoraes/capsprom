"""Stem ReLU diagnostic measures (R-441)."""

import importlib.util
from pathlib import Path

import torch

from capsprom.models.capsprom import CapsProm, CapsPromConfig

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stem", ROOT / "scripts/diagnose_g3_stem_relu.py")
stem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stem)


def test_a_filter_with_a_large_negative_bias_is_dead_and_uniform_routing_is_flat():
    torch.manual_seed(0)
    model = CapsProm(
        CapsPromConfig(convolution_filters=8, primary_channels=2, routing_mode="uniform")
    ).eval()
    with torch.no_grad():
        model.convolution.bias[:2] = -1e6
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (20, 81)), 4).float()
    m = stem.measure(model, x, batch=7)
    assert m["rows"] == 20 and m["stem_dead_fraction"] >= 2 / 8
    assert m["stem_rare_fraction"] >= m["stem_dead_fraction"]
    assert 0 <= m["primary_inactive_fraction"] <= 1 and m["coupling_mean_abs_deviation"] == 0
    # Matches the model's own forward: class norms are squash(s) norms.
    s = torch.tensor(m["class_presquash_norm_median"])
    assert torch.allclose(
        (s**2 / (1 + s**2)), model(x).scores.median(dim=0).values, atol=1e-5
    )


def test_synthetic_growth_reports_one_ratio_per_block_and_variant():
    growth = stem.synthetic_growth(filters=8, kernel=9, blocks=2, seeds=(0,), rows=8)
    assert set(growth) == {"post_activation", "pre_activation", "no_final_relu"}
    assert all(len(v) == 1 and len(v[0]) == 2 for v in growth.values())
