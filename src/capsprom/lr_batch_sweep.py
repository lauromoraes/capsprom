"""Exploratory learning-rate by batch-size sweep of the CapsProm reference (R-231).

A 4 x 4 grid of learning rate and batch size on the CapsProm reference configuration, the
three datasets of pilot P, seeds 42 to 44, and the five inherited inner folds: each job
trains on four folds and selects its epoch on the fifth. Test rows are skipped while the
records file is read and are never kept, scored, or written. The plan is rewritten
atomically after each job, and completed jobs are never rerun.

The reference cell (learning rate 0.0001, batch size 64) equals arm A0 of pilot P. Its
jobs are imported from the pilot P outputs when the pilot job's stored training contract
equals the sweep job's contract except for the checkpoint and state paths; otherwise they
are trained here.
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS, check_pilot_release, model_configuration, read_training_rows, training_config
from .modeling_pilot import unit_key as pilot_unit_key
from .neural_training import NeuralTrainingConfig, _serializable_contract, run_training_with_validation
from .state import write_json_atomic

PATH_FIELDS = ("checkpoint_path", "state_path")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def cell_name(learning_rate: float, batch_size: int) -> str:
    return f"lr{learning_rate:g}-b{batch_size}"


def unit_key(dataset_id: str, learning_rate: float, batch_size: int, seed: int) -> str:
    return f"{dataset_id}--{cell_name(learning_rate, batch_size)}--s{seed}"


def cell_config(config: Mapping[str, Any], root: Path, learning_rate: float, batch_size: int, seed: int,
                job_dir: Path, device: str) -> NeuralTrainingConfig:
    """The reference CapsProm with only the learning rate and the batch size replaced."""

    dataset_id = config["design"]["datasets"][0]["dataset_id"]  # the reference does not depend on it
    settings = model_configuration(config, root, "capsprom", dataset_id)
    settings.update({"learning_rate": float(learning_rate), "batch_size": int(batch_size)})
    return training_config(settings, seed, job_dir, device)


def job_contract(job: NeuralTrainingConfig, records_sha256: str, fold: int) -> dict[str, Any]:
    """The contract the engine stores for one validation job, without its paths."""

    contract = _serializable_contract(job)
    contract["selection_manifest_sha256"] = records_sha256
    contract["validation_fold"] = fold
    for field in PATH_FIELDS:
        contract.pop(field)
    return contract


def is_reference_cell(config: Mapping[str, Any], learning_rate: float, batch_size: int) -> bool:
    reference = config["reuse"]["cell"]
    return float(reference["learning_rate"]) == float(learning_rate) and int(reference["batch_size"]) == int(batch_size)


def pilot_import(config: Mapping[str, Any], root: Path, pilot_output: Path, dataset_id: str, seed: int, fold: int,
                 expected: Mapping[str, Any]) -> dict[str, Any] | None:
    """The pilot P A0 job of the same dataset, seed, and fold, if it is the same job.

    Returns None, so the job is trained here, unless the pilot plan pins the pinned pilot
    config, the pilot job is completed, its state stores the same contract (paths aside), and
    the state's best epoch and MCC equal the pilot plan's.
    """

    reuse = config["reuse"]
    plan_path = pilot_output / "plan_state.json"
    if not plan_path.is_file():
        return None
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("config_sha256") != reuse["pilot_config_sha256"]:
        return None
    key = pilot_unit_key(dataset_id, reuse["pilot_arm"], seed)
    unit = next((u for u in plan["units"] if u["key"] == key), None)
    if unit is None:
        return None
    job = unit["jobs"].get(f"fold{fold}", {})
    state_path = pilot_output / "units" / key / f"fold{fold}" / "state.json"
    if job.get("status") != "completed" or not state_path.is_file():
        return None
    state = json.loads(state_path.read_text(encoding="utf-8"))
    contract = dict(state.get("contract", {}))
    for field in PATH_FIELDS:
        contract.pop(field, None)
    # Compare as stored: JSON turns tuples into lists.
    if json.dumps(contract, sort_keys=True) != json.dumps(dict(expected), sort_keys=True):
        return None
    if int(state["best_epoch"]) != int(job["best_epoch"]) or \
            float(state["best_validation_mcc"]) != float(job["best_validation_mcc"]):
        return None
    return {"status": "completed", "source": "imported_from_pilot_p", "best_epoch": int(job["best_epoch"]),
            "best_validation_mcc": float(job["best_validation_mcc"]),
            "epochs_completed": int(job["epochs_completed"]), "training_seconds": None,
            "pilot_unit": key, "pilot_state_sha256": sha256_file(state_path)}


def prepare_plan(config_path: Path, root: Path, output_dir: Path) -> dict[str, Any]:
    """Pin the config and each dataset's records file in a new plan."""

    config = _load(config_path)
    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a sweep plan is never rebuilt")
    datasets = []
    for entry in config["design"]["datasets"]:
        build = _load(root / entry["build"])
        records = root / build["output_root"] / entry["dataset_id"] / "records.csv"
        datasets.append({"dataset_id": entry["dataset_id"], "records_path": records.relative_to(root).as_posix(),
                         "records_sha256": sha256_file(records)})
    grid = config["design"]["grid"]
    units = [
        {"key": unit_key(d["dataset_id"], lr, batch, seed), "dataset_id": d["dataset_id"],
         "learning_rate": float(lr), "batch_size": int(batch), "seed": int(seed),
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for lr in grid["learning_rates"] for batch in grid["batch_sizes"]
        for seed in config["design"]["seeds"]
    ]
    plan = {"config_sha256": sha256_file(config_path), "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run_unit(config_path: Path, root: Path, output_dir: Path, key: str, *, release_path: Path | None = None,
             pilot_output: Path | None = None) -> dict[str, Any]:
    """Run, or import for the reference cell, the pending fold jobs of one unit."""

    config = _load(config_path)
    config_sha256 = sha256_file(config_path)
    if config["execution_gates"].get("training_enabled") is not True:
        if release_path is None:
            raise ValueError("sweep training is blocked by the sweep config")
        check_pilot_release(release_path, config_sha256)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != config_sha256:
        raise ValueError("sweep plan and config hashes differ")
    unit = next(item for item in plan["units"] if item["key"] == key)
    dataset = next(item for item in plan["datasets"] if item["dataset_id"] == unit["dataset_id"])
    records = root / dataset["records_path"]
    if sha256_file(records) != dataset["records_sha256"]:
        raise ValueError("records file hash changed")
    rows = read_training_rows(records)
    seed, device = int(unit["seed"]), str(config["design"]["host"]["device"])
    lr, batch = float(unit["learning_rate"]), int(unit["batch_size"])
    pilot_output = pilot_output or root / config["reuse"]["pilot_output"]
    for fold in FOLDS:
        name = f"fold{fold}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        job = cell_config(config, root, lr, batch, seed, output_dir / "units" / key / name, device)
        if is_reference_cell(config, lr, batch):
            imported = pilot_import(config, root, pilot_output, unit["dataset_id"], seed, fold,
                                    job_contract(job, dataset["records_sha256"], fold))
            if imported is not None:
                unit["jobs"][name].update(imported)
                write_json_atomic(plan_path, plan)
                continue
        train = [row for row in rows if row.fold != fold]
        valid = [row for row in rows if row.fold == fold]
        started = time.perf_counter()
        result = run_training_with_validation(
            [r.sequence for r in train], [r.label for r in train],
            [r.sequence for r in valid], [r.label for r in valid],
            job, dataset["records_sha256"], fold,
        )
        unit["jobs"][name].update({"status": "completed", "source": "trained", "best_epoch": result.best_epoch,
                                   "best_validation_mcc": result.best_validation_mcc,
                                   "epochs_completed": result.epochs_completed,
                                   "training_seconds": round(time.perf_counter() - started, 3)})
        write_json_atomic(plan_path, plan)
    return unit


def run_queue(config_path: Path, root: Path, output_dir: Path, *, release_path: Path | None = None,
              pilot_output: Path | None = None, limit: int | None = None) -> list[str]:
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    order = {d["dataset_id"]: i for i, d in enumerate(plan["datasets"])}
    pending = [u["key"] for u in sorted(plan["units"], key=lambda u: order[u["dataset_id"]])
               if any(job["status"] != "completed" for job in u["jobs"].values())]
    for key in pending[:limit]:
        run_unit(config_path, root, output_dir, key, release_path=release_path, pilot_output=pilot_output)
    return pending[:limit]


def summarize(plan: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    """Descriptive table per (dataset, cell): no rule, no selection (R-231)."""

    ceiling = int(config["design"]["maximum_epochs"])
    cells: dict[tuple[str, float, int], list[Mapping[str, Any]]] = {}
    for unit in plan["units"]:
        cells.setdefault((unit["dataset_id"], float(unit["learning_rate"]), int(unit["batch_size"])), []).append(unit)
    table = []
    for (dataset, lr, batch), units in sorted(cells.items()):
        seed_scores, jobs = [], []
        for unit in sorted(units, key=lambda u: u["seed"]):
            done = [j for j in unit["jobs"].values() if j["status"] == "completed"]
            jobs.extend(done)
            if len(done) == len(FOLDS):
                seed_scores.append(statistics.fmean(float(j["best_validation_mcc"]) for j in done))
        times = [float(j["training_seconds"]) for j in jobs if j.get("training_seconds") is not None]
        table.append({
            "dataset_id": dataset, "learning_rate": lr, "batch_size": batch,
            "seeds_complete": len(seed_scores), "seed_mean_mcc": seed_scores,
            "median_mcc": statistics.median(seed_scores) if seed_scores else None,
            "seed_sd_mcc": statistics.stdev(seed_scores) if len(seed_scores) > 1 else None,
            "collapsed_folds": sum(float(j["best_validation_mcc"]) == 0.0 for j in jobs),
            "ceiling_folds": sum(int(j["best_epoch"]) == ceiling for j in jobs),
            "median_best_epoch": statistics.median(int(j["best_epoch"]) for j in jobs) if jobs else None,
            "median_training_seconds": statistics.median(times) if times else None,
            "imported_folds": sum(j.get("source") == "imported_from_pilot_p" for j in jobs),
            "folds_complete": len(jobs),
        })
    return {"cells": table, "scores_reported_as_performance": False}
