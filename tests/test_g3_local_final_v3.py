"""The G3 refit contract v3 (R-593, R-635): pins, what it keeps from v2, its gates, and its adjust."""

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from capsprom import g3_final
from capsprom.models.capsprom import CapsPromConfig
from capsprom.neural_training import NeuralTrainingConfig

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "configs/capsprom_g3_local_final_v2.yaml"
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
READOUT = ROOT / "outputs/remote_snapshots/capsprom_symmetry_pilot_v1/readout.json"
needs_readouts = pytest.mark.skipif(
    not READOUT.exists(),
    reason="the pinned pilot readouts are returned snapshots, kept on the workstation",
)


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@needs_readouts
def test_stage_loads_with_every_pin_and_the_v2_seeds():
    stage = g3_final.load_final_stage(V3, ROOT, check_ledgers=False)
    assert {"predecessor", "symmetry_choice", "symmetry_choice_readout"} <= set(
        stage.contract["inherits"]
    )
    assert stage.output_root == ROOT / "outputs/capsprom_g3_local_final_v3"
    assert stage.seeds == g3_final.load_final_stage(V2, ROOT, check_ledgers=False).seeds


def test_v3_keeps_everything_of_v2_but_the_class_bias():
    v2, v3 = _load(V2), _load(V3)
    assert v3["inherits"]["predecessor_sha256"] == g3_final.sha256_file(V2)
    assert {k: v for k, v in v3["inherits"].items() if not k.startswith(("predecessor", "symmetry_choice"))} == {
        k: v for k, v in v2["inherits"].items() if not k.startswith("predecessor")}  # fmt: skip
    changes = dict(v3["changes_from_v1"])
    assert changes.pop("class_bias").split()[0] == "learned"
    assert {k: changes[k] for k in ("vote_scaling", "learning_rate")} == {
        k: v2["changes_from_v1"][k] for k in ("vote_scaling", "learning_rate")}  # fmt: skip
    assert v3["data"] == v2["data"] and v3["locks"]["source"] == v2["locks"]["source"]
    for key in ("seeds", "maximum_epochs", "patience", "rule"):
        assert v3["epoch_selection"][key] == v2["epoch_selection"][key], key
    assert (v3["plan"]["inner_fits"], v3["plan"]["final_fits"]) == (
        v2["plan"]["inner_fits"],
        v2["plan"]["final_fits"],
    )


@needs_readouts
def test_the_symmetry_pilot_proposed_the_adopted_arm():
    import json

    assert ROOT / _load(V3)["inherits"]["symmetry_choice_readout"] == READOUT
    readout = json.loads(READOUT.read_text(encoding="utf-8"))
    assert readout["proposed"] == "SB2"


@needs_readouts
def test_only_the_approval_gate_is_open():
    contract = _load(V3)
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert [gate for gate, open_ in contract["execution_gates"].items() if open_] == [
        "owner_contract_approval"
    ]
    with pytest.raises(ValueError):
        g3_final.load_final_stage(V3, ROOT, check_ledgers=False).gate(
            "epoch_selection_enabled", None
        )


def _config() -> NeuralTrainingConfig:
    return NeuralTrainingConfig(model_name="capsprom_basic", capsule=CapsPromConfig(decoder_mode="disabled"),
                                learning_rate=0.001, batch_size=32, maximum_epochs=2, patience=1, random_seed=1,
                                validation_fraction=0.2, reconstruction_weight=0.0, checkpoint_path=Path("b.pt"),
                                state_path=Path("s.json"))  # fmt: skip


def test_adjust_adds_the_class_bias_under_v3_only():
    v3 = g3_final.training_adjust(_load(V3))(_config())
    v2 = g3_final.training_adjust(_load(V2))(_config())
    assert v3.capsule.class_bias == "learned" and v2.capsule.class_bias == "none"
    assert v3 == replace(v2, capsule=replace(v2.capsule, class_bias="learned"))


def test_adjust_equals_the_pilot_arm_it_adopts():
    from capsprom.symmetry_pilot import adjust_for

    assert g3_final.training_adjust(_load(V3))(_config()) == adjust_for("SB2", _load(V2))(_config())


def test_adjust_refuses_another_class_bias():
    contract = _load(V3)
    contract["changes_from_v1"]["class_bias"] = "none"
    with pytest.raises(ValueError, match="class_bias"):
        g3_final.training_adjust(contract)


@needs_readouts
@pytest.mark.parametrize(
    "stage, fit", [("epochs", "recon_inner_fit"), ("final", "recon_final_fit")]
)
def test_the_driver_passes_the_v3_adjust_to_every_fit(monkeypatch, stage, fit):
    from scripts.run_g3_local_study import main

    captured: dict = {}
    real = g3_final.load_final_stage
    monkeypatch.setattr(
        g3_final, "load_final_stage", lambda path, root: real(path, root, check_ledgers=False)
    )
    monkeypatch.setattr(g3_final.FinalStage, "gate", lambda self, gate, release: "release-sha")
    monkeypatch.setattr(g3_final, "prepare", lambda stage, root: None)
    plan = {"contract_sha256": "c", "jobs": [], "test_partitions_read": False}
    for name in ("recon_inner_fit", "recon_final_fit"):
        monkeypatch.setattr(
            g3_final, name, lambda stage, root, name=name, **kw: captured.setdefault(name, kw)
        )
    monkeypatch.setattr(g3_final, "run_epoch_selection", lambda stage, fit, **kw: plan)
    monkeypatch.setattr(g3_final, "run_final_fits", lambda stage, fit, **kw: plan)
    main(
        ["final", "--contract", str(V3.relative_to(ROOT)), "--stage", stage, "--device", "cpu"],
        root=ROOT,
    )
    assert captured[fit]["adjust"](_config()).capsule.class_bias == "learned"


EPOCHS_RELEASE = ROOT / "configs/capsprom_g3_local_final_v3_epochs_release_v1.yaml"


@needs_readouts
def test_epoch_release_draft_targets_v3_and_opens_only_epoch_selection_once_authorized(tmp_path):
    release, contract = _load(EPOCHS_RELEASE), _load(V3)
    scope = release["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(V3)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    assert scope["seeds"] == contract["epoch_selection"]["seeds"] and scope["maximum_fits"].startswith("1800")
    assert release["release"]["status"] == "authorized"  # R-668
    assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["epoch_selection_enabled"]
    stage = g3_final.load_final_stage(V3, ROOT, check_ledgers=False)
    stage.gate("epoch_selection_enabled", EPOCHS_RELEASE)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("final_fits_enabled", EPOCHS_RELEASE)
    release["execution_gates"]["epoch_selection_enabled"] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("epoch_selection_enabled", closed)


FINAL_RELEASE = ROOT / "configs/capsprom_g3_local_final_v3_final_release_v1.yaml"


@needs_readouts
def test_final_release_targets_v3_and_opens_only_final_fits(tmp_path):
    release, contract = _load(FINAL_RELEASE), _load(V3)
    scope = release["scope"]
    assert scope["final_contract_sha256"] == g3_final.sha256_file(V3)
    assert scope["lock_record_sha256"] == contract["inherits"]["lock_record_sha256"]
    assert scope["epoch_selection_release_sha256"] == g3_final.sha256_file(EPOCHS_RELEASE)
    assert scope["seeds"] == contract["epoch_selection"]["seeds"] and scope["maximum_final_fits"].startswith("360")
    assert release["release"]["status"] == "authorized"
    assert [gate for gate, open_ in release["execution_gates"].items() if open_] == ["final_fits_enabled"]
    stage = g3_final.load_final_stage(V3, ROOT, check_ledgers=False)
    stage.gate("final_fits_enabled", FINAL_RELEASE)
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("epoch_selection_enabled", FINAL_RELEASE)
    release["execution_gates"]["final_fits_enabled"] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        stage.gate("final_fits_enabled", closed)
