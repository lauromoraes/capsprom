"""The G3 refit contract v2 (R-539, R-544): pins, what it keeps from v1, its adjust, and the driver wiring."""

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from capsprom import g3_final
from capsprom.models.capsprom import CapsPromConfig
from capsprom.neural_training import NeuralTrainingConfig
from scripts.run_g3_local_study import main

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs/capsprom_g3_local_final_v1.yaml"
V2 = ROOT / "configs/capsprom_g3_local_final_v2.yaml"
# Pilot readouts v2 pins; git-ignored, so absent on remote check hosts.
needs_snapshots = pytest.mark.skipif(
    not all((ROOT / "outputs/remote_snapshots" / p / "readout.json").exists()
            for p in ("capsprom_stem_norm_pilot_v1", "capsprom_f1_rate_pilot_v1")),
    reason="the returned pilot readouts are not on this machine",
)  # fmt: skip


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _config() -> NeuralTrainingConfig:
    return NeuralTrainingConfig(model_name="capsprom_basic", capsule=CapsPromConfig(decoder_mode="disabled"),
                                learning_rate=0.001, batch_size=32, maximum_epochs=2, patience=1, random_seed=1,
                                validation_fraction=0.2, reconstruction_weight=0.0, checkpoint_path=Path("b.pt"),
                                state_path=Path("s.json"))  # fmt: skip


@needs_snapshots
def test_stage_loads_with_every_pin_and_the_v1_seeds():
    stage = g3_final.load_final_stage(V2, ROOT, check_ledgers=False)
    inherits = stage.contract["inherits"]
    assert {"predecessor", "stem_choice", "stem_choice_readout", "rate_choice", "rate_choice_readout"} <= set(inherits)
    assert stage.output_root == ROOT / "outputs/capsprom_g3_local_final_v2"
    assert stage.seeds == g3_final.load_final_stage(V1, ROOT, check_ledgers=False).seeds


@needs_snapshots
def test_a_changed_pin_is_refused(tmp_path):
    contract = _load(V2)
    contract["inherits"]["rate_choice_readout_sha256"] = "0" * 64
    path = tmp_path / V2.name
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="pinned file hash"):
        g3_final.load_final_stage(path, ROOT, check_ledgers=False)


def test_a_missing_required_pin_is_refused(tmp_path):
    contract = _load(V2)
    del contract["inherits"]["lock_record_sha256"]
    path = tmp_path / V2.name
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="does not pin lock_record"):
        g3_final.load_final_stage(path, ROOT, check_ledgers=False)


def test_v2_keeps_everything_of_v1_but_the_declared_changes():
    v1, v2 = _load(V1), _load(V2)
    assert v2["inherits"]["predecessor_sha256"] == g3_final.sha256_file(V1)
    for key in ("study_contract", "lock_record", "frozen_space", "training_contract", "materialization_record"):
        assert v2["inherits"][f"{key}_sha256"] == v1["inherits"][f"{key}_sha256"], key
    for key in ("seeds", "maximum_epochs", "patience"):
        assert v2["epoch_selection"][key] == v1["epoch_selection"][key], key
    assert v2["epoch_selection"]["rule"].split()[0] == g3_final.RULE
    assert v2["data"] == v1["data"]
    assert (v2["plan"]["inner_fits"], v2["plan"]["final_fits"]) == (v1["plan"]["inner_fits"], v1["plan"]["final_fits"])


@needs_snapshots
def test_only_the_approval_gate_is_open():
    assert _load(V2)["execution_gates"] == {"owner_contract_approval": True, "epoch_selection_enabled": False,
                                            "final_fits_enabled": False, "test_evaluation_enabled": False}  # fmt: skip
    with pytest.raises(ValueError):
        g3_final.load_final_stage(V2, ROOT, check_ledgers=False).gate("epoch_selection_enabled", None)


def test_adjust_is_f1_at_twice_the_rate_under_v2_and_none_under_v1():
    assert g3_final.training_adjust(_load(V1)) is None
    config = g3_final.training_adjust(_load(V2))(_config())
    assert config.capsule.vote_scaling == "inverse_sqrt" and config.capsule.stem_normalization == "none"
    assert config.learning_rate == pytest.approx(0.002)
    with pytest.raises(ValueError, match="locked CapsProm"):
        g3_final.training_adjust(_load(V2))(SimpleNamespace(model_name="cnnprom_ecoli"))


@pytest.mark.parametrize("field, value", [("vote_scaling", "none"), ("learning_rate", "the lock's learning rate")])
def test_adjust_refuses_an_unreadable_change(field, value):
    contract = _load(V2)
    contract["changes_from_v1"][field] = value
    with pytest.raises(ValueError, match=field):
        g3_final.training_adjust(contract)


def _wire(monkeypatch, captured):
    real = g3_final.load_final_stage
    monkeypatch.setattr(g3_final, "load_final_stage", lambda path, root: real(path, root, check_ledgers=False))
    monkeypatch.setattr(g3_final.FinalStage, "gate", lambda self, gate, release: "release-sha")
    monkeypatch.setattr(g3_final, "prepare", lambda stage, root: None)
    plan = {"contract_sha256": "c", "jobs": [], "test_partitions_read": False}
    for name in ("recon_inner_fit", "recon_final_fit"):
        monkeypatch.setattr(g3_final, name, lambda stage, root, name=name, **kw: captured.setdefault(name, kw))
    monkeypatch.setattr(g3_final, "run_epoch_selection", lambda stage, fit, **kw: plan)
    monkeypatch.setattr(g3_final, "run_final_fits", lambda stage, fit, **kw: plan)


@needs_snapshots
@pytest.mark.parametrize("stage, fit", [("epochs", "recon_inner_fit"), ("final", "recon_final_fit")])
def test_the_driver_passes_the_v2_adjust_to_every_fit(monkeypatch, stage, fit):
    captured: dict = {}
    _wire(monkeypatch, captured)
    main(["final", "--contract", str(V2.relative_to(ROOT)), "--stage", stage, "--device", "cpu"], root=ROOT)
    adjust = captured[fit]["adjust"]
    assert adjust is not None and adjust(_config()).learning_rate == pytest.approx(0.002)
    captured.clear()
    main(["final", "--contract", str(V1.relative_to(ROOT)), "--stage", stage, "--device", "cpu"], root=ROOT)
    assert captured[fit]["adjust"] is None


@needs_snapshots
def test_the_driver_refuses_test_scoring_under_v2(monkeypatch):
    _wire(monkeypatch, {})
    with pytest.raises(ValueError, match="same adjust"):
        main(["final", "--contract", str(V2.relative_to(ROOT)), "--stage", "test", "--device", "cpu"], root=ROOT)


@needs_snapshots
def test_final_release_draft_targets_v2_and_opens_only_final_fits_once_authorized(tmp_path):
    path = ROOT / "configs/capsprom_g3_local_final_v2_final_release_v1.yaml"
    release, contract = _load(path), _load(V2)
    scope = release["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(V2)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    epochs = ROOT / "configs/capsprom_g3_local_final_v2_epochs_release_v1.yaml"
    assert scope["epoch_selection_release_sha256"] == g3_final.sha256_file(epochs)
    assert scope["seeds"] == contract["epoch_selection"]["seeds"] and scope["maximum_final_fits"].startswith("360")
    assert release["release"]["status"] == "draft_pending_owner_authorization"
    assert not any(release["execution_gates"].values())
    stage = g3_final.load_final_stage(V2, ROOT, check_ledgers=False)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("final_fits_enabled", path)
    release["execution_gates"]["final_fits_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    stage.gate("final_fits_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("epoch_selection_enabled", opened)


def test_adjust_equals_the_pilot_arm_it_adopts():
    from capsprom.f1_rate_pilot import adjust_for

    assert g3_final.training_adjust(_load(V2))(_config()) == adjust_for("F1-x2")(_config())
