"""Models and runner of modeling pilot W (R-566 to R-569) on its contract, fakes, and a tiny dataset."""

import dataclasses
import json
from pathlib import Path

import pytest
import torch
import yaml
from test_modeling_pilot_q import _files, _release
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config, prepare_plan, run_queue
from capsprom.modeling_pilot_w import (
    ARMS,
    ENGINE_MODELS,
    adjust_for,
    decide,
    diagnose,
    label,
    load_pilot,
    make_w_fit,
)
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_orth import OrthCapsHead, _BatchedHouseholder, build_orth, keep_mask
from capsprom.neural_training import build_neural_model
from capsprom.modeling_pilot_u import read_rows
from capsprom.recon_global import ReconFit, config_key, materialize_recon_training, materialized_files, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_w_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
LOCK = {"convolution_filters": 32, "convolution_kernel": 9, "primary_channels": 3, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
        "learning_rate": 0.001, "batch_size": 16}  # fmt: skip
SMALL = CapsPromConfig(**{k: v for k, v in LOCK.items() if k not in ("learning_rate", "batch_size")},
                       decoder_mode="disabled", vote_scaling="inverse_sqrt")  # fmt: skip


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(CONFIG, ROOT)


def _x(n=6, seed=0):
    g = torch.Generator().manual_seed(seed)
    return torch.nn.functional.one_hot(torch.randint(0, 4, (n, 81), generator=g), 4).float()


def _build(name):
    capsule = dataclasses.replace(SMALL, vote_scaling="none") if name == "capsprom_orthcaps" else SMALL
    torch.manual_seed(0)
    return build_orth(name, capsule)


def test_keep_mask_drops_smaller_similar_capsules_within_type_only():
    a, b = torch.tensor([1.0, 0.0]), torch.tensor([0.0, 1.0])
    # two types of three positions: type 0 holds a, 0.5a, b; type 1 holds 0.5a, a, a (tie)
    primary = torch.stack([a, 0.5 * a, b, 0.5 * a, a, a]).unsqueeze(0)
    keep = keep_mask(primary, channels=2)
    assert keep.tolist() == [[True, False, True, False, True, False]]  # ties go to the earlier position
    assert keep_mask(primary, channels=1).tolist() == [[True, False, True, False, False, False]]
    assert keep_mask(primary, channels=2, theta=1.0).all()  # cosine never exceeds 1


def test_pruned_capsules_cast_no_vote_and_f1_counts_the_kept():
    model = _build("capsprom_pruned")
    layer = model.digit_capsules
    layer.record_routing = True
    with torch.no_grad():
        model(_x())
    coupling, votes, summed = layer.last_routing
    keep = layer.last_keep
    assert (votes[~keep] == 0).all() and not keep.all()
    expected = (coupling.unsqueeze(-1) * votes).sum(1) * keep.sum(1).float().rsqrt().view(-1, 1, 1)
    assert torch.allclose(summed, expected, atol=1e-6)


@pytest.mark.parametrize("name", ["capsprom_orthvotes", "capsprom_pruned_orthvotes", "capsprom_orthcaps"])
def test_orthogonal_votes_keep_the_primary_norm_and_the_gain_starts_at_1(name):
    model = _build(name)
    w = model.digit_capsules.weight
    eye = torch.eye(w.shape[-2]).expand(*w.shape[:2], -1, -1)
    assert torch.allclose(w @ w.transpose(-1, -2), eye, atol=1e-5)
    assert torch.equal(model.digit_capsules.log_gain.detach(), torch.zeros(2))
    u = torch.nn.functional.normalize(torch.randn(4, w.shape[0], w.shape[2]), dim=-1) * 0.7
    votes = torch.einsum("bid,ijdo->bijo", u, w)
    assert torch.allclose(torch.linalg.vector_norm(votes, dim=-1), torch.full(votes.shape[:3], 0.7), atol=1e-5)


def test_batched_householder_equals_torch_map_and_its_gradient():
    from torch.nn.utils.parametrizations import orthogonal

    torch.manual_seed(1)
    for shape in ((16, 8), (5, 2, 8, 16)):  # a tall matrix and a batch of wide ones
        module = torch.nn.Module()
        module.weight = torch.nn.Parameter(torch.randn(shape))
        orthogonal(module, "weight", orthogonal_map="householder")
        reference = module.parametrizations.weight[0]
        fast = _BatchedHouseholder.__new__(_BatchedHouseholder)
        fast.__dict__ = reference.__dict__
        x = module.parametrizations.weight.original.detach().clone()
        with torch.no_grad():
            x.add_(0.3 * torch.randn_like(x))  # away from the start, diagonal signs kept
            x.diagonal(dim1=-2, dim2=-1).copy_(module.parametrizations.weight.original.diagonal(dim1=-2, dim2=-1))
        a, b = x.clone().requires_grad_(), x.clone().requires_grad_()
        out_ref, out_fast = reference(a), fast(b)
        assert torch.allclose(out_ref, out_fast, atol=1e-5)
        g = torch.randn_like(out_ref)
        (out_ref * g).sum().backward()
        (out_fast * g).sum().backward()
        assert torch.allclose(a.grad, b.grad, atol=1e-4)


def test_every_arm_starts_from_the_lock_initialization():
    torch.manual_seed(0)
    lock = CapsProm(SMALL)
    model = _build("capsprom_pruned")
    for name, tensor in lock.state_dict().items():
        assert torch.equal(tensor, model.state_dict()[name])


def test_w4_pools_over_kept_capsules_with_entmax_and_the_f1_scale():
    model = _build("capsprom_orthcaps")
    head = model.digit_capsules
    assert isinstance(head, OrthCapsHead)
    head.record_routing = True
    with torch.no_grad():
        lengths = model(_x()).scores
    weights, votes, summed = head.last_routing
    keep = head.last_keep
    assert torch.allclose(weights.sum(-1), torch.ones_like(weights.sum(-1)), atol=1e-5)
    assert (weights.transpose(1, 2)[~keep] == 0).all()
    kept = keep.sum(1).float().view(-1, 1, 1)
    assert torch.allclose(summed, (weights.unsqueeze(-1) * votes).sum(2) * kept.sqrt() / 2, atol=1e-6)
    assert torch.allclose(lengths, torch.linalg.vector_norm(summed, dim=-1).square().div(
        1 + torch.linalg.vector_norm(summed, dim=-1).square()), atol=1e-5)  # fmt: skip
    model.digit_capsules.record_routing = False
    model(_x()).scores.sum().backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())


def test_builders_refuse_the_wrong_vote_scaling():
    with pytest.raises(ValueError, match="F1"):
        build_orth("capsprom_pruned", dataclasses.replace(SMALL, vote_scaling="none"))
    with pytest.raises(ValueError, match="no vote scaling"):
        build_orth("capsprom_orthcaps", SMALL)


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_is_the_lock_with_the_training_changes_and_its_model(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path)
        job = adjust_for(arm, 2.0)(base)
        entry = next(d for d in pilot.config["design"]["datasets"] if d["dataset_id"] == dataset)
        assert job.model_name == ENGINE_MODELS[arm]
        assert job.learning_rate == pytest.approx(entry["learning_rate"], rel=1e-12)
        assert job.capsule.vote_scaling == ("none" if arm == "W4" else "inverse_sqrt")
        model = build_neural_model(job)
        key = {"W0": "W0_W1", "W1": "W0_W1", "W2": "W2_W3", "W3": "W2_W3", "W4": "W4"}[arm]
        assert sum(p.numel() for p in model.parameters()) == pilot.config["parameter_matching"]["counts"][dataset][key]


def test_load_refuses_a_changed_threshold(tmp_path):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["architecture"]["pruning"]["theta"] = 0.8
    changed = tmp_path / "modeling_pilot_w_v1.yaml"
    changed.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="threshold"):
        load_pilot(changed, ROOT)


def test_labels_follow_the_contract():
    assert label({"a": 0.01, "b": 0.02}, 0.01) == "helps"  # the bound reaches it
    assert label({"a": -0.01, "b": 0.02}, 0.01) == "harmless"
    assert label({"a": -0.02, "b": 0.02}, 0.01) == "hurts or mixed"
    assert label({"a": None, "b": 0.02}, 0.01) is None


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = 0.5 + 0.005 * ARMS.index(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        history = [{"epoch": e, "validation_mcc": score if e > 6 else 0.0} for e in range(1, 19)]
        (job / "state.json").write_text(json.dumps({"history": history}))
        return score


def test_plan_runs_and_decides(pilot, tmp_path):
    assert pilot.config["execution_gates"]["training_enabled"] is False
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    out = tmp_path / "out"
    plan = prepare_plan(pilot, _files(pilot), out)
    assert len(plan["units"]) == 75
    _FakeFit.calls = []
    run_queue(pilot, ROOT, out, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 375 == pilot.config["design"]["fits"]
    result = decide(json.loads((out / "plan_state.json").read_text()), pilot.config, out)
    # fake scores rise by 0.005 per arm index: W1 harmless, W2 to W4 help
    assert result["labels"] == {"pruning": "harmless", "orthogonal_votes": "helps", "combined": "helps",
                                "full_head": "helps"}  # fmt: skip
    assert result["kept_as_candidates"] == ["orthogonal_votes", "combined", "full_head"]
    assert all(abs(v) < 1e-12 for v in result["median_differences"]["interaction"].values())
    assert set(result["late_starts"].values()) == {25}


def test_w_fit_uses_the_arm_adjust(pilot, tmp_path):
    plan = {"datasets": [{"dataset_id": d, "files": f} for d, f in _files(pilot).items()]}
    unit = {"key": "k", "dataset_id": next(iter(pilot.locks)), "arm": "W4", "seed": 44}
    fit = make_w_fit(pilot, ROOT, plan, unit, tmp_path, device="cpu")
    assert fit.tags["capsprom.pilot_arm"] == "W4" and fit.seed == 44
    base = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, "W4", 44), RULES), 44, tmp_path)
    job = fit.adjust(base)
    assert (job.model_name, job.learning_rate, job.capsule.vote_scaling) == ("capsprom_orthcaps", 0.002, "none")


def test_diagnose_rescores_validation_rows(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
    rows = read_rows(tmp_path, files["d1.recon"])
    out = tmp_path / "pilot"
    out.mkdir()
    plan = {"config_sha256": pilot.sha256,
            "datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{arm}--s43", "dataset_id": "d1.recon", "arm": arm, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed"} for k in FOLDS}} for arm in ARMS]}  # fmt: skip
    (out / "plan_state.json").write_text(json.dumps(plan))

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                        adjust=adjust_for(unit["arm"], 2.0))  # fmt: skip

    for unit in plan["units"]:
        fit = factory(pilot, tmp_path, plan, unit, out)
        for fold in FOLDS:
            fit(fit_config(LOCK, unit["arm"], 43), "d1.recon", fold)
    report = diagnose(pilot, tmp_path, out, fit_factory=factory)
    assert set(report) == {f"d1--{arm}--s43" for arm in ARMS}
    assert all(entry["rows"] == len(rows) for entry in report.values())
    assert "median_zeroed" not in report["d1--W0--s43"] and "median_coupling_deviation" in report["d1--W0--s43"]
    for arm in ("W1", "W3", "W4"):
        entry = report[f"d1--{arm}--s43"]
        assert 0 <= entry["median_zeroed"] <= 1 and entry["median_cross_type"] >= 0
    assert report["d1--W2--s43"]["median_vote_ratio"] == pytest.approx(1.0, abs=1e-4)  # orthogonal votes
    assert len(report["d1--W4--s43"]["median_entmax_zero_among_kept_by_class"]) == 2
    assert len(report["d1--W2--s43"]["class_gain_by_fold"]) == len(FOLDS)
