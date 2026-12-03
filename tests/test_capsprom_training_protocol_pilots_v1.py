import hashlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PATHS = {
    "weight_decay": ROOT / "configs/capsprom_weight_decay_pilot_v1.yaml",
    "onecycle": ROOT / "configs/capsprom_onecycle_pilot_v1.yaml",
}
PILOTS = {key: yaml.safe_load(path.read_text(encoding="utf-8")) for key, path in PATHS.items()}
PRECEDENT = yaml.safe_load(
    (ROOT / "configs/capsprom_global_recon_residual_pilot_v1.yaml").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("key", PILOTS)
def test_pins_match(key):
    inputs = PILOTS[key]["inputs"]
    for name, value in inputs.items():
        if not name.endswith("_sha256"):
            continue
        path = ROOT / inputs[name.removesuffix("_sha256")].split(" ")[0]
        if not path.exists():  # outputs/ snapshots are not committed
            assert name.startswith("stem_choice_readout")
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == value, name


@pytest.mark.parametrize("key", PILOTS)
def test_bases_are_the_feasibility_pilot_b0_plus_f1(key):
    pilot = PILOTS[key]
    b0 = [c for c in PRECEDENT["configurations"] if c["id"] in ("s20", "s47")]
    assert pilot["base_configurations"] == [{**c, "vote_scaling": "inverse_sqrt"} for c in b0]
    assert [d["dataset_id"] for d in pilot["design"]["datasets"]] == PRECEDENT["pilot_identities"]
    arms = [a for a, v in pilot["arms"].items() if isinstance(v, dict)]
    fits = len(arms) * 2 * 3 * len(pilot["design"]["seeds"])
    assert pilot["design"]["planned_fits"].startswith(f"{fits} ")
    assert pilot["design"]["test_partitions_read"] is False
    gates = pilot["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]


def test_arms_follow_the_proposal():
    wd = PILOTS["weight_decay"]["arms"]
    assert [v["weight_decay"] for v in wd.values() if isinstance(v, dict)] == [0.0, 1e-4, 1e-3, 1e-2]
    oc = PILOTS["onecycle"]["arms"]
    assert [k for k, v in oc.items() if isinstance(v, dict)] == ["fixed-50", "onecycle-50", "fixed-es"]
