import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.modeling_pilot import decide
from capsprom.modeling_pilot_q import ARM_MODELS, FOLDS, load_pilot, unit_key, with_anchor

ROOT = Path(__file__).resolve().parents[1]
S1 = ROOT / "configs" / "modeling_pilot_s_v1.yaml"
Q2 = ROOT / "configs" / "modeling_pilot_q_v2.yaml"
SAME_DESIGN = ("fold_job", "job", "training_rules", "hyperparameters", "datasets", "seeds", "folds")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pilot():
    return load_pilot(S1, ROOT)


def test_pilot_s_shares_the_science_of_pilot_q_v2_except_the_arms(pilot) -> None:
    s, q = _load(S1), _load(Q2)
    assert s["inputs"]["precedent_sha256"] == hashlib.sha256(Q2.read_bytes()).hexdigest()
    assert {k: v for k, v in s["inputs"].items() if not k.startswith("precedent")} == \
        {k: v for k, v in q["inputs"].items() if not k.startswith("precedent")}
    for key in SAME_DESIGN:
        assert s["design"][key] == q["design"][key], key
    assert {k: s["promotion"][k] for k in ("delta_mcc", "datasets_at_or_above_delta", "rule")} == \
        {k: q["promotion"][k] for k in ("delta_mcc", "datasets_at_or_above_delta", "rule")}
    assert s["measures"]["primary"] == q["measures"]["primary"] and s["measures"]["pairing"] == q["measures"]["pairing"]
    assert s["arms"]["Q0"]["model_name"] == q["arms"]["Q0"]["model_name"]
    assert pilot.arms == ("S1", "S2", "S2L") and len(pilot.arms) * 3 * 3 * 5 == s["design"]["fits"]
    assert s["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                    "test_evaluation_enabled": False}


def test_each_arm_names_its_registered_model(pilot) -> None:
    for arm in pilot.arms:
        assert pilot.config["arms"][arm]["model_name"] == ARM_MODELS[arm]


def _plan(pilot, arms, seeds=(42, 43, 44), mcc=0.5):
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": {"train_sha256": d}} for d in pilot.locks]
    units = [{"key": unit_key(d["dataset_id"], arm, s), "dataset_id": d["dataset_id"], "arm": arm, "seed": s,
              "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": mcc} for k in FOLDS}}
             for d in datasets for arm in arms for s in seeds]
    return {"config_sha256": "x", "datasets": datasets, "units": units}


def _anchored(pilot, tmp_path, anchor_plan):
    path = tmp_path / "anchor.json"
    path.write_text(json.dumps(anchor_plan))
    config = {**pilot.config, "anchor": {**pilot.config["anchor"], "plan_state": path.name,
                                         "plan_state_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}}
    return type(pilot)(pilot.path, pilot.sha256, config, pilot.locks, pilot.output_root)


def test_with_anchor_adds_q0_and_decide_reads_it(pilot, tmp_path) -> None:
    anchor = _plan(pilot, ("Q0", "Q1"), mcc=0.5)
    plan = _plan(pilot, pilot.arms, mcc=0.52)
    merged = with_anchor(plan, _anchored(pilot, tmp_path, anchor), tmp_path)
    assert sum(u["arm"] == "Q0" for u in merged["units"]) == 9
    assert not any(u["arm"] == "Q1" for u in merged["units"])
    assert decide(merged, pilot.config)["promoted"] == {"S1": True, "S2": True, "S2L": True}


def test_with_anchor_refuses_a_changed_or_incomplete_anchor(pilot, tmp_path) -> None:
    plan = _plan(pilot, pilot.arms)
    tampered = _anchored(pilot, tmp_path, _plan(pilot, ("Q0",)))
    (tmp_path / "anchor.json").write_text(json.dumps(_plan(pilot, ("Q0",), mcc=0.9)))
    with pytest.raises(ValueError, match="hash"):
        with_anchor(plan, tampered, tmp_path)
    other = _plan(pilot, ("Q0",))
    other["datasets"][0]["files"] = {"train_sha256": "changed"}
    with pytest.raises(ValueError, match="training files"):
        with_anchor(plan, _anchored(pilot, tmp_path, other), tmp_path)
    short = _plan(pilot, ("Q0",), seeds=(42, 43))
    with pytest.raises(ValueError, match="lacks"):
        with_anchor(plan, _anchored(pilot, tmp_path, short), tmp_path)


def test_the_release_targets_pilot_s_and_opens_nothing_else() -> None:
    from capsprom.final_fit_pilot import check_pilot_release

    path = ROOT / "configs" / "modeling_pilot_s_v1_release_v1.yaml"
    release = _load(path)
    digest = hashlib.sha256(S1.read_bytes()).hexdigest()
    pool = _load(ROOT / "configs" / "compute_pool_v1.yaml")

    assert release["scope"]["pilot_config_sha256"] == digest
    assert release["anchor_equivalence"]["anchor_plan_sha256"] == _load(S1)["anchor"]["plan_state_sha256"]
    for host in release["scope"]["hosts"]:
        assert release["scope"]["environment_id"] in pool["hosts"][host]["environments"], host
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_pilot_release(path, digest) == hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, digest)
