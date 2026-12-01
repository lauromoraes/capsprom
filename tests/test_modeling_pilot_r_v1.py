"""Draft contract of modeling pilot R (R-338): pins, arm sizes, and closed gates."""

import hashlib
import json
from pathlib import Path

import yaml

from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_rc import CapsPromRC, CapsPromRCConfig

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/modeling_pilot_r_v1.yaml").read_text(encoding="utf-8"))


def _count(module) -> int:
    return sum(p.numel() for p in module.parameters())


def test_pins_match_the_files():
    inputs = CONTRACT["inputs"]
    for key in ("g3_study_contract", "g3_lock_record", "training_contract", "precedent"):
        assert hashlib.sha256((ROOT / inputs[key]).read_bytes()).hexdigest() == inputs[f"{key}_sha256"]


def test_gates_are_closed_and_nothing_reads_test():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "training_enabled": False, "test_evaluation_enabled": False}
    assert CONTRACT["contract"]["confirmatory_use_enabled"] is False


def test_arm_sizes_match_the_models():
    locks = json.loads((ROOT / CONTRACT["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))["datasets"]
    fields = set(CapsPromConfig.__dataclass_fields__)
    design = CONTRACT["design"]
    assert design["fits"] == len(design["arms"]) * len(design["datasets"]) * len(design["seeds"]) * len(design["folds"])
    for entry in design["datasets"]:
        lock = locks[entry["dataset_id"]]
        assert lock["trial"] == entry["lock_trial"]
        capsule = {k: v for k, v in lock["config"].items() if k in fields} | {"decoder_mode": "disabled"}
        rc = capsule | {"primary_channels": capsule["primary_channels"] + capsule["primary_channels"] % 2}
        expected = {
            "R0": _count(CapsProm(CapsPromConfig(**capsule))),
            "R2": _count(CapsPromRC(CapsPromRCConfig(**rc))),
            "R3": _count(CapsPromRC(CapsPromRCConfig(**rc | {"convolution_filters": 2 * rc["convolution_filters"]}))),
            "R4": _count(CapsPromRC(CapsPromRCConfig(**rc, head="invariant"))),
        }
        expected["R1"] = expected["R0"]
        assert CONTRACT["parameter_matching"]["counts"][entry["dataset_id"]] == expected


def test_the_release_targets_the_contract_and_opens_only_training():
    import pytest

    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs/modeling_pilot_r_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    config_sha256 = hashlib.sha256((ROOT / "configs/modeling_pilot_r_v1.yaml").read_bytes()).hexdigest()
    assert release["scope"]["pilot_config_sha256"] == config_sha256
    assert release["scope"]["host"] == CONTRACT["design"]["host"]["all_datasets"]
    assert int(release["scope"]["maximum_fits"].split()[0]) == CONTRACT["design"]["fits"]
    assert [s["dataset_id"] for s in release["transfer"]["sources"]] == [
        d["dataset_id"] for d in CONTRACT["design"]["datasets"]]  # fmt: skip
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_pilot_release(path, config_sha256) == hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, config_sha256)
