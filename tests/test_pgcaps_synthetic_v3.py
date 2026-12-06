import json
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import pgcaps_synthetic as runner
from capsprom.data.loading import sha256_file
from capsprom.models.pgcaps import sigma70_tss_set
from capsprom.models.pgcaps_v2 import build_arm_v2
from capsprom.models.pgcaps_v3 import build_arm_v3
from capsprom.models.spacing_caps import one_hot

X = one_hot(sigma70_tss_set(16, seed=0)[0])


def _pair(arm_v3, arm_v2):
    torch.manual_seed(0)
    v3 = build_arm_v3(arm_v3)
    torch.manual_seed(0)
    v2 = build_arm_v2(arm_v2)
    return v3, v2


def test_c4_divides_the_v2_sum_by_one_batch_scalar():
    v3, v2 = _pair("PG2v3", "PG2v2")
    v3.train()
    v3(X)
    v2(X)
    raw = v3.last_raw_norm
    rms = (raw.square().mean() + 1e-6).sqrt()  # epsilon 1e-6 of the contract
    assert torch.allclose(rms, v3.last_scale, rtol=1e-5)
    normalised_rms = (raw / v3.last_scale).square().mean().sqrt().item()
    assert normalised_rms == pytest.approx((1 - 1e-6 / rms.item() ** 2) ** 0.5, rel=1e-5)
    assert torch.equal(v3.last_tss, v2.last_tss)  # one scalar keeps argmax_t
    assert v3.running_square.item() == pytest.approx(v3.last_scale.item() ** 2 - 1e-6, rel=1e-4)


def test_evaluation_uses_the_running_scale():
    model = build_arm_v3("PG2v3")
    model.train()
    model(X)
    model(X[:8])
    expected = (model.running_square.item() + 1e-6) ** 0.5
    model.eval()
    with torch.no_grad():
        model(X[8:])
    assert model.last_scale.item() == pytest.approx(expected)


def test_max_arm_has_no_c10_and_two_head_parameters():
    model = build_arm_v3("PG2v3m")
    names = dict(model.named_parameters())
    assert not hasattr(model, "head") and "log_scale" not in names
    assert sum(p.numel() for n, p in names.items() if n.startswith("max_linear")) == 2


@pytest.mark.parametrize("arm", ["PG2v3", "PG2pv3", "PG2v3m"])
def test_v3_arm_trains_its_geometry(arm):
    torch.manual_seed(0)
    model = build_arm_v3(arm)
    out = model(X)
    assert out.shape == (16,)
    out.sum().backward()
    unused = [n for n, p in model.named_parameters() if p.grad is None]
    assert not unused, unused
    assert model.delta_unit.grad.abs().sum() > 0 and model.sigma_unit.grad.abs().sum() > 0


@pytest.mark.parametrize("arm", ["PG2v3", "PG2v3m"])
def test_v3_fit_traces_the_scale(arm):
    result = runner.train_fit(arm, 0, epochs=1, sets=((60, 1), (40, 2)))
    row = result["trace"][0]
    for key in ("promoter_scale", "raw_norm_quantiles", "normalised_norm_quantiles", "delta"):
        assert key in row
    assert (result["final"]["row_distance"] is None) == (arm == "PG2v3m")


def test_v3_plan_and_readout(tmp_path, monkeypatch):
    plan = runner.prepare(tmp_path / "v3", "abc", "v3")
    assert len(plan["units"]) == 30 and not any(u.startswith("PG1") for u in plan["units"])
    v1, v3 = tmp_path / "v1", tmp_path / "v3"
    base = {"accuracy": 0.9, "mcc": 0.7, "row_distance": 0.7, "collapsed": False, "tss_share_within": 0.85,
            "one_box_rejection": 0.9, "decoy_positive_acceptance": 0.9, "class_saturation": 0.0,
            "first_epoch_above_08": 4}  # fmt: skip
    for arm, sha, final in (
        ("PG1", runner.CONTRACT_SHA256, base | {"mcc": 0.5}),
        ("PG2", runner.CONTRACT_SHA256, base),
        ("PG2p", runner.CONTRACT_SHA256, base),
        ("PG2v3", runner.STAGES["v3"]["sha256"], base),
        ("PG2pv3", runner.STAGES["v3"]["sha256"], base),
        ("PG2v3m", runner.STAGES["v3"]["sha256"], base | {"row_distance": None, "class_saturation": None, "mcc": 0.6}),
    ):  # fmt: skip
        for seed in runner.SEEDS:
            root = v1 if arm in ("PG1", "PG2", "PG2p") else v3
            path = runner.fit_path(root, arm, seed)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"final": final, "contract_sha256": sha}), encoding="utf-8")
    (v1 / "readout.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(runner, "V1_READOUT_SHA256", sha256_file(v1 / "readout.json"))
    for seed in runner.SEEDS:
        runner.fit_path(v3, "PG1", seed).write_bytes(runner.fit_path(v1, "PG1", seed).read_bytes())
    result = runner.readout(v3, "v3", v1)
    assert set(result["gate"]) >= {"PG2v3", "PG2pv3"} and "PG2v3m" not in result["gate"]
    assert result["summary"]["PG2v3m"]["class_saturation"] is None
    assert result["descriptive"]["PG2v3m"]["mcc_minus_pg2v3"]["0"] == pytest.approx(-0.1)
    assert result["versus_v1"]["PG2pv3"]["0"]["mcc"] == pytest.approx(0.0)


def test_v3_contract_matches_the_runner():
    path = Path("configs/pgcaps_synthetic_stage_v3.yaml")
    assert sha256_file(path) == runner.STAGES["v3"]["sha256"]
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    stage = runner.STAGES["v3"]
    assert tuple(contract["design"]["arms"]) == ("PG1", *stage["tested"], *stage["descriptive"])
    inputs = contract["inputs"]
    for key in ("v2_contract", "v1_model_code", "v2_model_code"):  # pinned code unchanged
        assert sha256_file(Path(inputs[key])) == inputs[f"{key}_sha256"], key
