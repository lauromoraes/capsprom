"""Approved contract of modeling pilot U (R-545, R-553): pins, rates, arm sizes, and closed gates."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.capsprom_rc import CapsPromRC, CapsPromRCConfig

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/modeling_pilot_u_v1.yaml").read_text(encoding="utf-8"))
COMMITTED = ("g3_study_contract", "g3_lock_record", "training_contract", "precedent", "stem_choice",
             "rate_choice", "g3_refit_contract")  # fmt: skip
SNAPSHOTS = (
    "precedent_decide",
    "stem_choice_readout",
    "rate_choice_readout",
)  # git-ignored returns


def _count(module) -> int:
    return sum(p.numel() for p in module.parameters())


def _locks() -> dict:
    return json.loads((ROOT / CONTRACT["inputs"]["g3_lock_record"]).read_text(encoding="utf-8"))[
        "datasets"
    ]


@pytest.mark.parametrize("key", COMMITTED)
def test_pins_match_the_files(key):
    inputs = CONTRACT["inputs"]
    assert hashlib.sha256((ROOT / inputs[key]).read_bytes()).hexdigest() == inputs[f"{key}_sha256"]


@pytest.mark.parametrize("key", SNAPSHOTS)
def test_snapshot_pins_match_when_present(key):
    path = ROOT / CONTRACT["inputs"][key]
    if not path.exists():
        pytest.skip(f"{path} is a returned snapshot, absent in this checkout")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == CONTRACT["inputs"][f"{key}_sha256"]


def test_gates_are_closed_and_nothing_reads_test():
    assert CONTRACT["execution_gates"] == {
        "owner_design_approval": True, "owner_contract_approval": True,
        "training_enabled": False, "test_evaluation_enabled": False}  # fmt: skip
    assert CONTRACT["contract"]["confirmatory_use_enabled"] is False
    assert CONTRACT["decision"]["promotes_to_lock"] is False


def test_rates_are_twice_the_lock_rates():
    locks = _locks()
    for entry in CONTRACT["design"]["datasets"]:
        lock = locks[entry["dataset_id"]]
        assert lock["trial"] == entry["lock_trial"]
        assert lock["config"]["learning_rate"] == entry["lock_learning_rate"]
        assert entry["learning_rate"] == pytest.approx(2 * entry["lock_learning_rate"], rel=1e-12)


def test_arm_sizes_match_the_models():
    locks = _locks()
    fields = set(CapsPromConfig.__dataclass_fields__)
    design, arms = CONTRACT["design"], CONTRACT["arms"]
    assert design["fits"] == len(design["arms"]) * len(design["datasets"]) * len(
        design["seeds"]
    ) * len(design["folds"])
    assert design["fits"] == 300 and design["seeds"] == [42, 43, 44, 45, 46]
    signed = {k: arms["U2"][k] for k in ("head", "rc_minus_dims")}
    assert (
        signed
        == {k: arms["U3"][k] for k in ("head", "rc_minus_dims")}
        == {"head": "signed", "rc_minus_dims": 8}
    )
    assert (arms["U2"]["oriented_bias"], arms["U3"]["oriented_bias"]) == (True, False)
    for entry in design["datasets"]:
        capsule = {k: v for k, v in locks[entry["dataset_id"]]["config"].items() if k in fields}
        capsule |= {"decoder_mode": "disabled", "vote_scaling": "inverse_sqrt"}
        rc = capsule | {
            "primary_channels": capsule["primary_channels"] + capsule["primary_channels"] % 2
        }
        expected = {
            "U0": _count(CapsProm(CapsPromConfig(**capsule))),
            "U1": _count(CapsPromRC(CapsPromRCConfig(**rc))),
            "U2": _count(CapsPromRC(CapsPromRCConfig(**rc, **signed, oriented_bias=True))),
            "U3": _count(CapsPromRC(CapsPromRCConfig(**rc, **signed))),
        }
        assert CONTRACT["parameter_matching"]["counts"][entry["dataset_id"]] == expected
        assert expected["U2"] - expected["U3"] == 2 * 8  # beta: one 8-vector per class


def test_the_release_targets_the_contract_and_opens_only_training():
    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs/modeling_pilot_u_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    contract_path = ROOT / "configs/modeling_pilot_u_v1.yaml"
    config_sha256 = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    scope = release["scope"]
    assert scope["pilot_config_sha256"] == config_sha256
    assert (
        scope["host"].split()[0]
        == CONTRACT["design"]["host"]["all_datasets"].split()[0]
        == "homegpu01"
    )
    assert int(scope["maximum_fits"].split()[0]) == CONTRACT["design"]["fits"]
    record_path = "manifests/provenance/prokaryotic_orig_common_training_v2_materialization/materialization.json"
    record = json.loads((ROOT / record_path).read_text(encoding="utf-8"))["datasets"]
    sources = release["transfer"]["sources"]
    assert [s["dataset_id"] for s in sources] == [
        d["dataset_id"] for d in CONTRACT["design"]["datasets"]
    ]
    for source in sources:
        expected = record[source["dataset_id"]]
        assert (source["train_sha256"], source["fold_manifest_sha256"]) == (
            expected["train"]["sha256"],
            expected["fold_manifest"]["sha256"],
        )
    snapshots = {s["path"]: s["sha256"] for s in release["transfer"]["pinned_snapshots"]}
    inputs = CONTRACT["inputs"]
    assert snapshots == {inputs[k]: inputs[f"{k}_sha256"] for k in SNAPSHOTS}
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] == "authorized":
        assert (
            check_pilot_release(path, config_sha256)
            == hashlib.sha256(path.read_bytes()).hexdigest()
        )
    else:
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, config_sha256)
