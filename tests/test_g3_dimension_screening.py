import dataclasses
import json
from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.g3_dimension_screening import (
    anchor_cell,
    anchor_jobs,
    cell_config,
    cells,
    decide,
    load_screening,
    parameters,
    prepare_plan,
    run,
)
from capsprom.g3_final import training_adjust
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import config_key, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/g3_dimension_screening_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
APPROVED_SHA256 = "ca52c192508d11c510784896f6036b6d27be9a565c9d9450a30bb158dcfbd839"  # R-1011
UNITS = 104  # 13 datasets x 8 new cells x 1 seed; the anchor cell comes from the v3 plan


def test_the_contract_is_the_approved_one():
    from capsprom.data.loading import sha256_file

    assert sha256_file(CONFIG) == APPROVED_SHA256  # a change needs a new version


def _screening(tmp_path):
    try:
        screening = load_screening(CONFIG, ROOT)
    except FileNotFoundError:  # the pinned v3 plan and the training files are git-ignored
        pytest.skip("pinned v3 plan or training files absent")
    return dataclasses.replace(screening, output_root=tmp_path / "out")


def test_the_grid_resolves_the_lock_value_and_keeps_the_anchor_first(tmp_path):
    screening = _screening(tmp_path)
    assert screening.config["execution_gates"] == {
        "training_enabled": False,
        "test_evaluation_enabled": False,
    }
    assert screening.seeds == [42]
    for dataset in screening.datasets:
        lock_dim = int(screening.lock(dataset)["primary_dim"])
        grid = cells(screening, dataset)
        assert grid[0] == anchor_cell(screening, dataset) == f"i{lock_dim}-o16"
        assert (
            len(grid) == len(set(grid)) == 9
        )  # three primary dimensions by three class dimensions
        assert {int(c.split("-")[0][1:]) for c in grid} == {4, 6, lock_dim}
        assert {int(c.split("-o")[1]) for c in grid} == {8, 16, 32}


def test_a_cell_changes_only_the_two_dimensions_and_the_model_builds(tmp_path):
    screening = _screening(tmp_path)
    adjust = training_adjust(screening.stage.contract)
    dataset = "cnnprom-ecoli-sigma70.orig-common-v1"
    lock = screening.lock(dataset)
    anchor = cell_config(screening, dataset, anchor_cell(screening, dataset))
    assert {k: v for k, v in anchor.items() if k != "output_dim"} == dict(lock)
    assert anchor["output_dim"] == 16  # the frozen space's fixed value, so this is the v3 cell
    cell = cell_config(screening, dataset, "i4-o32")
    assert {k for k in anchor if anchor[k] != cell[k]} == {"primary_dim", "output_dim"}
    assert config_key(anchor) != config_key(cell)
    engine = adjust(
        _canonical_training_config(model_contract("capsprom", cell, RULES), 42, tmp_path)
    )
    assert engine.capsule.primary_dim == 4 and engine.capsule.output_dim == 32
    assert engine.capsule.class_bias == "learned"  # SB2 of the v3 training
    model = build_neural_model(engine)
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (2, 81)), 4).float()
    assert model(x).scores.shape[0] == 2


def test_smaller_dimensions_mean_fewer_parameters(tmp_path):
    screening = _screening(tmp_path)
    dataset = "cnnprom-ecoli-sigma70.orig-common-v1"
    anchor = parameters(screening, dataset, anchor_cell(screening, dataset))
    assert parameters(screening, dataset, "i4-o8") < anchor
    assert parameters(screening, dataset, "i4-o16") < anchor
    assert parameters(screening, dataset, "i6-o32") > parameters(screening, dataset, "i6-o8")


def _fake(tmp_path, anchor, calls, shift):
    """A fit that copies the anchor fold result, plus `shift(dataset, cell)` on the validation MCC."""

    class Fake:
        def __init__(self, cell, seed):
            self.output_dir, self.cell, self.seed = tmp_path / "fake" / cell / str(seed), cell, seed

        def __call__(self, config, dataset, fold):
            calls.append((dataset, self.cell, self.seed, fold))
            job = anchor[(dataset, self.seed, fold)]
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            (out / "result.json").write_text(json.dumps({
                "best_epoch": job["best_epoch"],
                "best_validation_mcc": job["best_validation_mcc"] + shift(dataset, self.cell),
                "epochs_completed": 9, "mlflow_run_id": None}))  # fmt: skip

    return lambda screening, root, dataset, cell, seed, **_: Fake(cell, seed)


def test_run_checks_first_resumes_and_decides(tmp_path, monkeypatch):
    screening = _screening(tmp_path)
    monkeypatch.setitem(screening.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(screening, ROOT)
    assert len(plan["units"]) == UNITS
    assert set(plan["anchors"]) == set(screening.datasets)
    with pytest.raises(FileExistsError):
        prepare_plan(screening, ROOT)
    anchor = anchor_jobs(screening, ROOT)
    calls: list[tuple] = []
    equal = _fake(tmp_path, anchor, calls, lambda dataset, cell: 0.0)
    first = run(screening, ROOT, limit=2, fit_factory=equal)
    assert first["check"] == "passed" and len(calls) == 1 + 10  # the check job, then two units
    assert calls[0][0] == "cnnprom-ecoli-sigma70.orig-common-v1" and calls[0][1] == "i8-o16"
    run(screening, ROOT, fit_factory=equal)
    assert len(calls) == 1 + 5 * UNITS  # the check is not rerun; completed jobs are skipped
    result = decide(
        screening, json.loads((screening.output_root / "plan_state.json").read_text()), anchor
    )
    assert result["passes"] is True  # every cell ties the anchor, so the smaller ones qualify
    ecoli = result["per_dataset"]["cnnprom-ecoli-sigma70.orig-common-v1"]
    assert (
        ecoli["smallest_qualifying"] == "i4-o8" and ecoli["cells"]["i4-o8"]["parameter_ratio"] < 1
    )
    assert "i8-o32" not in ecoli["qualifying"]  # ties the anchor but is larger than it


def test_a_cell_below_delta_does_not_qualify_and_can_block_the_pass(tmp_path, monkeypatch):
    screening = _screening(tmp_path)
    monkeypatch.setitem(screening.config["execution_gates"], "training_enabled", True)
    prepare_plan(screening, ROOT)
    anchor = anchor_jobs(screening, ROOT)
    plan = json.loads((screening.output_root / "plan_state.json").read_text())
    for unit in plan["units"]:  # every smaller cell loses 0.05, far more than delta
        for fold in range(5):
            job = anchor[(unit["dataset_id"], unit["seed"], fold)]
            unit["jobs"][f"fold{fold}"] = {"status": "completed", "best_epoch": job["best_epoch"],
                                           "best_validation_mcc": job["best_validation_mcc"] - 0.05}  # fmt: skip
    result = decide(screening, plan, anchor)
    assert result["datasets_with_a_qualifying_cell"] == [] and result["passes"] is False


def test_an_incomplete_plan_decides_nothing(tmp_path, monkeypatch):
    screening = _screening(tmp_path)
    monkeypatch.setitem(screening.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(screening, ROOT)
    result = decide(screening, plan, anchor_jobs(screening, ROOT))
    assert result["passes"] is None  # no unit is complete
    assert all(not v["complete"] for v in result["per_dataset"].values())


def test_failed_check_stops_the_run(tmp_path, monkeypatch):
    screening = _screening(tmp_path)
    monkeypatch.setitem(screening.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(screening, ROOT)

    class Off:
        output_dir = tmp_path / "off"

        def __call__(self, config, dataset, fold):
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            expected = plan["check"]["expected"]
            (out / "result.json").write_text(json.dumps({**expected, "best_validation_mcc":
                                                         expected["best_validation_mcc"] + 1e-6}))  # fmt: skip

    with pytest.raises(RuntimeError, match="equivalence"):
        run(screening, ROOT, fit_factory=lambda *a, **k: Off())
    assert (
        json.loads((screening.output_root / "plan_state.json").read_text())["check"]["status"]
        == "failed"
    )


def test_run_refuses_without_a_release(tmp_path):
    screening = _screening(tmp_path)
    prepare_plan(screening, ROOT)
    with pytest.raises(ValueError):
        run(screening, ROOT, fit_factory=lambda *a, **k: None)


def test_the_release_targets_the_approved_contract_and_opens_only_training():
    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/g3_dimension_screening_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert release["scope"]["screening_config_sha256"] == APPROVED_SHA256
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] != "authorized":  # a draft never opens the gate
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open"):
            check_release(path, "screening_config_sha256", APPROVED_SHA256, "training_enabled")
    else:
        assert check_release(path, "screening_config_sha256", APPROVED_SHA256, "training_enabled")
