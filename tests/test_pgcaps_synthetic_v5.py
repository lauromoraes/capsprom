import math
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import pgcaps_synthetic as runner
from capsprom.data.loading import sha256_file
from capsprom.models import pgcaps
from capsprom.models.pgcaps import sigma70_tss_set
from capsprom.models.pgcaps_v4 import build_arm_v4
from capsprom.models.spacing_caps import one_hot

SETS = ((60, 1), (40, 2))


def test_tss_loss_is_zero_without_positives_and_the_cross_entropy_for_one_row():
    lengths = torch.tensor([[0.1, 0.9, 0.2], [0.5, 0.1, 0.3]], requires_grad=True)
    tss = torch.tensor([1, -1])
    none = runner.tss_loss(lengths, tss, torch.tensor([False, False]))
    assert none.item() == 0.0
    none.backward()  # still part of the graph
    one = runner.tss_loss(lengths, tss, torch.tensor([True, False]), temperature=0.1)
    logits = [0.1 / 0.1, 0.9 / 0.1, 0.2 / 0.1]
    expected = -logits[1] + math.log(sum(math.exp(v) for v in logits))
    assert one.item() == pytest.approx(expected, rel=1e-4)  # float32


def test_zero_weight_reproduces_the_v4_fit():
    v4 = runner.train_fit("PG2v4", 0, epochs=2, sets=SETS)
    v5 = runner.train_fit("PG2v5", 0, epochs=2, sets=SETS, tss_weight=0.0)
    for old, new in zip(v4["trace"], v5["trace"]):
        assert new["loss"] == old["loss"] and new["delta"] == old["delta"]
        assert new["bce"] == old["loss"]
    for key in ("accuracy", "mcc", "row_distance", "one_box_rejection"):
        assert v5["final"][key] == v4["final"][key]
    assert v5["arm"] == "PG2v5" and v5["tss_weight"] == 0.0


def test_tss_weight_is_refused_outside_v5():
    with pytest.raises(ValueError, match="v5"):
        runner.train_fit("PG2v4", 0, epochs=1, sets=SETS, tss_weight=1.0)


@pytest.mark.parametrize("arm", ["PG2v5", "PG2pv5", "PG2v5m"])
def test_the_tss_term_alone_reaches_delta_and_sigma(arm):
    torch.manual_seed(0)
    model = build_arm_v4(arm.replace("v5", "v4"))
    captured = {}
    model.promoter_scale.register_forward_hook(lambda m, i, o: captured.update(normalised=o))
    _, labels, records = sigma70_tss_set(16, seed=0)
    model(one_hot(sigma70_tss_set(16, seed=0)[0]))
    lengths = pgcaps.squash(captured["normalised"]).norm(dim=-1)
    assert lengths.shape[1] > records["tss"].max()
    term = runner.tss_loss(lengths, torch.tensor(records["tss"]), torch.tensor(labels) == 1)
    term.backward()
    assert model.delta_unit.grad.abs().sum() > 0 and model.sigma_unit.grad.abs().sum() > 0


def test_v5_fit_traces_the_two_loss_parts_and_the_signed_error():
    result = runner.train_fit("PG2v5", 0, epochs=1, sets=SETS)
    row = result["trace"][0]
    assert row["loss"] == pytest.approx(row["bce"] + runner.TSS_WEIGHT * row["tss_loss"])
    assert result["tss_weight"] == 1.0 and result["tss_temperature"] == 0.1
    assert "tss_signed_error" in result["final"]


def test_v5_contract_matches_the_runner():
    path = Path("configs/pgcaps_synthetic_stage_v5.yaml")
    assert sha256_file(path) == runner.STAGES["v5"]["sha256"]
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    stage = runner.STAGES["v5"]
    assert tuple(contract["design"]["arms"]) == ("PG1", *stage["tested"], *stage["descriptive"])
    assert contract["owner_answers"]["weight_and_temperature"].startswith(
        f"lambda = {runner.TSS_WEIGHT:g}, tau = {runner.TSS_TEMPERATURE:g}"
    )
    inputs = contract["inputs"]
    for key in ("v4_contract", "v1_model_code", "v2_model_code", "v3_model_code",
                "v4_model_code", "head_code"):  # fmt: skip
        assert sha256_file(Path(inputs[key])) == inputs[f"{key}_sha256"], key


def test_v5_plan_lists_the_three_arms(tmp_path):
    plan = runner.prepare(tmp_path / "v5", "abc", "v5")
    assert len(plan["units"]) == 30 and {u.split("_")[0] for u in plan["units"]} == {
        "PG2v5", "PG2pv5", "PG2v5m"
    }  # fmt: skip
