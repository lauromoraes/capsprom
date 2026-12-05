import hashlib
from pathlib import Path

import yaml

from capsprom.models.residual import STEM_RESIDUAL_VARIANTS

ROOT = Path(__file__).resolve().parents[1]
PILOT = yaml.safe_load((ROOT / "configs/capsprom_global_recon_residual_pilot_v2.yaml").read_text(encoding="utf-8"))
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


def test_dropout_pilot_design_with_doubled_rates():
    for key in ("datasets", "training_folds", "validation_fold", "seeds", "epoch_rule"):
        assert PILOT["design"][key] == DROPOUT["design"][key], key
    for ours, theirs in zip(PILOT["base_configurations"], DROPOUT["base_configurations"], strict=True):
        assert ours["learning_rate"] == round(2 * theirs["learning_rate"], 10)  # R-541
        assert {**ours, "learning_rate": 0} == {**theirs, "learning_rate": 0}


def test_arms_cover_every_variant_at_one_and_two_blocks():
    arms = {k: v for k, v in PILOT["arms"].items() if isinstance(v, dict) and "stem_residual_blocks" in v}
    expected = {"b0": (0, "post_add")} | {
        f"{variant}-b{b}": (b, variant) for variant in STEM_RESIDUAL_VARIANTS for b in (1, 2)
    }
    assert {k: (v["stem_residual_blocks"], v["stem_residual_variant"]) for k, v in arms.items()} == expected
    assert PILOT["design"]["planned_fits"].startswith(f"{len(arms) * 2 * 3 * 3} ")  # 198


def test_draft_with_every_gate_closed():
    assert PILOT["contract"]["status"] == "draft"
    assert PILOT["design"]["test_partitions_read"] is False
    assert not any(PILOT["execution_gates"].values())
