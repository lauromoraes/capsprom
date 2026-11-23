import json
import random
from pathlib import Path

import pytest
import torch

import capsprom.neural_training as engine
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_variants import (
    BRANCH_MODELS,
    VARIANT_MODELS,
    CapsPromVariantConfig,
    build_variant,
    dinucleotide_tokens,
    pack_branch_inputs,
    vector_size,
)
from capsprom.neural_training import NeuralTrainingConfig, encode_one_hot, run_training_with_validation

SMALL = CapsPromConfig(convolution_filters=8, primary_channels=4, decoder_mode="disabled")
TABLE = tuple(tuple(float(i * 3 + j) / 50 for j in range(3)) for i in range(16))


def _variant(name: str, **extra) -> CapsPromVariantConfig:
    if name == "capsprom_embed_k1":
        return CapsPromVariantConfig(embedding_dim=4)
    if name in ("capsprom_embed_k2", "capsprom_embed_k2_fast"):
        return CapsPromVariantConfig(embedding_dim=16)
    if name == "capsprom_physchem_dinuc":
        return CapsPromVariantConfig(property_table=TABLE)
    seed = 101 if name == "capsprom_branch_capsule_permuted" else None
    return CapsPromVariantConfig(vector_size=vector_size(), permutation_seed=seed, **extra)


def _sequences(count: int, seed: int) -> list[str]:
    rng = random.Random(seed)
    return ["".join(rng.choice("ACGT") for _ in range(81)) for _ in range(count)]


def _inputs(name: str, one_hot: torch.Tensor) -> torch.Tensor:
    if name in BRANCH_MODELS:
        return pack_branch_inputs(one_hot, one_hot)[0]
    return one_hot


def test_vector_is_the_g0_feature_set():
    assert vector_size() == 66  # 64 normalized 3-mer frequencies, GC fraction, GC skew


@pytest.mark.parametrize("name", VARIANT_MODELS)
def test_forward_shapes_and_gradients(name):
    torch.manual_seed(0)
    model = build_variant(name, SMALL, _variant(name))
    one_hot = encode_one_hot(_sequences(6, 1), 81)
    output = model(_inputs(name, one_hot))
    if name == "capsprom_branch_decision":
        assert output.logits.shape == (6, 2)
        loss = torch.nn.functional.cross_entropy(output.logits, torch.tensor([0, 1] * 3))
    else:
        assert output.scores.shape == (6, 2) and torch.all(output.scores >= 0)
        loss = output.scores.sum()
    loss.backward()
    grads = [p.grad for p in model.parameters()]
    assert all(g is not None and torch.isfinite(g).all() for g in grads)
    assert any(g.abs().sum() > 0 for g in grads)


def test_parameter_counts_follow_the_design():
    reference = sum(p.numel() for p in CapsProm(SMALL).parameters())
    count = lambda name: sum(p.numel() for p in build_variant(name, SMALL, _variant(name)).parameters())  # noqa: E731
    assert count("capsprom_embed_k1") == reference + 16  # embedding 4 x 4, same trunk
    a4, a6 = count("capsprom_branch_capsule"), count("capsprom_branch_capsule_permuted")
    assert a4 == a6  # A6 keeps the parameters of A4
    extra_routing = 8 * SMALL.output_capsules * SMALL.primary_dim * SMALL.output_dim
    vector_branch = (66 * 64 + 64) + (64 * 64 + 64)
    assert a4 == reference + extra_routing + vector_branch


def test_physicochemical_table_is_frozen_and_indexed_by_dinucleotide():
    model = build_variant("capsprom_physchem_dinuc", SMALL, _variant("capsprom_physchem_dinuc"))
    assert "table" in dict(model.named_buffers())
    assert all("table" not in name for name, _ in model.named_parameters())
    tokens = dinucleotide_tokens(encode_one_hot(["AC" + "T" * 79], 81))
    assert tokens[0, :3].tolist() == [1, 7, 15]  # AC, CT, TT in AA..TT order


def test_vector_standardization_uses_training_rows_only():
    train = encode_one_hot(_sequences(40, 2), 81)
    valid = encode_one_hot(["G" * 81] * 5, 81)
    packed_train, packed_valid = pack_branch_inputs(train, valid)
    vector_train = packed_train[:, 81 * 4:]
    assert torch.allclose(vector_train.mean(0), torch.zeros(66), atol=1e-5)
    assert torch.equal(packed_valid[:, :81 * 4], valid.flatten(1))
    assert packed_valid[:, 81 * 4:].abs().sum() > 0  # validation is shifted by training statistics


def test_permutation_keeps_rows_and_depends_on_seed():
    train = encode_one_hot(_sequences(30, 3), 81)
    plain, _ = pack_branch_inputs(train, train)
    first, _ = pack_branch_inputs(train, train, permutation_seed=7)
    second, _ = pack_branch_inputs(train, train, permutation_seed=8)
    assert torch.equal(first[:, :81 * 4], plain[:, :81 * 4])  # one-hot untouched
    rows = lambda t: sorted(map(tuple, t[:, 81 * 4:].tolist()))  # noqa: E731
    assert rows(first) == rows(plain)
    assert not torch.equal(first, plain) and not torch.equal(first, second)


def _config(name: str, folder: Path, epochs: int = 3) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(
        model_name=name, random_seed=42, validation_fraction=0.2, batch_size=8, learning_rate=0.001,
        maximum_epochs=epochs, patience=10, checkpoint_path=folder / "best.pt", state_path=folder / "state.json",
        capsule=SMALL, reconstruction_weight=0.0, device="cpu", capsprom_variant=_variant(name),
    )


def _fold():
    train, valid = _sequences(32, 4), _sequences(12, 5)
    return train, [i % 2 for i in range(32)], valid, [i % 2 for i in range(12)]


@pytest.mark.parametrize("name", VARIANT_MODELS)
def test_each_arm_trains_through_the_engine(name, tmp_path):
    train, train_labels, valid, valid_labels = _fold()
    result = run_training_with_validation(train, train_labels, valid, valid_labels,
                                          _config(name, tmp_path, epochs=2), "fixture", 0)
    state = json.loads((tmp_path / "state.json").read_text())
    assert result.epochs_completed == 2 and len(state["history"]) == 2
    assert state["contract"]["capsprom_variant"] is not None


@pytest.mark.parametrize("name", ["capsprom_embed_k2", "capsprom_branch_capsule_permuted", "capsprom_branch_decision"])
def test_validation_training_resume_is_exact(name, tmp_path, monkeypatch):
    train, train_labels, valid, valid_labels = _fold()
    run_training_with_validation(train, train_labels, valid, valid_labels,
                                 _config(name, tmp_path / "continuous"), "fixture", 0)
    original = engine._train_epoch
    calls = {"n": 0}

    def interrupted(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("simulated interruption")
        return original(*args, **kwargs)

    monkeypatch.setattr(engine, "_train_epoch", interrupted)
    with pytest.raises(RuntimeError):
        run_training_with_validation(train, train_labels, valid, valid_labels,
                                     _config(name, tmp_path / "resumed"), "fixture", 0)
    monkeypatch.setattr(engine, "_train_epoch", original)
    run_training_with_validation(train, train_labels, valid, valid_labels,
                                 _config(name, tmp_path / "resumed"), "fixture", 0)
    a = json.loads((tmp_path / "continuous/state.json").read_text())
    b = json.loads((tmp_path / "resumed/state.json").read_text())
    assert a["history"] == b["history"]
    ma = torch.load(tmp_path / "continuous/best.pt", map_location="cpu", weights_only=False)["model_state"]
    mb = torch.load(tmp_path / "resumed/best.pt", map_location="cpu", weights_only=False)["model_state"]
    assert ma.keys() == mb.keys() and all(torch.equal(ma[k], mb[k]) for k in ma)


def test_branch_models_refuse_the_one_hot_only_entry_points(tmp_path):
    with pytest.raises(ValueError, match="run_training_with_validation"):
        engine.run_training_only(_sequences(10, 6), [0, 1] * 5, _config("capsprom_branch_capsule", tmp_path))


def test_variant_block_is_required_and_exclusive(tmp_path):
    with pytest.raises(ValueError, match="capsprom_variant"):
        NeuralTrainingConfig(
            model_name="capsprom_basic", random_seed=1, validation_fraction=0.2, batch_size=4, learning_rate=0.001,
            maximum_epochs=1, patience=1, checkpoint_path=tmp_path / "b.pt", state_path=tmp_path / "s.json",
            capsule=SMALL, reconstruction_weight=0.0, capsprom_variant=CapsPromVariantConfig(embedding_dim=4))
    with pytest.raises(ValueError, match="embedding_dim"):
        NeuralTrainingConfig(
            model_name="capsprom_embed_k1", random_seed=1, validation_fraction=0.2, batch_size=4, learning_rate=0.001,
            maximum_epochs=1, patience=1, checkpoint_path=tmp_path / "b.pt", state_path=tmp_path / "s.json",
            capsule=SMALL, reconstruction_weight=0.0, capsprom_variant=CapsPromVariantConfig())


def test_fast_k2_equals_k2():
    """Same parameters as A2; outputs and gradients equal up to summation order."""

    one_hot = encode_one_hot(_sequences(16, 8), 81)
    models = {}
    for name in ("capsprom_embed_k2", "capsprom_embed_k2_fast"):
        torch.manual_seed(3)
        models[name] = build_variant(name, SMALL, _variant(name))
    sparse, dense = models["capsprom_embed_k2"], models["capsprom_embed_k2_fast"]
    a, b = sparse.state_dict(), dense.state_dict()
    assert a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)
    out_a, out_b = sparse(one_hot).scores, dense(one_hot).scores
    assert torch.allclose(out_a, out_b, rtol=1e-5, atol=1e-7)  # convolution algorithms differ in summation order
    out_a.sum().backward()
    out_b.sum().backward()
    for (name, pa), pb in zip(sparse.named_parameters(), dense.parameters()):
        assert torch.allclose(pa.grad, pb.grad, rtol=1e-5, atol=1e-7), name
