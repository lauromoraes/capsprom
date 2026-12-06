import json
import math
from pathlib import Path

import pytest
import torch
import yaml

from capsprom import pgcaps_synthetic as runner
from capsprom.data.loading import sha256_file
from capsprom.models.pgcaps import PGCapsNet, sigma70_tss_set
from capsprom.models.pgcaps_v2 import build_arm_v2
from capsprom.models.spacing_caps import one_hot


def test_corrections_start_and_scale():
    model = build_arm_v2("PG2v2")
    assert torch.allclose(model.delta, torch.linspace(-40, 40, 4))
    assert torch.allclose(model.sigma(), torch.full((4,), 8.0))
    assert model.votes == 176
    assert torch.allclose(model.kernel(), PGCapsNet.kernel(model) / math.sqrt(176))  # C1
    assert {"delta_unit", "sigma_unit"} <= dict(model.named_parameters()).keys()
    assert "delta" not in dict(model.named_parameters()) and "rho" not in dict(
        model.named_parameters()
    )
    with torch.no_grad():
        model.delta_unit.copy_(torch.tensor([-0.25, 0.0, 0.125, 0.3]))
    kernel = model.kernel()
    for m in range(4):
        assert (
            abs(int(kernel[m, 20].argmax()) - (model.centre[20].item() + model.delta[m].item()))
            <= 0.5
        )


@pytest.mark.parametrize("arm", ["PG2v2", "PG2pv2"])
def test_v2_arm_trains_its_geometry(arm):
    x = one_hot(sigma70_tss_set(8, seed=0)[0])
    torch.manual_seed(0)
    model = build_arm_v2(arm)
    out = model(x)
    assert out.shape == (8,)
    out.sum().backward()
    assert all(p.grad is not None for p in model.parameters())
    assert model.delta_unit.grad.abs().sum() > 0 and model.sigma_unit.grad.abs().sum() > 0


def test_v2_fit_traces_geometry_per_epoch():
    result = runner.train_fit("PG2v2", 0, epochs=2, sets=((60, 1), (40, 2)))
    assert [len(row["delta"]) for row in result["trace"]] == [4, 4]
    for key in ("sigma", "class_saturation", "promoter_saturation"):
        assert key in result["trace"][-1]
    for key in ("tss_share_within_decoy_rows", "promoter_saturation"):
        assert key in result["final"]


def _write_v1(root: Path, mcc: float = 0.5) -> None:
    for arm in ("PG1", "PG2", "PG2p"):
        for seed in runner.SEEDS:
            final = {"accuracy": 0.8, "mcc": mcc, "row_distance": 0.7, "collapsed": False, "tss_share_within": 0.1,
                     "one_box_rejection": 0.5, "decoy_positive_acceptance": 0.5, "class_saturation": 0.0,
                     "first_epoch_above_08": 5}  # fmt: skip
            path = runner.fit_path(root, arm, seed)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"final": final, "contract_sha256": runner.CONTRACT_SHA256}),
                encoding="utf-8",
            )
    (root / "readout.json").write_text("{}", encoding="utf-8")


def test_pg1_reuse_needs_an_exact_rerun(tmp_path, monkeypatch):
    v1, v2 = tmp_path / "v1", tmp_path / "v2"
    _write_v1(v1)
    with pytest.raises(ValueError, match="not the v1 run"):
        runner.v1_run_folder(v1)
    monkeypatch.setattr(runner, "V1_READOUT_SHA256", sha256_file(v1 / "readout.json"))
    reference = json.loads(runner.fit_path(v1, "PG1", 0).read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="does not reproduce"):
        runner.reuse_pg1(
            v2, v1, rerun=lambda arm, seed: {"final": reference["final"] | {"mcc": 0.6}}
        )
    assert not (v2 / "fits").exists()
    report = runner.reuse_pg1(v2, runner.v1_run_folder(v1), rerun=lambda arm, seed: reference)
    assert report["copied"] == 10 and max(report["gaps"].values()) == 0
    assert sorted(p.name for p in (v2 / "fits").iterdir())[0] == "PG1_seed0.json"


def test_v2_readout_gates_and_compares_with_v1(tmp_path, monkeypatch):
    v1, v2 = tmp_path / "v1", tmp_path / "v2"
    _write_v1(v1, mcc=0.5)
    monkeypatch.setattr(runner, "V1_READOUT_SHA256", sha256_file(v1 / "readout.json"))
    runner.reuse_pg1(
        v2, v1, rerun=lambda arm, seed: json.loads(runner.fit_path(v1, "PG1", 0).read_text())
    )
    for arm in ("PG2v2", "PG2pv2"):
        for seed in runner.SEEDS:
            final = {"accuracy": 0.9, "mcc": 0.7, "row_distance": 0.7, "collapsed": False, "tss_share_within": 0.85,
                     "one_box_rejection": 0.9, "decoy_positive_acceptance": 0.9, "class_saturation": 0.0,
                     "first_epoch_above_08": 4}  # fmt: skip
            runner.fit_path(v2, arm, seed).write_text(
                json.dumps({"final": final, "contract_sha256": runner.STAGES["v2"]["sha256"]}),
                encoding="utf-8",
            )
    result = runner.readout(v2, "v2", v1)
    assert result["gate"]["PG2v2"]["pass"] and result["gate"]["PG2pv2"]["pass"]
    assert result["versus_v1"]["PG2v2"]["0"]["mcc"] == pytest.approx(0.2)
    assert "pg2pv2_minus_pg2v2" in result


def test_v2_prepare_plans_the_two_new_arms(tmp_path):
    plan = runner.prepare(tmp_path, "abc", "v2")
    assert plan["stage"] == "v2" and len(plan["units"]) == 20
    assert all(not unit.startswith("PG1") for unit in plan["units"])


def test_v2_contract_matches_the_runner():
    path = Path("configs/pgcaps_synthetic_stage_v2.yaml")
    assert sha256_file(path) == runner.STAGES["v2"]["sha256"]
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert tuple(contract["design"]["arms"]) == ("PG1", *runner.STAGES["v2"]["tested"])
    assert tuple(contract["design"]["seeds"]) == runner.SEEDS
    inputs = contract["inputs"]
    assert inputs["v1_readout_sha256"] == runner.V1_READOUT_SHA256
    for key in (
        "v1_contract",
        "v1_release",
        "v1_model_code",
    ):  # v1 files, including pgcaps.py, unchanged
        assert sha256_file(Path(inputs[key])) == inputs[f"{key}_sha256"], key


def test_norm_diagnostic_records_without_changing_the_fit():
    sets = ((60, 1), (40, 2))
    result = runner.norm_diagnostic("PG2v2", 0, epochs=1, sets=sets, at=(0, 1))
    assert set(result["snapshots"]) == {"0", "1"}
    for snapshot in result["snapshots"].values():
        assert set(snapshot) == {"pre_squash", "promoter", "classes"}
        assert all(len(values) == 3 for values in snapshot.values())
    assert len(result["epoch1_gradient_norm"]["delta_unit"]) == 1  # one batch of 60 rows
    assert result["trace"] == runner.train_fit("PG2v2", 0, epochs=1, sets=sets)["trace"]
