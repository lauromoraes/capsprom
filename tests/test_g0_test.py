"""Test stage of the local G0 v2 contract on synthetic panels and models; no real test file is read."""

import dataclasses
import json
from importlib import metadata
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import g0_grid, g0_test
from tests.test_g3_test import _panel, _sha

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/g0_local_grid_v2.yaml"
RELEASE = ROOT / "configs/g0_local_grid_v2_test_release_v1.yaml"
DATASETS = ("d1", "d2")
SEEDS = (13, 42)


def _stage(tmp_path: Path) -> g0_test.G0TestStage:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    g0_root = tmp_path / "g0"
    environment = {name: metadata.version(name) for name in g0_test.LIBRARIES}
    panels, jobs = {}, []
    for index, dataset in enumerate(DATASETS):
        path = tmp_path / "panels" / f"{dataset}-test.csv"
        _panel(path, 40, index)
        panels[dataset] = (path, _sha(path))
        train = tmp_path / "panels" / f"{dataset}-train.csv"
        _panel(train, 60, index + 10)
        stage = g0_test.G0TestStage("c" * 64, "r" * 64, DATASETS, {}, {"jobs": []}, g0_root, {}, contract["features"], {})
        rows = g0_test.g3_test.read_panel(train, _sha(train))
        x, y = g0_test._features(stage, rows["sequence"]), np.asarray(rows["label"])
        for family, seeds in (("logistic_regression", (42,)), ("xgboost", SEEDS)):
            for seed in seeds:
                params = {"C": 1.0} if family == "logistic_regression" else {"max_depth": 2, "n_estimators": 5, "learning_rate": 0.3}
                fixed = {**contract["models"][family]["fixed"], **({"n_jobs": 1} if family == "xgboost" else {})}
                model = g0_grid.make_estimator(family, params, fixed, seed).fit(x, y)
                out = g0_root / "final" / dataset / family / f"seed-{seed}.joblib"
                out.parent.mkdir(parents=True, exist_ok=True)
                import joblib

                joblib.dump(model, out)
                jobs.append({"dataset": dataset, "family": family, "seed": seed, "status": "completed",
                             "model_sha256": _sha(out), "environment": environment})  # fmt: skip
    plan = {"contract_sha256": "c" * 64, "jobs": jobs}
    (g0_root / "final" / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return g0_test.G0TestStage(
        contract_sha256="c" * 64, release_sha256="r" * 64, datasets=DATASETS, scopes={d: "primary" for d in DATASETS},
        final_plan=plan, g0_root=g0_root, panels=panels, features=contract["features"],
        uncertainty={"confidence_level": 0.95, "bootstrap_resamples": 50, "resampling_seed": 1},
    )  # fmt: skip


def test_scoring_resumes_and_reports_both_families(tmp_path):
    stage = _stage(tmp_path)
    plan = g0_test.run_g0_test_scoring(stage, max_jobs=2)
    assert [j["status"] for j in plan["jobs"]][:3] == ["completed", "completed", "pending"]
    assert not (stage.output_dir / "test_report.json").exists()
    plan = g0_test.run_g0_test_scoring(stage)
    assert all(j["status"] == "completed" and j["attempts"] == 1 for j in plan["jobs"]) and plan["test_partitions_read"]
    report = json.loads((stage.output_dir / "test_report.json").read_text(encoding="utf-8"))
    entry = report["datasets"]["d1"]["families"]
    assert set(entry["logistic_regression"]["seeds"]) == {"42"} and "seed_median" not in entry["logistic_regression"]
    assert set(entry["xgboost"]["seeds"]) == {"13", "42"} and "mcc" in entry["xgboost"]["seed_median"]
    job = next(j for j in plan["jobs"] if (j["dataset"], j["family"]) == ("d1", "logistic_regression"))
    assert entry["logistic_regression"]["seeds"]["42"]["mcc"] == pytest.approx(job["mcc"])


def test_rule_ii_rows_are_removed_and_counted(tmp_path):
    stage = dataclasses.replace(_stage(tmp_path), rule_ii_removed=frozenset({"d1-test-r1", "d1-test-r2"}),
                                rule_ii_expected={"d1": (1, 1)})  # fmt: skip
    g0_test.run_g0_test_scoring(stage)
    report = json.loads((stage.output_dir / "test_report.json").read_text(encoding="utf-8"))
    assert report["datasets"]["d1"]["rule_ii"]["removed_rows"] == 2 and "families" in report["datasets"]["d1"]["rule_ii"]
    assert report["datasets"]["d2"]["rule_ii"] == {"removed_rows": 0, "removed_positives": 0, "removed_negatives": 0, "unchanged": True}
    wrong = dataclasses.replace(stage, rule_ii_expected={"d1": (2, 0)})
    with pytest.raises(ValueError, match=r"rule \(ii\) removes"):
        g0_test.test_report(wrong, json.loads(stage.plan_path.read_text(encoding="utf-8")))


def test_a_changed_model_or_library_stops_the_stage(tmp_path):
    stage = _stage(tmp_path)
    (stage.g0_root / "final" / "d1" / "xgboost" / "seed-13.joblib").write_bytes(b"changed")
    with pytest.raises(ValueError, match="model differs"):
        g0_test.run_g0_test_scoring(stage)
    plan = json.loads(json.dumps(stage.final_plan))
    plan["jobs"][0]["environment"]["xgboost"] = "0.0.1"
    with pytest.raises(ValueError, match="library versions"):
        g0_test.check_libraries(plan)


def test_the_release_pins_the_v2_final_fits_and_opens_only_the_test_gate(tmp_path):
    from capsprom.data.loading import sha256_file
    from capsprom.recon_global import check_release

    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    scope = release["scope"]
    assert scope["g0_contract_sha256"] == sha256_file(CONTRACT)
    assert scope["materialization_record_sha256"] == contract["inherits"]["materialization_record_sha256"]
    for key in ("materialization_record", "evaluation_protocol_execution", "rule_ii_audit_state"):
        assert scope[f"{key}_sha256"] == sha256_file(ROOT / scope[key]), key
    returned = ROOT / "outputs/remote_snapshots/g0_local_grid_v2/outputs/final/plan.json"
    if returned.exists():  # kept on the workstation only
        assert sha256_file(returned) == scope["final_fit_plan_sha256"]
    assert len(scope["datasets"]) == 36
    assert release["release"]["status"] == "authorized"
    assert [g for g, open_ in release["execution_gates"].items() if open_] == [g0_test.GATE]
    sha = sha256_file(CONTRACT)
    check_release(RELEASE, g0_test.CONTRACT_KEY, sha, g0_test.GATE)
    with pytest.raises(ValueError, match="does not open"):
        check_release(RELEASE, g0_test.CONTRACT_KEY, sha, "final_fits_enabled")
    release["execution_gates"][g0_test.GATE] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        check_release(closed, g0_test.CONTRACT_KEY, sha, g0_test.GATE)