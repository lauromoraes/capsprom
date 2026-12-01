import hashlib
from pathlib import Path

import yaml

from capsprom.modeling_pilot_q import ARM_MODELS, load_pilot

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs" / "modeling_pilot_s_v1.yaml"
V2 = ROOT / "configs" / "modeling_pilot_s_v2.yaml"
SAME_DESIGN = ("fold_job", "job", "training_rules", "hyperparameters", "datasets", "seeds", "folds", "host")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v2_changes_only_the_arms_of_v1() -> None:
    v1, v2 = _load(V1), _load(V2)
    digest = hashlib.sha256(V1.read_bytes()).hexdigest()

    assert v2["contract"]["supersedes_sha256"] == v2["inputs"]["precedent_sha256"] == digest
    assert {k: v for k, v in v2["inputs"].items() if not k.startswith("precedent")} == \
        {k: v for k, v in v1["inputs"].items() if not k.startswith("precedent")}
    assert v2["anchor"] == v1["anchor"]
    for key in SAME_DESIGN:
        assert v2["design"][key] == v1["design"][key], key
    for key in ("delta_mcc", "datasets_at_or_above_delta", "rule", "promoted_arm", "failed_arms"):
        assert v2["promotion"][key] == v1["promotion"][key], key
    assert v2["measures"]["primary"] == v1["measures"]["primary"]
    assert v2["arms"]["Q0"] == v1["arms"]["Q0"]
    assert v2["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                     "test_evaluation_enabled": False}


def test_v2_loads_with_the_gain_arms() -> None:
    pilot = load_pilot(V2, ROOT)

    assert pilot.arms == ("S1g", "S2g")
    assert len(pilot.arms) * 3 * 3 * 5 == pilot.config["design"]["fits"]
    for arm in pilot.arms:
        assert pilot.config["arms"][arm]["model_name"] == ARM_MODELS[arm]
    assert set(pilot.config["promotion"]["comparisons"]) == set(pilot.arms)
