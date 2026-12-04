import json
import math
import random
import statistics
from pathlib import Path

import pytest
import torch

import capsprom.neural_training as engine
from capsprom.models.capsprom import CapsProm, CapsPromConfig, squash
from capsprom.models.capsprom_efficient import (
    EFFICIENT_MODELS,
    SelfAttentionRoutingCapsules,
    build_efficient,
    efficient_parameter_count,
    exp_squash,
    lock_parameter_count,
    matched_primary_channels,
)
from capsprom.neural_training import NeuralTrainingConfig, encode_one_hot, run_training_with_validation

ROOT = Path(__file__).resolve().parents[1]
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
SMALL = CapsPromConfig(convolution_filters=16, primary_channels=4, primary_dim=8, decoder_mode="disabled")
STRIDED = CapsPromConfig(convolution_filters=32, convolution_kernel=13, primary_channels=3, primary_dim=11,
                         primary_kernel=7, primary_stride=2, routing_gradient_mode="full", decoder_mode="disabled")


def _count(model: torch.nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def _sequences(count: int, seed: int) -> list[str]:
    rng = random.Random(seed)
    return ["".join(rng.choice("ACGT") for _ in range(81)) for _ in range(count)]


def _lock_capsule(entry: dict) -> CapsPromConfig:
    keys = ("convolution_filters", "convolution_kernel", "primary_channels", "primary_dim", "primary_kernel",
            "primary_stride", "routing_iterations", "routing_gradient_mode")
    return CapsPromConfig(**{k: entry["config"][k] for k in keys}, decoder_mode="disabled")


@pytest.mark.parametrize("capsule", [SMALL, STRIDED], ids=["stride1", "stride2"])
@pytest.mark.parametrize("name", EFFICIENT_MODELS)
def test_forward_shapes_and_gradients(name, capsule):
    torch.manual_seed(0)
    model = build_efficient(name, capsule)
    one_hot = encode_one_hot(_sequences(6, 1), 81)
    output = model(one_hot)
    assert output.scores.shape == (6, 2) and output.capsules.shape == (6, 2, 16)
    assert output.reconstruction is None
    assert torch.all(output.scores >= 0) and torch.all(output.scores < 1)
    output.scores.sum().backward()
    grads = {n: p.grad for n, p in model.named_parameters()}
    assert all(g is not None and torch.isfinite(g).all() for g in grads.values())
    # V of the rank-2 arms has no gradient while U is at its zero start.
    exempt = {"digit_capsules.bias", "digit_capsules.position_v"}
    assert all(g.abs().sum() > 0 for n, g in grads.items() if n not in exempt), name


@pytest.mark.parametrize("capsule", [SMALL, STRIDED], ids=["stride1", "stride2"])
@pytest.mark.parametrize("name", EFFICIENT_MODELS)
def test_parameter_count_formula_matches_the_model(name, capsule):
    assert efficient_parameter_count(name, capsule) == _count(build_efficient(name, capsule))
    assert lock_parameter_count(capsule) == _count(CapsProm(capsule))


def test_primary_capsule_geometry_follows_the_design():
    one_hot = encode_one_hot(_sequences(3, 2), 81)
    lock_capsules = STRIDED.primary_capsules
    for name in ("capsprom_effcaps_routing", "capsprom_effcaps_primary", "capsprom_effcaps"):
        assert build_efficient(name, STRIDED).primary_capsules(one_hot).shape == (3, lock_capsules, 11)
    faithful = build_efficient("capsprom_effcaps_faithful", STRIDED)
    assert faithful.primary_capsules(one_hot).shape == (3, 32 // 8, 8)
    # Q1 adds only the routing bias to the lock: 2 per primary capsule.
    assert efficient_parameter_count("capsprom_effcaps_routing", STRIDED) == lock_parameter_count(STRIDED) + 2 * lock_capsules


def test_q1_keeps_the_lock_stem_and_primary_layout():
    torch.manual_seed(5)
    lock = CapsProm(STRIDED)
    q1 = build_efficient("capsprom_effcaps_routing", STRIDED)
    q1.convolution.load_state_dict(lock.convolution.state_dict())
    q1.primary_convolution.load_state_dict(lock.primary_convolution.state_dict())
    one_hot = encode_one_hot(_sequences(4, 3), 81)
    x = lock._channels_first(one_hot)
    primary = lock.primary_convolution(torch.relu(lock.convolution(x)))
    primary = primary.reshape(4, 3, 11, STRIDED.primary_positions).permute(0, 1, 3, 2).reshape(4, -1, 11)
    assert torch.allclose(q1.primary_capsules(one_hot), squash(primary))


def test_self_attention_routing_matches_the_reference_formula():
    torch.manual_seed(1)
    layer = SelfAttentionRoutingCapsules(5, 3, 2, 4)
    with torch.no_grad():
        layer.bias.normal_()
    inputs = torch.randn(2, 5, 3)
    expected = torch.empty(2, 2, 4)
    for b in range(2):
        votes = [[inputs[b, i] @ layer.weight[i, j] for i in range(5)] for j in range(2)]
        agreement = torch.tensor([[sum(float((votes[j][i] @ votes[j][k]).detach()) for k in range(5)) / math.sqrt(4)
                                   for i in range(5)] for j in range(2)])
        coupling = agreement.softmax(dim=0) + layer.bias.detach()
        for j in range(2):
            expected[b, j] = sum(coupling[j, i] * votes[j][i] for i in range(5))
    assert torch.allclose(layer(inputs), squash(expected), atol=1e-5)


def test_exp_squash_formula_and_zero_vector():
    vectors = torch.tensor([[3.0, 4.0], [0.0, 0.0]], requires_grad=True)
    out = exp_squash(vectors)
    assert torch.allclose(out[0], (1 - math.exp(-5.0)) * torch.tensor([0.6, 0.8]))
    assert torch.equal(out[1], torch.zeros(2))
    out.sum().backward()
    assert torch.isfinite(vectors.grad).all()


def test_faithful_capsules_group_consecutive_channels_and_use_exp_squash():
    model = build_efficient("capsprom_effcaps_faithful", SMALL)
    assert isinstance(model.digit_capsules, SelfAttentionRoutingCapsules)
    assert model.digit_capsules.squash is exp_squash
    one_hot = encode_one_hot(_sequences(2, 4), 81)
    features = torch.relu(model.convolution(one_hot.transpose(1, 2).unsqueeze(1)))
    values = model.depthwise(features).reshape(2, 16)
    assert torch.allclose(model.primary_capsules(one_hot), exp_squash(values.reshape(2, 2, 8)))
    assert model.depthwise.kernel_size == (1, 81 - SMALL.convolution_kernel + 1)


def test_lock_counts_and_matching_on_the_g3_locks():
    datasets = json.loads(LOCKS.read_text())["datasets"]
    assert len(datasets) == 36
    widened = []
    for entry in datasets.values():
        capsule = _lock_capsule(entry)
        target = lock_parameter_count(capsule)
        assert target == entry["parameters"]
        channels = matched_primary_channels(capsule)
        assert channels >= capsule.primary_channels
        matched = CapsPromConfig(**{**capsule.__dict__, "primary_channels": channels})
        count = efficient_parameter_count("capsprom_effcaps", matched)
        assert 0.95 * target <= count <= 1.05 * target
        if channels > capsule.primary_channels:
            narrower = CapsPromConfig(**{**capsule.__dict__, "primary_channels": channels - 1})
            assert efficient_parameter_count("capsprom_effcaps", narrower) < 0.95 * target
        widened.append(channels)
    assert statistics.median(widened) == 32.5 and min(widened) == 21 and max(widened) == 61


def _config(name: str, folder: Path, epochs: int = 3, capsule: CapsPromConfig = SMALL) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(
        model_name=name, random_seed=42, validation_fraction=0.2, batch_size=8, learning_rate=0.001,
        maximum_epochs=epochs, patience=10, checkpoint_path=folder / "best.pt", state_path=folder / "state.json",
        capsule=capsule, reconstruction_weight=0.0, device="cpu",
    )


def _fold():
    train, valid = _sequences(32, 4), _sequences(12, 5)
    return train, [i % 2 for i in range(32)], valid, [i % 2 for i in range(12)]


@pytest.mark.parametrize("name", EFFICIENT_MODELS)
def test_each_arm_trains_through_the_engine(name, tmp_path):
    train, train_labels, valid, valid_labels = _fold()
    result = run_training_with_validation(train, train_labels, valid, valid_labels,
                                          _config(name, tmp_path, epochs=2), "fixture", 0)
    state = json.loads((tmp_path / "state.json").read_text())
    assert result.epochs_completed == 2 and len(state["history"]) == 2
    assert state["contract"]["model_name"] == name


@pytest.mark.parametrize("name", ["capsprom_effcaps", "capsprom_effcaps_faithful"])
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


def test_training_config_rejects_what_the_arms_cannot_read(tmp_path):
    with pytest.raises(ValueError, match="decoder"):
        _config("capsprom_effcaps", tmp_path, capsule=CapsPromConfig(convolution_filters=16, primary_channels=4))
    with pytest.raises(ValueError, match="divisible by 8"):
        _config("capsprom_effcaps_faithful", tmp_path,
                capsule=CapsPromConfig(convolution_filters=12, primary_channels=4, decoder_mode="disabled"))


def test_mean_routing_scales_the_reference_sum_by_classes_over_inputs():
    torch.manual_seed(2)
    reference = SelfAttentionRoutingCapsules(5, 3, 2, 4)
    mean = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="mean")
    mean.load_state_dict(reference.state_dict())
    inputs = torch.randn(3, 5, 3)
    votes = torch.einsum("bid,ijdo->bjio", inputs, reference.weight)
    agreement = (votes * votes.sum(dim=2, keepdim=True)).sum(-1) / 2.0
    total = ((agreement.softmax(dim=1) + reference.bias).unsqueeze(-1) * votes).sum(2)
    assert torch.allclose(mean(inputs), squash(total * 2 / 5), atol=1e-6)


def test_pooled_routing_matches_its_formula_and_stays_bounded():
    torch.manual_seed(3)
    layer = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="pool")
    with torch.no_grad():
        layer.bias.normal_()
    inputs = torch.randn(2, 5, 3)
    expected = torch.empty(2, 2, 4)
    for b in range(2):
        for j in range(2):
            votes = torch.stack([inputs[b, i] @ layer.weight[i, j] for i in range(5)])
            logits = votes @ votes.mean(0) / 2.0 + layer.bias[j]
            expected[b, j] = (logits.softmax(0).unsqueeze(-1) * votes).sum(0)
    assert torch.allclose(layer(inputs), squash(expected), atol=1e-5)
    # A convex combination: the pre-squash norm never exceeds the largest vote, whatever N is.
    wide = SelfAttentionRoutingCapsules(1500, 3, 2, 4, aggregation="pool")
    with torch.no_grad():
        wide.weight.mul_(100)
    x = torch.randn(2, 1500, 3)
    votes = torch.einsum("bid,ijdo->bjio", x, wide.weight)
    logits = (votes * votes.mean(dim=2, keepdim=True)).sum(-1) / 2.0 + wide.bias
    s = (logits.softmax(dim=2).unsqueeze(-1) * votes).sum(2)
    assert torch.all(s.norm(dim=-1) <= votes.norm(dim=-1).amax(dim=2) + 1e-3)


def test_pilot_s_arms_reuse_the_primary_capsules_of_q1_and_q3():
    one_hot = encode_one_hot(_sequences(3, 6), 81)
    for name, base in (("capsprom_effcaps_mean", "capsprom_effcaps"), ("capsprom_effcaps_pool", "capsprom_effcaps"),
                       ("capsprom_effcaps_routing_pool", "capsprom_effcaps_routing")):
        torch.manual_seed(7)
        arm = build_efficient(name, STRIDED)
        torch.manual_seed(7)
        reference = build_efficient(base, STRIDED)
        assert torch.allclose(arm.primary_capsules(one_hot), reference.primary_capsules(one_hot))
        assert efficient_parameter_count(name, STRIDED) == efficient_parameter_count(base, STRIDED)


def test_unknown_aggregation_is_refused():
    with pytest.raises(ValueError, match="aggregation"):
        SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="sum")


def test_mean_gain_starts_as_the_reference_sum_and_learns_its_scale():
    torch.manual_seed(4)
    reference = SelfAttentionRoutingCapsules(5, 3, 2, 4)
    gained = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="mean", gain=True)
    gained.load_state_dict({**reference.state_dict(), "log_gain": gained.log_gain.detach().clone()})
    assert torch.allclose(gained.log_gain, torch.full((2,), math.log(5 / 2)))
    inputs = torch.randn(3, 5, 3)
    assert torch.allclose(gained(inputs), reference(inputs), atol=1e-6)
    gained(inputs).norm(dim=-1).sum().backward()
    assert gained.log_gain.grad is not None and gained.log_gain.grad.abs().sum() > 0


def test_pool_gain_scales_the_pooled_vote_by_exp_of_the_gain():
    torch.manual_seed(5)
    pool = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="pool")
    gained = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="pool", gain=True)
    with torch.no_grad():
        gained.weight.copy_(pool.weight)
        gained.log_gain.copy_(torch.tensor([0.3, -1.2]))
    inputs = torch.randn(3, 5, 3)
    votes = torch.einsum("bid,ijdo->bjio", inputs, pool.weight)
    logits = (votes * votes.mean(dim=2, keepdim=True)).sum(-1) / 2.0
    total = (logits.softmax(dim=2).unsqueeze(-1) * votes).sum(2) * torch.tensor([0.3, -1.2]).exp().view(1, 2, 1)
    assert torch.allclose(gained(inputs), squash(total), atol=1e-6)


def test_gain_needs_a_bounded_aggregation():
    with pytest.raises(ValueError, match="gain"):
        SelfAttentionRoutingCapsules(5, 3, 2, 4, gain=True)


def test_gain_arms_extend_s1_and_s2_by_one_parameter_per_class():
    one_hot = encode_one_hot(_sequences(3, 8), 81)
    for name, base in (("capsprom_effcaps_mean_gain", "capsprom_effcaps_mean"),
                       ("capsprom_effcaps_pool_gain", "capsprom_effcaps_pool")):
        torch.manual_seed(9)
        arm = build_efficient(name, STRIDED)
        torch.manual_seed(9)
        reference = build_efficient(base, STRIDED)
        assert torch.allclose(arm.primary_capsules(one_hot), reference.primary_capsules(one_hot))
        assert efficient_parameter_count(name, STRIDED) == efficient_parameter_count(base, STRIDED) + 2
        assert torch.allclose(arm.digit_capsules.log_gain.exp(), torch.full((2,), STRIDED.primary_capsules / 2))


def test_cosine_pool_matches_its_formula_and_ignores_the_vote_scale():
    torch.manual_seed(6)
    layer = SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="pool", gain=True, cosine=True)
    with torch.no_grad():
        layer.log_temperature.copy_(torch.tensor([0.5, 2.0]))
        layer.bias.normal_()
    assert torch.allclose(SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="pool", gain=True,
                                                       cosine=True).log_temperature.exp(), torch.full((2,), 10.0))
    inputs = torch.randn(3, 5, 3)
    votes = torch.einsum("bid,ijdo->bjio", inputs, layer.weight)
    mean = votes.mean(dim=2, keepdim=True)
    cosine = (votes * mean).sum(-1) / (votes.norm(dim=-1) * mean.norm(dim=-1))
    logits = cosine * torch.tensor([0.5, 2.0]).exp().view(1, 2, 1) + layer.bias
    total = (logits.softmax(dim=2).unsqueeze(-1) * votes).sum(2) * layer.log_gain.exp().view(1, 2, 1)
    assert torch.allclose(layer(inputs), squash(total), atol=1e-6)
    # Unlike the dot-product logit, a smaller vote scale leaves the pooling weights unchanged.
    small = 1e-3 * inputs
    expected = (logits.softmax(dim=2).unsqueeze(-1) * 1e-3 * votes).sum(2) * layer.log_gain.exp().view(1, 2, 1)
    assert torch.allclose(layer(small), squash(expected), atol=1e-7)
    layer(inputs).norm(dim=-1).sum().backward()
    assert layer.log_temperature.grad is not None and layer.log_temperature.grad.abs().sum() > 0


def test_cosine_needs_the_pool_aggregation():
    with pytest.raises(ValueError, match="cosine"):
        SelfAttentionRoutingCapsules(5, 3, 2, 4, aggregation="mean", cosine=True)


def test_cosine_arm_extends_s2g_by_one_temperature_per_class():
    one_hot = encode_one_hot(_sequences(3, 8), 81)
    torch.manual_seed(9)
    arm = build_efficient("capsprom_effcaps_pool_cos", STRIDED)
    torch.manual_seed(9)
    reference = build_efficient("capsprom_effcaps_pool_gain", STRIDED)
    assert torch.allclose(arm.primary_capsules(one_hot), reference.primary_capsules(one_hot))
    assert efficient_parameter_count("capsprom_effcaps_pool_cos", STRIDED) == \
        efficient_parameter_count("capsprom_effcaps_pool_gain", STRIDED) + 2 == _count(arm)


def test_entmax15_is_a_sparse_distribution_with_the_closed_form_of_two_inputs():
    from capsprom.models.capsprom_efficient import entmax15

    torch.manual_seed(11)
    logits = torch.randn(3, 2, 40) * 4
    weights = entmax15(logits, dim=2)
    assert weights.shape == logits.shape and torch.all(weights >= 0)
    assert torch.allclose(weights.sum(dim=2), torch.ones(3, 2), atol=1e-5)
    assert (weights == 0).any()  # exact zeros at this logit scale
    assert torch.allclose(entmax15(torch.zeros(4, 7)), torch.full((4, 7), 1 / 7))
    # Two inputs, t = (z1 - z2) / 2: p1 = ((t + sqrt(2 - t^2)) / 2)^2 below t = 1, and 1 from there.
    t = torch.tensor([0.0, 0.5, 1.0, 1.5])
    pair = entmax15(torch.stack([t * 2, torch.zeros(4)], dim=-1))
    expected = torch.where(t >= 1, 1.0, ((t + (2 - t.clamp(max=1) ** 2).sqrt()) / 2) ** 2)
    assert torch.allclose(pair[:, 0], expected, atol=1e-6)
    logits.requires_grad_(True)
    (entmax15(logits, dim=2) * torch.randn(3, 2, 40)).sum().backward()
    assert torch.isfinite(logits.grad).all()


def test_entmax15_gradient_is_finite_where_delta_is_exactly_zero():
    """Pilot W's W4 crash (R-588): z = [0, 0, -1, -1] gives delta = 0 exactly at rho = 4."""
    from capsprom.models.capsprom_efficient import entmax15

    logits = torch.tensor([0.0, 0.0, -2.0, -2.0], requires_grad=True)
    weights = entmax15(logits)
    (weights * torch.tensor([1.0, 2.0, 3.0, 4.0])).sum().backward()
    assert torch.allclose(weights.detach(), torch.tensor([0.5, 0.5, 0.0, 0.0]))
    # closed form: grad logits = s (g - sum(s g) / sum(s)) with s = sqrt(weights)
    assert torch.allclose(logits.grad, torch.tensor([-0.5, 0.5, 0.0, 0.0]) * 0.5**0.5)


def test_shared_votes_equal_the_per_capsule_layer_with_tied_weights():
    torch.manual_seed(12)
    channels, positions = 3, 5
    shared = SelfAttentionRoutingCapsules(channels * positions, 4, 2, 6, aggregation="pool", shared_channels=channels)
    per_capsule = SelfAttentionRoutingCapsules(channels * positions, 4, 2, 6, aggregation="pool")
    with torch.no_grad():
        shared.bias.normal_()
        per_capsule.bias.copy_(shared.bias)
        per_capsule.weight.copy_(shared.weight.repeat_interleave(positions, dim=0))
    inputs = torch.randn(2, channels * positions, 4)
    assert torch.allclose(shared(inputs), per_capsule(inputs), atol=1e-6)
    with pytest.raises(ValueError, match="divide"):
        SelfAttentionRoutingCapsules(7, 4, 2, 6, aggregation="pool", shared_channels=3)
    with pytest.raises(ValueError, match="entmax"):
        SelfAttentionRoutingCapsules(6, 4, 2, 6, aggregation="mean", entmax=True)


def test_pilot_t_arms_extend_s2g_by_the_factorial():
    one_hot = encode_one_hot(_sequences(3, 13), 81)
    torch.manual_seed(14)
    reference = build_efficient("capsprom_effcaps_pool_gain", STRIDED)
    base = efficient_parameter_count("capsprom_effcaps_pool_gain", STRIDED)
    for name in ("capsprom_effcaps_entmax", "capsprom_effcaps_shared", "sparsecapsprom"):
        torch.manual_seed(14)
        arm = build_efficient(name, STRIDED)
        assert torch.allclose(arm.primary_capsules(one_hot), reference.primary_capsules(one_hot))
    assert efficient_parameter_count("capsprom_effcaps_entmax", STRIDED) == base
    saved = (STRIDED.primary_capsules - STRIDED.primary_channels) * 2 * STRIDED.primary_dim * STRIDED.output_dim
    assert efficient_parameter_count("capsprom_effcaps_shared", STRIDED) == base - saved
    assert efficient_parameter_count("sparsecapsprom", STRIDED) == base - saved


def test_rank2_votes_match_their_formula_and_start_as_the_shared_layer():
    torch.manual_seed(15)
    channels, positions = 3, 4
    layer = SelfAttentionRoutingCapsules(channels * positions, 5, 2, 6, aggregation="pool",
                                         shared_channels=channels, positional_rank=2)
    shared = SelfAttentionRoutingCapsules(channels * positions, 5, 2, 6, aggregation="pool", shared_channels=channels)
    with torch.no_grad():
        shared.weight.copy_(layer.weight)
    inputs = torch.randn(2, channels * positions, 5)
    assert torch.allclose(layer(inputs), shared(inputs))  # U starts at zero
    with torch.no_grad():
        layer.position_u.normal_()
    full = SelfAttentionRoutingCapsules(channels * positions, 5, 2, 6, aggregation="pool")
    with torch.no_grad():
        for i in range(channels * positions):
            c = i // positions
            for j in range(2):
                full.weight[i, j] = layer.weight[c, j] + layer.position_u[i, j] @ layer.position_v[c, j].T
    assert torch.allclose(layer(inputs), full(inputs), atol=1e-5)
    layer(inputs).norm(dim=-1).sum().backward()
    assert layer.position_u.grad.abs().sum() > 0
    with pytest.raises(ValueError, match="positional"):
        SelfAttentionRoutingCapsules(6, 5, 2, 6, aggregation="pool", positional_rank=2)


def test_rank2_arms_add_the_positional_parameters_to_the_shared_arms():
    n, c, d, o = STRIDED.primary_capsules, STRIDED.primary_channels, STRIDED.primary_dim, STRIDED.output_dim
    extra = 2 * 2 * (n * d + c * o)
    assert efficient_parameter_count("capsprom_effcaps_rank2", STRIDED) == \
        efficient_parameter_count("capsprom_effcaps_shared", STRIDED) + extra
    assert efficient_parameter_count("sparsecapsprom_rank2", STRIDED) == \
        efficient_parameter_count("sparsecapsprom", STRIDED) + extra
