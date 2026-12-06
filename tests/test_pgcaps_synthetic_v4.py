import json
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import pgcaps_synthetic as runner
from capsprom.data.loading import sha256_file
from capsprom.models import pgcaps
from capsprom.models.pgcaps import sigma70_tss_set
from capsprom.models.pgcaps_v4 import BatchScale, build_arm_v4
from capsprom.models.spacing_caps import one_hot

X = one_hot(sigma70_tss_set(16, seed=0)[0])


def test_batch_scale_trains_on_the_batch_and_evaluates_on_the_running_value():
    scale = BatchScale()
    sums = torch.randn(4, 5, 3) * 0.01
    out = scale(sums)
    assert out.square().sum(-1).mean().item() == pytest.approx(
        1 - 1e-6 / scale.last_scale.item() ** 2, rel=1e-5
    )
    assert scale.running_square.item() == pytest.approx(sums.square().sum(-1).mean().item())
    scale.eval()
    scale(sums * 10)
    assert scale.last_scale.item() == pytest.approx((scale.running_square.item() + 1e-6) ** 0.5)
    assert scale.last_batch_scale.item() > 5 * scale.last_scale.item()


def test_c5_divides_the_class_sum_by_one_scalar():
    torch.manual_seed(0)
    model = build_arm_v4("PG2v4")
    captured = {}
    original = model.head.squash

    def spy(sums):
        captured["sums"] = sums
        return original(sums)

    model.head.squash = spy
    model(X)
    raw = captured["sums"]
    assert torch.allclose(raw.norm(dim=-1), model.class_scale.last_raw_norm)
    ratio = model.class_scale.last_raw_norm[:, 1] / model.class_scale.last_raw_norm[:, 0]
    normalised = raw / model.class_scale.last_scale
    assert torch.allclose(normalised.norm(dim=-1)[:, 1] / normalised.norm(dim=-1)[:, 0], ratio)


def test_c6_needs_two_types():
    model = build_arm_v4("PG2v4m")
    model.eval()
    model.promoter_scale.running_square.fill_(1.0)  # evaluation scale 1, so lengths are readable
    one, two = torch.zeros(1, 1, 4, 8), torch.zeros(1, 1, 4, 8)
    one[0, 0, 0, 0] = 3.0
    two[0, 0, 0, 0], two[0, 0, 1, 1] = 3.0, 3.0

    def promoter_length(by_type):
        top = by_type.norm(dim=-1).topk(2, dim=-1).values
        total = by_type.sum(2)
        summed = total / (total.norm(dim=-1, keepdim=True) + 1e-6) * top[..., 1:]
        return pgcaps.squash(model.normalise(summed)).norm(dim=-1).item()

    assert promoter_length(one) < 1e-6 < 0.5 < promoter_length(two)


@pytest.mark.parametrize("arm", ["PG2v4", "PG2pv4", "PG2v4m"])
def test_v4_arm_trains_its_geometry(arm):
    torch.manual_seed(0)
    model = build_arm_v4(arm)
    out = model(X)
    assert out.shape == (16,)
    out.sum().backward()
    unused = [n for n, p in model.named_parameters() if p.grad is None]
    assert not unused, unused
    assert model.delta_unit.grad.abs().sum() > 0 and model.sigma_unit.grad.abs().sum() > 0
    assert "running_square" not in dict(model.named_buffers())  # the v3 buffer is replaced
    assert hasattr(model, "class_scale") == (arm != "PG2v4m")


@pytest.mark.parametrize("arm", ["PG2v4", "PG2v4m"])
def test_v4_fit_traces_the_added_fields(arm):
    result = runner.train_fit(arm, 0, epochs=1, sets=((60, 1), (40, 2)))
    row = result["trace"][0]
    for key in ("promoter_scale", "promoter_batch_scale", "agreement_share", "delta", "sigma"):
        assert key in row
    assert ("class_scale" in row) == (arm == "PG2v4")
    assert "one_box_rejection" in result["final"]


def test_v4_plan_and_readout(tmp_path, monkeypatch):
    plan = runner.prepare(tmp_path / "v4", "abc", "v4")
    assert len(plan["units"]) == 30 and not any(u.startswith("PG1") for u in plan["units"])
    v1, v4 = tmp_path / "v1", tmp_path / "v4"
    base = {"accuracy": 0.9, "mcc": 0.7, "row_distance": 0.7, "collapsed": False, "tss_share_within": 0.85,
            "one_box_rejection": 0.9, "decoy_positive_acceptance": 0.9, "class_saturation": 0.0,
            "first_epoch_above_08": 4}  # fmt: skip
    sha = runner.STAGES["v4"]["sha256"]
    for arm, contract, final in (
        ("PG1", runner.CONTRACT_SHA256, base | {"mcc": 0.5}),
        ("PG2", runner.CONTRACT_SHA256, base),
        ("PG2p", runner.CONTRACT_SHA256, base),
        ("PG2v4", sha, base),
        ("PG2pv4", sha, base),
        ("PG2v4m", sha, base | {"row_distance": None, "class_saturation": None, "mcc": 0.6}),
    ):
        for seed in runner.SEEDS:
            root = v1 if arm in ("PG1", "PG2", "PG2p") else v4
            path = runner.fit_path(root, arm, seed)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"final": final, "contract_sha256": contract}), "utf-8")
    (v1 / "readout.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(runner, "V1_READOUT_SHA256", sha256_file(v1 / "readout.json"))
    for seed in runner.SEEDS:
        runner.fit_path(v4, "PG1", seed).write_bytes(runner.fit_path(v1, "PG1", seed).read_bytes())
    result = runner.readout(v4, "v4", v1)
    assert set(result["gate"]) >= {"PG2v4", "PG2pv4"} and "PG2v4m" not in result["gate"]
    assert result["descriptive"]["PG2v4m"]["mcc_minus_pg2v4"]["0"] == pytest.approx(-0.1)


def test_v4_contract_matches_the_runner():
    path = Path("configs/pgcaps_synthetic_stage_v4.yaml")
    assert sha256_file(path) == runner.STAGES["v4"]["sha256"]
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    stage = runner.STAGES["v4"]
    assert tuple(contract["design"]["arms"]) == ("PG1", *stage["tested"], *stage["descriptive"])
    inputs = contract["inputs"]
    for key in ("v3_contract", "v1_model_code", "v2_model_code", "v3_model_code", "head_code"):
        assert sha256_file(Path(inputs[key])) == inputs[f"{key}_sha256"], key


def test_tss_offsets_reports_signed_errors_of_accepted_positives():
    result = runner.tss_offsets("PG2v4", 0, epochs=1, sets=((60, 1), (40, 2)))
    for row in result["rows"]:
        assert row["spacer"] in range(15, 20) and row["tss"] >= 0
    summary = result["signed_error"]
    assert summary["rows"] == len(result["rows"])
    if result["rows"]:
        assert sum(summary["counts"].values()) == summary["rows"]


def test_tss_offsets_summary_reads_a_constant_shift(monkeypatch):
    sets = ((60, 1), (40, 2))
    _, labels, records = sigma70_tss_set(40, seed=2)

    class Shifted(torch.nn.Module):  # accepts every row, argmax 3 nt after the true TSS
        def forward(self, x):
            self.last_tss = torch.tensor(records["tss"] + 3)
            return torch.ones(len(x))

    def fake_fit(arm, seed, epochs, sets, observe):
        observe(Shifted(), epochs)
        return {"final": {}}

    monkeypatch.setattr(runner, "train_fit", fake_fit)
    summary = runner.tss_offsets("PG2v4", 0, epochs=1, sets=sets)["signed_error"]
    assert summary["rows"] == int(labels.sum())
    assert summary["median"] == 3 and summary["share_within_2_of_median"] == 1.0
    assert summary["counts"] == {"3": int(labels.sum())}


def test_tss_offsets_init_delta_and_shift_test():
    result = runner.tss_offsets("PG2v4", 0, epochs=1, sets=((60, 1), (40, 2)),
                                init_delta=[10.0, 33.0, 10.0, 33.0], shifts=(0.0, 5.0))  # fmt: skip
    assert set(result["shift_test"]) == {"0.0", "5.0"}
    assert all("loss" in v for v in result["shift_test"].values())
