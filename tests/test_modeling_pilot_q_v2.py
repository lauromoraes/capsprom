import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.distributed.unit import RUNNERS
from capsprom.modeling_pilot_q import load_pilot

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs" / "modeling_pilot_q_v1.yaml"
V2 = ROOT / "configs" / "modeling_pilot_q_v2.yaml"
SCIENCE = ("inputs", "arms", "architecture", "parameter_matching", "promotion", "execution_gates")
SAME_DESIGN = ("fold_job", "job", "training_rules", "hyperparameters", "datasets", "datasets_note", "arms", "seeds",
               "folds", "fits")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_v2_changes_only_the_execution_of_v1() -> None:
    v1, v2 = _load(V1), _load(V2)

    assert v2["contract"]["supersedes_sha256"] == _sha256(V1)
    for section in SCIENCE:
        assert v2[section] == v1[section], section
    for key in SAME_DESIGN:
        assert v2["design"][key] == v1["design"][key], key
    assert v2["measures"]["primary"] == v1["measures"]["primary"]
    assert v2["measures"]["pairing"] == v1["measures"]["pairing"] == "(dataset, seed)"
    assert v2["measures"]["reported"] == [*v1["measures"]["reported"], "host"]
    assert v2["contract"]["confirmatory_use_enabled"] is False
    assert v2["execution_gates"]["training_enabled"] is False


def test_execution_matches_the_policy_and_the_compute_pool() -> None:
    execution = _load(V2)["execution"]
    pool = _load(ROOT / execution["compute_pool"])
    policy = _load(ROOT / execution["policy"])

    assert _sha256(ROOT / execution["compute_pool"]) == execution["compute_pool_sha256"]
    assert _sha256(ROOT / execution["policy"]) == execution["policy_sha256"]
    assert execution["coordinator"] == pool["pool"]["coordinator"] == policy["distributed_execution"]["coordinator"]
    assert execution["affinity"] == "paired_block" and execution["lease_unit"] == "unit"
    assert execution["runner"] in RUNNERS
    for host in execution["pool"]:
        assert execution["environment_id"] in pool["hosts"][host]["environments"], host


def test_v2_loads_through_the_pilot_q_runner() -> None:
    pilot = load_pilot(V2, ROOT)

    assert pilot.sha256 == _sha256(V2)
    assert set(pilot.locks) == {d["dataset_id"] for d in _load(V2)["design"]["datasets"]}


def test_the_release_targets_v2_and_opens_nothing_else() -> None:
    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs" / "modeling_pilot_q_v2_release_v1.yaml"
    release = _load(path)
    contract = _load(V2)

    assert release["scope"]["pilot_config_sha256"] == _sha256(V2)
    assert release["scope"]["hosts"] == contract["execution"]["pool"]
    assert release["scope"]["environment_id"] == contract["execution"]["environment_id"]
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_pilot_release(path, _sha256(V2)) == _sha256(path)
    else:
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, _sha256(V2))
