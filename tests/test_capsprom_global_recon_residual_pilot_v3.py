import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PILOT = yaml.safe_load((ROOT / "configs/capsprom_global_recon_residual_pilot_v3.yaml").read_text(encoding="utf-8"))
V2 = yaml.safe_load((ROOT / "configs/capsprom_global_recon_residual_pilot_v2.yaml").read_text(encoding="utf-8"))
DROPOUT = yaml.safe_load((ROOT / "configs/capsprom_dropout_pilot_v1.yaml").read_text(encoding="utf-8"))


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


def test_v2_design_at_the_e15_rate():
    for key in ("datasets", "training_folds", "validation_fold", "seeds"):
        assert PILOT["design"][key] == V2["design"][key], key
    assert PILOT["base_configurations"] == DROPOUT["base_configurations"]  # the E15 rate, as b0-e15


def test_bn_branch_arms_with_f3():
    arms = PILOT["arms"]
    assert {k: (v["stem_residual_blocks"], v["stem_residual_variant"], v["patience_floor_mcc"]) for k, v in arms.items()} == {
        "bn_branch-b1-e15": (1, "bn_branch", 0.05),
        "bn_branch-b2-e15": (2, "bn_branch", 0.05),
    }
    assert PILOT["design"]["planned_fits"].startswith(f"{len(arms) * 2 * 3 * 3} ")  # 36
    assert set(PILOT["anchors"]) >= {"b0-2x", "b0-e15", "bn_branch-b1-2x", "bn_branch-b2-2x"}


def test_v2_eligibility_rule_unchanged():
    assert PILOT["readout"]["collapse_mcc"] == V2["readout"]["collapse_mcc"]
    assert "median over the six cells of its seed-mean difference at B = 2 is at least -0.01" in PILOT["readout"]["decision_rule"][1]


def test_approved_with_training_and_test_closed():
    assert PILOT["contract"]["status"] == "design_approved_execution_blocked"
    assert PILOT["design"]["test_partitions_read"] is False
    gates = PILOT["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]
