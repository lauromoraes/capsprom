"""G0 grid runner on synthetic training files only; no real dataset or test file is read."""

import csv
import dataclasses
import hashlib
import random
from pathlib import Path

import pytest
import yaml

from capsprom import g0_grid
from scripts import run_g0_grid

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/g0_local_grid_v1.yaml"
FEATURES = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))["features"]
FIXED = {"logistic_regression": {"solver": "liblinear", "max_iter": 500, "class_weight": "balanced"},
         "xgboost": {"subsample": 0.9, "colsample_bytree": 0.9, "tree_method": "hist", "n_jobs": 1}}  # fmt: skip


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dataset(root: Path, name: str, rows: int, seed: int) -> dict[str, str]:
    rng = random.Random(seed)
    folder = root / "data" / name
    folder.mkdir(parents=True)
    train, folds = folder / f"{name}-p-x-train.csv", folder / f"{name}.folds.csv"
    with train.open("w", newline="") as t, folds.open("w", newline="") as f:
        tw, fw = csv.writer(t), csv.writer(f)
        tw.writerow(["record_id", "sequence", "label", "group", "negative_family"])
        fw.writerow(["row_id", "label", "fold"])
        for i in range(rows):
            label = i % 2
            core = "".join(rng.choice("AT" if label else "GC") for _ in range(20))
            sequence = "".join(rng.choice("ACGT") for _ in range(30)) + core + "".join(rng.choice("ACGT") for _ in range(31))
            tw.writerow([f"{name}-{i}", sequence, label, i // 2, "positive" if label else "source"])
            fw.writerow([f"row-{i + 1:09d}", label, (i // 2) % 5])
    return {"train_path": train.relative_to(root).as_posix(), "train_sha256": _sha(train),
            "fold_manifest": folds.relative_to(root).as_posix(), "fold_manifest_sha256": _sha(folds)}  # fmt: skip


def _grid(tmp_path: Path, tracking_uri: str | None = None) -> g0_grid.G0Grid:
    models = {"logistic_regression": {"grid": {"C": [1, 0.1]}},
              "xgboost": {"grid": {"max_depth": [2], "n_estimators": [10, 20], "learning_rate": [0.1]}}}  # fmt: skip
    return g0_grid.G0Grid(
        contract_sha256="c" * 64,
        datasets={"d1": _dataset(tmp_path, "d1", 60, 1), "d2": _dataset(tmp_path, "d2", 50, 2)},
        scopes={"d1": "primary", "d2": "sensitivity"},
        configs=tuple(g0_grid.grid_configurations(models)), fixed=FIXED, features=FEATURES,
        run_seeds=(13, 42, 71), output_root=tmp_path / "out", root=tmp_path, tracking_uri=tracking_uri,
    )  # fmt: skip


def test_the_contract_grid_order_and_size():
    models = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))["models"]
    configs = g0_grid.grid_configurations(models)
    assert len(configs) == 16 and [c.family for c in configs].count("logistic_regression") == 4
    assert configs[0].params == {"C": 0.01} and configs[4].params == {"max_depth": 3, "n_estimators": 300, "learning_rate": 0.05}
    assert configs[-1].params == {"max_depth": 6, "n_estimators": 600, "learning_rate": 0.1}


def test_logistic_regression_is_standardized_inside_each_fit():
    estimator = g0_grid.make_estimator("logistic_regression", {"C": 1}, FIXED["logistic_regression"], 7)
    assert [name for name, _ in estimator.steps] == ["standardscaler", "logisticregression"]
    assert estimator[-1].random_state == 7
    assert g0_grid.decide([0.5, 0.51, 0.2]).tolist() == [0, 1, 0]


def test_family_lock_prefers_the_cheapest_within_tolerance():
    configs = {c.key: c for c in g0_grid.grid_configurations(
        {"logistic_regression": {"grid": {"C": [0.01, 1]}},
         "xgboost": {"grid": {"max_depth": [3, 6], "n_estimators": [300], "learning_rate": [0.05, 0.1]}}})}  # fmt: skip
    keys = list(configs)
    lr = [{"config": keys[0], "params": {}, "criterion": 0.700}, {"config": keys[1], "params": {}, "criterion": 0.704}]
    assert g0_grid.family_lock(lr, configs)["config"] == keys[0]
    xgb = [{"config": k, "params": {}, "criterion": v} for k, v in zip(keys[2:], [0.80, 0.81, 0.82, 0.85])]
    assert g0_grid.family_lock(xgb, configs)["config"] == keys[5]  # alone at the top
    xgb[2]["criterion"] = 0.848  # depth 6 rate 0.05 ties depth 6 rate 0.1: the higher rate wins
    assert g0_grid.family_lock(xgb, configs)["config"] == keys[5]
    xgb[0]["criterion"] = 0.846  # depth 3 ties too: fewer trees x depth wins
    assert g0_grid.family_lock(xgb, configs)["config"] == keys[2]


def test_grid_resumes_locks_and_final_fits(tmp_path):
    grid = _grid(tmp_path)
    ledger = g0_grid.run_grid(grid, max_fits=7)
    assert ledger["fits_completed"] == 7 and ledger["trials"][0]["status"] == "completed"
    assert ledger["trials"][1]["folds"].keys() == {"0", "1"}
    with pytest.raises(ValueError, match="not complete"):
        g0_grid.run_final_fits(grid)
    ledger = g0_grid.run_grid(dataclasses.replace(grid, _cache={}))
    assert ledger["fits_completed"] == 2 * 4 * 5 and ledger["test_partitions_read"] is False
    fold = ledger["trials"][2]["folds"]["0"]
    assert fold["threads"] == 1 and fold["wall_seconds"] >= 0 and fold["cpu_seconds"] >= 0
    report = g0_grid.report(grid)
    assert report["locks"]["d2"]["analysis_scope"] == "sensitivity" and report["locks"]["d1"]["fits"] == 20
    assert report["locks"]["d1"]["best_member"] in g0_grid.FAMILIES
    plan = g0_grid.run_final_fits(grid, max_fits=2)
    assert sum(j["status"] == "completed" for j in plan["jobs"]) == 2
    plan = g0_grid.run_final_fits(grid)
    assert len(plan["jobs"]) == 2 * (1 + 3) and all(j["model_sha256"] for j in plan["jobs"])
    assert {j["seed"] for j in plan["jobs"] if j["family"] == "logistic_regression"} == {42}
    assert (grid.output_root / "final/d1/xgboost/seed-71.joblib").exists()


def test_changed_inputs_stop_the_run(tmp_path):
    grid = _grid(tmp_path)
    train = tmp_path / grid.datasets["d1"]["train_path"]
    train.write_text(train.read_text() + train.read_text().splitlines()[1] + "\n")
    with pytest.raises(ValueError, match="training file of d1"):
        g0_grid.run_grid(grid)
    other = _grid(tmp_path / "b")
    g0_grid.run_grid(other, max_fits=1)
    moved = dataclasses.replace(other, contract_sha256="d" * 64)
    with pytest.raises(ValueError, match="another G0 contract"):
        g0_grid.run_grid(moved)


def test_mlflow_records_trials_and_final_fits(tmp_path):
    from mlflow import MlflowClient

    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    grid = _grid(tmp_path, uri)
    grid = dataclasses.replace(grid, datasets={"d1": grid.datasets["d1"]}, run_seeds=(13,))
    g0_grid.run_grid(grid)
    g0_grid.run_final_fits(grid)
    client = MlflowClient(tracking_uri=uri)
    runs = client.search_runs([client.get_experiment_by_name("g0-local-grid-v1").experiment_id])
    roles = sorted(r.data.tags["capsprom.run_role"] for r in runs)
    assert roles == ["final_fit"] * 2 + ["grid_trial"] * 4
    assert all("inner_mcc_mean" in r.data.metrics for r in runs if r.data.tags["capsprom.run_role"] == "grid_trial")


def test_the_real_contract_refuses_without_a_release(tmp_path):
    with pytest.raises(ValueError, match="no release was given"):
        run_g0_grid.main(["grid", "--output-root", str(tmp_path)])
    with pytest.raises(ValueError, match="no release was given"):
        run_g0_grid.main(["final", "--output-root", str(tmp_path)])
    release = tmp_path / "release.yaml"
    release.write_text(yaml.safe_dump({"scope": {"g0_contract_sha256": _sha(CONTRACT)},
                                       "execution_gates": {"prokaryotic_grid_enabled": True, "final_fits_enabled": True}}))  # fmt: skip
    with pytest.raises(ValueError, match="opens another gate"):
        run_g0_grid.main(["grid", "--release", str(release), "--output-root", str(tmp_path)])
