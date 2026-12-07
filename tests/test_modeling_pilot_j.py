import dataclasses
import json
from pathlib import Path

import pytest
import torch

from capsprom.canonical_neural import _canonical_training_config
from capsprom.g3_final import training_adjust
from capsprom.modeling_pilot_j import anchor_jobs, arm_config, decide, load_pilot, prepare_plan, run
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import config_key, model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_j_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
APPROVED_SHA256 = "9fdad626e4b3a35e1fe767d6e1337d076db0861827a750eeea0782d7b5c18596"  # R-787


def test_the_contract_is_the_approved_one():
    from capsprom.data.loading import sha256_file

    assert sha256_file(CONFIG) == APPROVED_SHA256  # a change needs a new version


def _pilot(tmp_path):
    try:
        pilot = load_pilot(CONFIG, ROOT)
    except FileNotFoundError:  # the pinned v3 plan and the training files are git-ignored
        pytest.skip("pinned v3 plan or training files absent")
    return dataclasses.replace(pilot, output_root=tmp_path / "out")


def test_arm_changes_only_the_primary_kernel_and_the_model_builds(tmp_path):
    pilot = _pilot(tmp_path)
    assert pilot.config["execution_gates"] == {"training_enabled": False, "test_evaluation_enabled": False}
    adjust = training_adjust(pilot.stage.contract)
    for dataset in pilot.datasets:
        j0, j1 = arm_config(pilot, dataset, "J0"), arm_config(pilot, dataset, "J1")
        assert j0 == pilot.stage.locks[dataset]["config"] and j0["primary_kernel"] == 7
        assert {k for k in j0 if j0[k] != j1[k]} == {"primary_kernel"} and j1["primary_kernel"] == 5
        assert config_key(j0) != config_key(j1)
        engine = adjust(_canonical_training_config(model_contract("capsprom", j1, RULES), 13, tmp_path))
        assert engine.capsule.class_bias == "learned"
        model = build_neural_model(engine)
        x = torch.nn.functional.one_hot(torch.randint(0, 4, (2, 81)), 4).float()
        assert model(x).scores.shape[0] == 2  # kernel 5 keeps a valid primary-capsule geometry


def _fake(tmp_path, anchor, calls, gain):
    class Fake:
        def __init__(self, arm, seed):
            self.output_dir, self.arm, self.seed = tmp_path / "fake" / arm / str(seed), arm, seed

        def __call__(self, config, dataset, fold):
            calls.append((dataset, self.arm, self.seed, fold, config["primary_kernel"]))
            job = anchor[(dataset, self.seed, fold)]
            up = gain if self.arm == "J1" and ("klebisiella" in dataset or "salmonella" in dataset) else 0.0
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            (out / "result.json").write_text(json.dumps({
                "best_epoch": job["best_epoch"], "best_validation_mcc": job["best_validation_mcc"] + up,
                "epochs_completed": 9, "mlflow_run_id": None}))  # fmt: skip

    return lambda pilot, root, dataset, arm, seed, **_: Fake(arm, seed)


def test_run_checks_first_resumes_and_decides(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)
    assert len(plan["units"]) == 18
    with pytest.raises(FileExistsError):
        prepare_plan(pilot, ROOT)
    anchor = anchor_jobs(pilot, ROOT)
    calls = []
    first = run(pilot, ROOT, limit=2, fit_factory=_fake(tmp_path, anchor, calls, 0.02))
    assert first["check"] == "passed" and len(calls) == 1 + 10
    assert calls[0][1:] == ("J0", 13, 0, 7) and {c[4] for c in calls[1:]} == {5}
    run(pilot, ROOT, fit_factory=_fake(tmp_path, anchor, calls, 0.02))
    assert len(calls) == 1 + 90  # the check is not rerun; completed jobs are skipped
    result = decide(pilot, json.loads((pilot.output_root / "plan_state.json").read_text()), anchor)
    assert result["J1"]["helps"] is True and len(result["J1"]["up"]) == 2 and result["J1"]["down"] == []


def test_a_drop_on_one_dataset_blocks_help(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    prepare_plan(pilot, ROOT)
    anchor = anchor_jobs(pilot, ROOT)
    plan = json.loads((pilot.output_root / "plan_state.json").read_text())
    for unit in plan["units"]:
        shift = 0.02 if "klebisiella" in unit["dataset_id"] or "-18-" in unit["dataset_id"] else 0.0
        shift = -0.02 if "-04-" in unit["dataset_id"] else shift
        for fold in range(5):
            job = anchor[(unit["dataset_id"], unit["seed"], fold)]
            unit["jobs"][f"fold{fold}"] = {"status": "completed", "best_epoch": job["best_epoch"],
                                           "best_validation_mcc": job["best_validation_mcc"] + shift}  # fmt: skip
    result = decide(pilot, plan, anchor)
    assert len(result["J1"]["up"]) == 2 and len(result["J1"]["down"]) == 1 and result["J1"]["helps"] is False


def test_failed_check_stops_the_run(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)

    class Off:
        output_dir = tmp_path / "off"

        def __call__(self, config, dataset, fold):
            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            expected = plan["check"]["expected"]
            (out / "result.json").write_text(json.dumps({**expected, "best_validation_mcc":
                                                         expected["best_validation_mcc"] + 1e-6}))  # fmt: skip

    with pytest.raises(RuntimeError, match="equivalence"):
        run(pilot, ROOT, fit_factory=lambda *a, **k: Off())
    assert json.loads((pilot.output_root / "plan_state.json").read_text())["check"]["status"] == "failed"


def test_run_refuses_without_a_release(tmp_path):
    pilot = _pilot(tmp_path)
    prepare_plan(pilot, ROOT)
    with pytest.raises(ValueError):
        run(pilot, ROOT, fit_factory=lambda *a, **k: None)


def test_the_release_targets_the_approved_contract_and_opens_only_training():
    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/modeling_pilot_j_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert release["scope"]["pilot_contract_sha256"] == APPROVED_SHA256
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] != "authorized":  # a draft never opens the gate
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open"):
            check_release(path, "pilot_contract_sha256", APPROVED_SHA256, "training_enabled")
    else:
        assert check_release(path, "pilot_contract_sha256", APPROVED_SHA256, "training_enabled")
