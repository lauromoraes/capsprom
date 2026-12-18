"""Second-input ablation (E10) at the G3 refit v3 locks: configs/capsprom_g3_branch_ablation_b*_v1.yaml."""

from pathlib import Path

import pytest
import yaml

from capsprom import g3_final
from capsprom.modeling_pilot_k import ARM_ENGINE

ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "configs/capsprom_g3_local_final_v3.yaml"
ARMS = {"b1": "K1", "b2": "K2"}  # each arm is the pilot K engine of the same role


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("key", ARMS)
def test_the_draft_keeps_every_v3_setting_and_the_pilot_k_engine(key):
    arm, v3 = _load(ROOT / f"configs/capsprom_g3_branch_ablation_{key}_v1.yaml"), _load(V3)
    for k in ("vote_scaling", "learning_rate", "class_bias"):
        assert arm["changes_from_v1"][k].split()[0] == v3["changes_from_v1"][k].split()[0]
    for k in ("seeds", "maximum_epochs", "patience"):
        assert arm["epoch_selection"][k] == v3["epoch_selection"][k]
    for k in ("study_contract", "lock_record", "training_contract", "materialization_record"):
        assert arm["inherits"][f"{k}_sha256"] == v3["inherits"][f"{k}_sha256"]
    assert arm["inherits"]["g3_counterpart_sha256"] == g3_final.sha256_file(V3)
    assert {k: arm["branch_arm"][k] for k in ARM_ENGINE[ARMS[key]]} == ARM_ENGINE[ARMS[key]]
    assert (arm["branch_arm"]["permutation"] == "none") == (key == "b1")


@pytest.mark.parametrize("key", ARMS)
def test_the_approval_opens_no_execution_gate_while_the_driver_cannot_run_it(key):
    arm = _load(ROOT / f"configs/capsprom_g3_branch_ablation_{key}_v1.yaml")
    assert arm["contract"]["status"] == "design_approved_execution_blocked"
    assert [gate for gate, open_ in arm["execution_gates"].items() if open_] == ["owner_contract_approval"]
    assert arm["implementation_pending"] and arm["data"]["test_partitions_read"] is False
