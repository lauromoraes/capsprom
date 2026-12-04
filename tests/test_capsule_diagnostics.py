import importlib.util
from pathlib import Path

import pytest
import torch

from capsprom.capsule_diagnostics import measure
from capsprom.models.capsprom import CapsProm, CapsPromConfig, squash
from capsprom.models.residual import STEM_RESIDUAL_VARIANTS

ROOT = Path(__file__).resolve().parents[1]
SMALL = dict(convolution_filters=16, convolution_kernel=13, primary_channels=4, primary_dim=8, primary_kernel=7)


def _rows(n=40, seed=0):
    g = torch.Generator().manual_seed(seed)
    return torch.nn.functional.one_hot(torch.randint(0, 4, (n, 81), generator=g), 4).float()


def _trained_like(model):
    """Move zero-start branches off zero, as training does, so every block acts."""
    torch.manual_seed(1)
    for p in model.parameters():
        if p.dim() and p.abs().sum() == 0:
            torch.nn.init.normal_(p, std=0.1)
    return model.eval()


def test_matches_the_r441_script_on_a_model_without_blocks():
    spec = importlib.util.spec_from_file_location("relu_diag", ROOT / "scripts/diagnose_g3_stem_relu.py")
    relu_diag = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(relu_diag)
    torch.manual_seed(0)
    model, x = CapsProm(CapsPromConfig(**SMALL, routing_iterations=3)).eval(), _rows()
    ours, theirs = measure(model, x, batch_size=16), relu_diag.measure(model, x)
    for key in ("primary_presquash_norm_mean", "primary_norm_mean", "primary_inactive_fraction",
                "coupling_mean_abs_deviation"):  # fmt: skip
        assert ours[key] == pytest.approx(theirs[key], rel=1e-5, abs=1e-7), key
    assert ours["stem_rms_after_blocks"] == pytest.approx(theirs["stem_mean_rms"], rel=1e-5)
    assert ours["stem_rms_before_blocks"] == ours["stem_rms_after_blocks"]
    assert ours["class_presquash_norm_median"] == pytest.approx(theirs["class_presquash_norm_median"], rel=1e-5)


@pytest.mark.parametrize("variant", STEM_RESIDUAL_VARIANTS)
def test_reads_the_blocks_and_f1_as_the_forward_does(variant):
    torch.manual_seed(0)
    cfg = CapsPromConfig(**SMALL, stem_residual_blocks=2, stem_residual_variant=variant, vote_scaling="inverse_sqrt")
    model, x = _trained_like(CapsProm(cfg)), _rows()
    result = measure(model, x)
    with torch.no_grad():  # the forward by hand: stem, ReLU, blocks, primary convolution
        stem = torch.relu(model.convolution(model._channels_first(x)))
        p = model.primary_convolution(model.stem_blocks(stem.squeeze(2)).unsqueeze(2))
        p = p.reshape(len(x), cfg.primary_channels, cfg.primary_dim, -1).permute(0, 1, 3, 2)
        p = p.reshape(len(x), cfg.primary_capsules, cfg.primary_dim)
    expected = torch.linalg.vector_norm(p, dim=-1).mean().item()
    assert result["primary_presquash_norm_mean"] == pytest.approx(expected, rel=1e-5)
    assert result["primary_norm_mean"] == pytest.approx(torch.linalg.vector_norm(squash(p), dim=-1).mean().item(), rel=1e-5)
    assert result["stem_rms_before_blocks"] != pytest.approx(result["stem_rms_after_blocks"])
    assert model.digit_capsules.record_routing is False and model.digit_capsules.last_routing is None


def test_one_routing_iteration_is_the_uniform_routing():
    torch.manual_seed(0)
    model = _trained_like(CapsProm(CapsPromConfig(**SMALL, routing_iterations=1, vote_scaling="inverse_sqrt")))
    result = measure(model, _rows())
    assert result["coupling_mean_abs_deviation"] == pytest.approx(0.0, abs=1e-7)
    assert result["uniform_decision_agreement"] == 1.0


def test_restores_the_training_mode():
    model = CapsProm(CapsPromConfig(**SMALL)).train()
    measure(model, _rows(8))
    assert model.training
