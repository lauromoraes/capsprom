import torch

from capsprom.models.ipro2l_kresidual import (
    IPro2LKresidual,
    IPro2LKresidualConfig,
    KANLinear,
    encode_hybrid,
    regularized_smooth_bce,
)


def test_hybrid_encoding_concatenates_one_hot_and_ncp():
    x = encode_hybrid(["ACGTN"])
    assert x.shape == (1, 7, 5)
    assert x[0, :, 0].tolist() == [1, 0, 0, 0, 1, 1, 1]  # A
    assert x[0, :, 2].tolist() == [0, 0, 0, 1, 1, 0, 0]  # G
    assert x[0, :, 4].abs().sum() == 0  # unknown base


def test_kan_spline_bases_partition_unity_inside_grid():
    layer = KANLinear(3, 2)
    bases = layer.bases(torch.linspace(-0.99, 0.99, 7).view(-1, 1).expand(-1, 3))
    assert torch.allclose(bases.sum(-1), torch.ones(7, 3), atol=1e-5)


def test_model_scores_81_nt_and_trains_one_step():
    torch.manual_seed(0)
    config = IPro2LKresidualConfig(kresidual_blocks=1, encoder_blocks=1)
    model = IPro2LKresidual(config)
    x = encode_hybrid(["ACGT" * 20 + "A", "TTGACA" * 13 + "TAT"])
    y = torch.tensor([1, 0])
    logits = model(x)
    assert logits.shape == (2,)
    loss = regularized_smooth_bce(logits, y)
    loss.backward()
    assert all(p.grad is not None for p in model.parameters() if p.requires_grad)
