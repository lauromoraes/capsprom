import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
V2 = yaml.safe_load((ROOT / "configs/capsprom_weight_decay_pilot_v2.yaml").read_text(encoding="utf-8"))
V1 = yaml.safe_load((ROOT / "configs/capsprom_weight_decay_pilot_v1.yaml").read_text(encoding="utf-8"))


def test_pins_match():
    inputs = V2["inputs"]
    for name, value in inputs.items():
        if not name.endswith("_sha256"):
            continue
        path = ROOT / inputs[name.removesuffix("_sha256")]
        if not path.exists():  # outputs/ snapshots are not committed
            assert name.endswith("readout_sha256")
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == value, name


def test_only_the_decay_values_and_host_change_from_v1():
    for key in ("datasets", "training_folds", "validation_fold", "seeds", "epoch_rule", "learning_rate"):
        assert V2["design"][key] == V1["design"][key], key
    assert V2["base_configurations"] == V1["base_configurations"]
    assert V2["readout"]["decision_rule"] == V1["readout"]["decision_rule"]
    arms = {k: v["weight_decay"] for k, v in V2["arms"].items() if isinstance(v, dict)}
    assert arms == {"adam": 0.0, "adamw-3e-2": 0.03, "adamw-1e-1": 0.1, "adamw-3e-1": 0.3}
    assert V2["design"]["planned_fits"].startswith(f"{len(arms) * 2 * 3 * 3} ")
    assert V2["execution"]["host"].startswith("homegpu01")


def test_approved_with_training_and_test_closed():
    assert V2["contract"]["status"] == "design_approved_execution_blocked"
    assert V2["design"]["test_partitions_read"] is False
    gates = V2["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]


def test_runner_reads_the_strong_arms_from_the_contract(tmp_path):
    import pytest

    pytest.importorskip("torch")
    from capsprom.weight_decay_pilot import STRONG_ARMS, load_pilot, run

    contract = ROOT / "configs/capsprom_weight_decay_pilot_v2.yaml"
    assert load_pilot(contract, ROOT)["_arms"] == STRONG_ARMS
    with pytest.raises(ValueError, match="training_enabled is closed"):
        run(contract, ROOT, release_path=None)
    other = tmp_path / "other.yaml"  # an arm list no contract approved is refused
    other.write_text(contract.read_text(encoding="utf-8").replace("weight_decay: 0.3}", "weight_decay: 0.5}"),
                     encoding="utf-8")  # fmt: skip
    with pytest.raises(ValueError, match="arms must be one of"):
        load_pilot(other, ROOT)


def test_readout_takes_the_strong_arms():
    import pytest

    pytest.importorskip("torch")
    from capsprom.weight_decay_pilot import STRONG_ARMS, readout

    seeds = (0, 1, 2)

    def plan(seed, arm):
        value = 0.4 if arm == "adamw-3e-1" else 0.5 + (0.01 * seed if arm == "adam" else 0.0)
        return {"jobs": [{"point_id": b, "dataset_id": d, "status": "completed", "best_validation_mcc": value}
                         for b in ("s20", "s47") for d in ("x", "y", "z")]}  # fmt: skip

    result = readout({(s, a): plan(s, a) for s in seeds for a in STRONG_ARMS}, tuple(STRONG_ARMS))
    assert set(result["arms"]) == {"adamw-3e-2", "adamw-1e-1", "adamw-3e-1"}
    assert result["arms"]["adamw-3e-1"]["median_difference"] == pytest.approx(-0.11)
    assert result["proposed"] == "adam"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    import pytest

    pytest.importorskip("torch")
    from capsprom.recon_global import check_release

    path = ROOT / "configs/capsprom_weight_decay_pilot_v2_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("contract", "training_contract", "materialization_record"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"]
    assert scope["host"].startswith("homegpu01") and "--contract configs/capsprom_weight_decay_pilot_v2.yaml" in (
        release["operations"]["command"]
    )
    digest = scope["contract_sha256"]
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open training_enabled"):
            check_release(path, "contract_sha256", digest, "training_enabled")
        release["execution_gates"]["training_enabled"] = True
        path = tmp_path / "authorized.yaml"
        path.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert check_release(path, "contract_sha256", digest, "training_enabled")
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_release(tmp_path / "both.yaml", "contract_sha256", digest, "training_enabled")
