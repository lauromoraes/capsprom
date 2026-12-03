import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PILOT = yaml.safe_load((ROOT / "configs/capsprom_dropout_pilot_v1.yaml").read_text(encoding="utf-8"))
DECAY = yaml.safe_load((ROOT / "configs/capsprom_weight_decay_pilot_v2.yaml").read_text(encoding="utf-8"))


def test_pins_match():
    inputs = PILOT["inputs"]
    for name, value in inputs.items():
        if not name.endswith("_sha256"):
            continue
        path = ROOT / inputs[name.removesuffix("_sha256")]
        if not path.exists():  # outputs/ snapshots are not committed
            assert name.endswith("readout_sha256")
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == value, name


def test_same_design_as_the_weight_decay_pilot_except_the_arms():
    for key in ("datasets", "training_folds", "validation_fold", "seeds", "epoch_rule"):
        assert PILOT["design"][key] == DECAY["design"][key], key
    assert PILOT["base_configurations"] == DECAY["base_configurations"]
    arms = {k: v["stem_dropout"] for k, v in PILOT["arms"].items() if isinstance(v, dict)}
    assert arms == {"none": 0.0, "stem-0.1": 0.1, "stem-0.2": 0.2, "stem-0.3": 0.3}
    assert PILOT["design"]["planned_fits"].startswith(f"{len(arms) * 2 * 3 * 3} ")


def test_approved_with_training_and_test_closed():
    assert PILOT["contract"]["status"] == "design_approved_execution_blocked"
    assert PILOT["design"]["test_partitions_read"] is False
    gates = PILOT["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]
