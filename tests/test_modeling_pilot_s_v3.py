import hashlib
from pathlib import Path

import yaml

from capsprom.modeling_pilot_q import ARM_MODELS, load_pilot

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "configs" / "modeling_pilot_s_v2.yaml"
V3 = ROOT / "configs" / "modeling_pilot_s_v3.yaml"
SAME_DESIGN = ("fold_job", "job", "training_rules", "hyperparameters", "datasets", "seeds", "folds", "host")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v3_changes_only_the_arms_of_v2() -> None:
    v2, v3 = _load(V2), _load(V3)

    assert v3["inputs"]["precedent_sha256"] == hashlib.sha256(V2.read_bytes()).hexdigest()
    assert {k: v for k, v in v3["inputs"].items() if not k.startswith("precedent")} == \
        {k: v for k, v in v2["inputs"].items() if not k.startswith("precedent")}
    assert v3["anchor"] == v2["anchor"]
    for key in SAME_DESIGN:
        assert v3["design"][key] == v2["design"][key], key
    for key in ("delta_mcc", "datasets_at_or_above_delta", "rule", "promoted_arm", "failed_arms"):
        assert v3["promotion"][key] == v2["promotion"][key], key
    assert v3["measures"]["primary"] == v2["measures"]["primary"]
    assert v3["arms"]["Q0"] == v2["arms"]["Q0"]
    assert v3["parameter_matching"]["tolerance"] == v2["parameter_matching"]["tolerance"]
    assert v3["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                     "test_evaluation_enabled": False}


def test_v3_loads_with_the_cosine_arm() -> None:
    pilot = load_pilot(V3, ROOT)

    assert pilot.arms == ("S2c",)
    assert len(pilot.arms) * 3 * 3 * 5 == pilot.config["design"]["fits"]
    assert pilot.config["arms"]["S2c"]["model_name"] == ARM_MODELS["S2c"] == "capsprom_effcaps_pool_cos"
    assert set(pilot.config["promotion"]["comparisons"]) == {"S2c"}
    counts_v2 = _load(V2)["parameter_matching"]["counts"]
    for dataset, counts in pilot.config["parameter_matching"]["counts"].items():
        assert counts["S2c"] == counts_v2[dataset]["S2g"] + 2, dataset
