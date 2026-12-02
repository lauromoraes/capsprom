import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import config_key, load_study
from scripts.analyze_e16_residual_screening import CONTRACT, analyze, configurations

ROOT = Path(__file__).resolve().parents[1]
E16 = load_study(ROOT / "configs/cnn_global_recon_study_v2.yaml", ROOT)
STAGE_1_CONFIGS = E16.screening_configurations(ROOT)
LEADERS = {"c05": 0.80, "c10": 0.795}  # the only configurations within 0.01 of the best


def _stage_1():
    identity = config_key({"configurations": STAGE_1_CONFIGS, "identities": list(E16.identities), "fold": 0})
    jobs = [
        {"point_id": c["id"], "dataset_id": d, "status": "completed", "best_validation_mcc": LEADERS.get(c["id"], 0.5)}
        for c in STAGE_1_CONFIGS
        for d in E16.identities
    ]
    plan = {"identity": identity, "jobs": jobs}
    data = json.dumps(plan).encode()
    return plan, data


def _completed_contract(tmp_path, stage_1_bytes, lean):
    contract = yaml.safe_load((ROOT / CONTRACT).read_text(encoding="utf-8"))
    contract["inherits"]["e16_stage_1_plan_sha256"] = hashlib.sha256(stage_1_bytes).hexdigest()
    contract["configurations"] = configurations(lean, STAGE_1_CONFIGS)
    path = tmp_path / CONTRACT.name  # the output root rule reads the file stem
    path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    return path


def _plan(contract_path, shift):
    study = load_study(contract_path, ROOT)
    configs = study.screening_configurations(ROOT)
    identity = config_key({"configurations": configs, "identities": list(study.identities), "fold": 0})
    jobs = [
        {"point_id": c["id"], "dataset_id": d, "status": "completed",
         "best_validation_mcc": LEADERS[c["id"].partition("-res")[0]] + shift[c["stem_residual_blocks"]]}
        for c in configs
        for d in study.identities
    ]  # fmt: skip
    return {"identity": identity, "jobs": jobs}


def test_the_completed_contract_refuses_a_stage_1_plan_it_does_not_pin(tmp_path):
    plan_1, data = _stage_1()
    with pytest.raises(ValueError, match="not the one the contract pins"):
        analyze({"identity": "", "jobs": []}, plan_1, data, ROOT)
    draft = yaml.safe_load((ROOT / CONTRACT).read_text(encoding="utf-8"))
    del draft["configurations"]
    path = tmp_path / CONTRACT.name
    path.write_text(yaml.safe_dump(draft, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="not completed"):
        analyze({"identity": "", "jobs": []}, plan_1, data, ROOT, path)


def test_admission_on_a_completed_contract(tmp_path):
    from scripts.analyze_e16_screening_rule_a import analyze as rule_a

    plan_1, data = _stage_1()
    lean = rule_a(plan_1, ROOT)["rule_a"]["lean_set"]
    assert sorted(lean) == sorted(LEADERS)
    path = _completed_contract(tmp_path, data, lean)
    report = analyze(_plan(path, {0: 0.0, 1: -0.005, 2: -0.02}), plan_1, data, ROOT, path)
    assert report["rule_a_lean_set"] == lean
    assert report["controls"]["identical"] == 60
    assert report["blocks"][1]["joins"] and not report["blocks"][2]["joins"]
    assert report["frozen_residual_values"] == [0, 1]
    assert report["proposed_frozen_space"]["stem_residual_blocks"] == [0, 1]
    for member in lean:
        counts = report["parameters"][member]
        filters = next(c for c in STAGE_1_CONFIGS if c["id"] == member)["layers"][0][0]
        assert counts[2] - counts[0] == 2 * (6 * filters**2 + 2 * filters)


def test_wrong_configurations_or_plans_are_refused(tmp_path):
    plan_1, data = _stage_1()
    path = _completed_contract(tmp_path, data, ["c05"])  # not the lean set
    with pytest.raises(ValueError, match="lean set"):
        analyze({"identity": "", "jobs": []}, plan_1, data, ROOT, path)
    with pytest.raises(ValueError, match="pins"):
        analyze({"identity": "", "jobs": []}, plan_1, data + b" ", ROOT, path)
