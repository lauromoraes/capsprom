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
