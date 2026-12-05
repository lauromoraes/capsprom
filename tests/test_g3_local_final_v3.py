"""The G3 refit contract v3 draft (R-593, R-635): pins, what it keeps from v2, and its closed gates."""

from pathlib import Path

import pytest
import yaml

from capsprom import g3_final

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "configs/capsprom_g3_local_final_v2.yaml"
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
READOUT = ROOT / "outputs/remote_snapshots/capsprom_symmetry_pilot_v1/readout.json"
pytestmark = pytest.mark.skipif(
    not READOUT.exists(),
    reason="the pinned pilot readouts are returned snapshots, kept on the workstation",
)


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_stage_loads_with_every_pin_and_the_v2_seeds():
    stage = g3_final.load_final_stage(V3, ROOT, check_ledgers=False)
    assert {"predecessor", "symmetry_choice", "symmetry_choice_readout"} <= set(
        stage.contract["inherits"]
    )
    assert stage.output_root == ROOT / "outputs/capsprom_g3_local_final_v3"
    assert stage.seeds == g3_final.load_final_stage(V2, ROOT, check_ledgers=False).seeds


def test_v3_keeps_everything_of_v2_but_the_class_bias():
    v2, v3 = _load(V2), _load(V3)
    assert v3["inherits"]["predecessor_sha256"] == g3_final.sha256_file(V2)
    assert {k: v for k, v in v3["inherits"].items() if not k.startswith(("predecessor", "symmetry_choice"))} == {
        k: v for k, v in v2["inherits"].items() if not k.startswith("predecessor")}  # fmt: skip
    changes = dict(v3["changes_from_v1"])
    assert changes.pop("class_bias").split()[0] == "learned"
    assert {k: changes[k] for k in ("vote_scaling", "learning_rate")} == {
        k: v2["changes_from_v1"][k] for k in ("vote_scaling", "learning_rate")}  # fmt: skip
    assert v3["data"] == v2["data"] and v3["locks"]["source"] == v2["locks"]["source"]
    for key in ("seeds", "maximum_epochs", "patience", "rule"):
        assert v3["epoch_selection"][key] == v2["epoch_selection"][key], key
    assert (v3["plan"]["inner_fits"], v3["plan"]["final_fits"]) == (
        v2["plan"]["inner_fits"],
        v2["plan"]["final_fits"],
    )


def test_the_symmetry_pilot_proposed_the_adopted_arm():
    import json

    assert ROOT / _load(V3)["inherits"]["symmetry_choice_readout"] == READOUT
    readout = json.loads(READOUT.read_text(encoding="utf-8"))
    assert readout["proposed"] == "SB2"


def test_only_the_approval_gate_is_open():
    contract = _load(V3)
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert [gate for gate, open_ in contract["execution_gates"].items() if open_] == [
        "owner_contract_approval"
    ]
    with pytest.raises(ValueError):
        g3_final.load_final_stage(V3, ROOT, check_ledgers=False).gate(
            "epoch_selection_enabled", None
        )
