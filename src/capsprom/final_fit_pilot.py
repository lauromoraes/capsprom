"""Exploratory pilot of the final-fit rule (specs/final_fit_strategy_pilot.md, R-174 to R-176).

Strategies, built from the same inner-fold jobs and scored on a pilot block of train(D):
  A  refit on the pilot training rows for the lower-median fold best epoch;
  B  fit early-stopped on a grouped, label-stratified holdout of fraction h;
  C  mean positive score of the best checkpoints of the inner-fold jobs.

The rotation k uses inner fold k of the grouped build as the pilot block and the other
four folds for 4-fold selection. Test rows are skipped while the records file is read and
are never kept, scored, or written. The plan is rewritten atomically after each job, and
completed jobs are never rerun.
"""

from __future__ import annotations

import csv
import json
import random
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import yaml
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, matthews_corrcoef

from .data.loading import sha256_file
from .neural_training import (
    NeuralTrainingConfig,
    predict_capsprom_checkpoint,
    predict_cnnprom_checkpoint,
    run_fixed_epoch_training,
    run_training_with_validation,
)
from .state import write_json_atomic

FOLDS = (0, 1, 2, 3, 4)
CNNPROM_LAYERS = {
    "cnnprom_table2_ecoli": [[100, 7, 0], [150, 21, 12]],
    "cnnprom_table2_bacillus": [[100, 15, 2], [250, 17, 2]],
    "cnnprom_usual": [[200, 21, 2]],
}


@dataclass(frozen=True)
class PilotRow:
    record_id: str
    sequence: str
    label: int
    group: str
    fold: int


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def read_training_rows(path: Path) -> list[PilotRow]:
    """Return the train:k rows of a grouped-build records file; test rows are dropped unread."""

    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            partition = row["partition"]
            if partition == "test":
                continue
            if not partition.startswith("train:"):
                raise ValueError(f"unknown partition {partition!r} in {path}")
            fold = int(partition.split(":", 1)[1])
            label = int(row["label"])
            if fold not in FOLDS or label not in (0, 1):
                raise ValueError(f"bad fold or label in {path}")
            rows.append(PilotRow(row["record_id"], row["sequence"].upper(), label, row["group"], fold))
    if {row.fold for row in rows} != set(FOLDS):
        raise ValueError(f"{path} does not hold the five inner folds")
    return rows


def grouped_holdout(rows: Sequence[PilotRow], fraction: float, seed: int) -> set[str]:
    """Pick whole homology groups, per majority label, until each label reaches `fraction`."""

    if not 0.0 < fraction < 1.0:
        raise ValueError("holdout fraction must be in (0, 1)")
    members: dict[str, list[PilotRow]] = {}
    for row in rows:
        members.setdefault(row.group, []).append(row)
    by_label: dict[int, list[str]] = {0: [], 1: []}
    for group in sorted(members):
        labels = [row.label for row in members[group]]
        by_label[int(sum(labels) * 2 > len(labels))].append(group)
    rng = random.Random(seed)
    chosen: set[str] = set()
    for label, groups in by_label.items():
        target = fraction * sum(row.label == label for row in rows)
        rng.shuffle(groups)
        taken = 0
        for group in groups:
            if taken >= target:
                break
            chosen.add(group)
            taken += sum(row.label == label for row in members[group])
    held = {row.record_id for row in rows if row.group in chosen}
    if not held or len(held) == len(rows):
        raise ValueError("grouped holdout is empty or takes every row")
    return held


def model_configuration(config: Mapping[str, Any], root: Path, model: str, dataset_id: str) -> dict[str, Any]:
    """Return the model and training settings of one (model, dataset) pair."""

    models = config["design"]["models"]
    rules = _load(root / config["inputs"]["training_contract"])["training"]["established"]
    common = {"maximum_epochs": rules["maximum_epochs"], "patience": rules["patience"]}
    if model == "capsprom":
        reference = root / models["capsprom"]["configuration"]
        if sha256_file(reference) != models["capsprom"]["sha256"]:
            raise ValueError("CapsProm reference configuration hash changed")
        raw = _load(reference)
        training = raw["training"]
        return {
            "label": "capsprom_reference",
            "model_name": "capsprom_basic",
            "architecture": dict(raw["model"]["architecture"]),
            "batch_size": int(training["batch_size"]),
            "learning_rate": float(training["learning_rate"]),
            "learning_rate_schedule": str(training["learning_rate_schedule"]),
            "reconstruction_weight": float(training["reconstruction_weight"]),
            **common,
        }
    if model == "cnnprom":
        g1 = rules["g1_cnnprom"]
        if dataset_id == "cnnprom-prokaryotic-Ecoli":
            label = "cnnprom_table2_ecoli"
        elif dataset_id == "cnnprom-prokaryotic-Bacillus":
            label = "cnnprom_table2_bacillus"
        else:
            label = "cnnprom_usual"
        return {
            "label": label,
            "model_name": "cnnprom_layered",
            "architecture": {"layers": CNNPROM_LAYERS[label]},
            "batch_size": int(g1["batch_size"]),
            "learning_rate": float(g1["learning_rate"]),
            "learning_rate_schedule": str(g1["learning_rate_schedule"]),
            "reconstruction_weight": 0.0,
            **common,
        }
    raise ValueError(f"unknown pilot model {model!r}")


def training_config(settings: Mapping[str, Any], seed: int, job_dir: Path, device: str) -> NeuralTrainingConfig:
    from .canonical_neural import _canonical_training_config

    raw = {
        "model": {
            "name": settings["model_name"],
            "input": {"sequence_length": 81, "channels": 4},
            "architecture": settings["architecture"],
        },
        "training": {
            "runner_contract_version": 7,
            "device": device,
            "batch_size": settings["batch_size"],
            "learning_rate": settings["learning_rate"],
            "learning_rate_schedule": settings["learning_rate_schedule"],
            "maximum_epochs": settings["maximum_epochs"],
            "patience": settings["patience"],
            "reconstruction_weight": settings["reconstruction_weight"],
        },
    }
    return _canonical_training_config(raw, seed, job_dir)


def unit_key(dataset_id: str, model: str, seed: int, rotation: int) -> str:
    return f"{dataset_id}--{model}--s{seed}--k{rotation}"


def unit_jobs(config: Mapping[str, Any]) -> list[str]:
    fractions = config["design"]["proposed"]["holdout_fractions"]
    inner = [f"inner{fold}" for fold in range(4)]
    return [*inner, "A", *(f"B{h:.2f}" for h in fractions), "score"]


def check_pilot_release(release_path: Path, config_sha256: str) -> str:
    """Return the release hash if it opens this pilot's training and nothing else."""

    release = _load(release_path)
    if release["scope"].get("pilot_config_sha256") != config_sha256:
        raise ValueError("pilot release targets a different pilot config")
    gates = release["execution_gates"]
    if gates.get("training_enabled") is not True:
        raise ValueError("pilot release does not open training")
    if any(open_ for name, open_ in gates.items() if name != "training_enabled"):
        raise ValueError("pilot release opens another gate")
    return sha256_file(release_path)


def prepare_pilot_plan(config_path: Path, root: Path, output_dir: Path) -> dict[str, Any]:
    """Pin the config and each dataset's records file in a new plan."""

    config = _load(config_path)
    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    datasets = []
    for entry in config["design"]["datasets"]:
        build = _load(root / entry["build"])
        records = root / build["output_root"] / entry["dataset_id"] / "records.csv"
        datasets.append(
            {
                "dataset_id": entry["dataset_id"],
                "records_path": records.relative_to(root).as_posix(),
                "records_sha256": sha256_file(records),
            }
        )
    units = [
        {"key": unit_key(item["dataset_id"], model, seed, k), "dataset_id": item["dataset_id"],
         "model": model, "seed": seed, "rotation": k,
         "jobs": {name: {"status": "pending"} for name in unit_jobs(config)}}
        for item in datasets
        for model in config["design"]["models"]
        for seed in config["design"]["proposed"]["seeds"]
        for k in FOLDS
    ]
    plan = {"config_sha256": sha256_file(config_path), "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def _save_job(plan_path: Path, plan: dict[str, Any], unit: Mapping[str, Any], name: str, updates: Mapping[str, Any]) -> None:
    target = next(item for item in plan["units"] if item["key"] == unit["key"])
    target["jobs"][name].update(updates)
    write_json_atomic(plan_path, plan)


def _scores(settings: Mapping[str, Any], config: NeuralTrainingConfig, sequences: Sequence[str]) -> np.ndarray:
    if settings["model_name"] == "capsprom_basic":
        return predict_capsprom_checkpoint(sequences, config).positive_scores.astype(float)
    return predict_cnnprom_checkpoint(sequences, config)[0].astype(float)


def score_metrics(labels: Sequence[int], scores: Sequence[float]) -> dict[str, float]:
    """MCC at score > 0.5 (exact ties to class 0), AUPRC, Brier, and calibration slope."""

    y = np.asarray(labels, dtype=int)
    p = np.clip(np.asarray(scores, dtype=float), 1e-6, 1 - 1e-6)
    logit = np.log(p / (1 - p)).reshape(-1, 1)
    slope = float(LogisticRegression(C=1e6).fit(logit, y).coef_[0, 0]) if len(set(y)) == 2 else float("nan")
    return {
        "mcc": float(matthews_corrcoef(y, (p > 0.5).astype(int))),
        "auprc": float(average_precision_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "calibration_slope": slope,
    }


def run_unit(
    config_path: Path, root: Path, output_dir: Path, key: str, *, release_path: Path | None = None
) -> dict[str, Any]:
    """Run the pending jobs of one (dataset, model, seed, rotation) unit in order."""

    config = _load(config_path)
    config_sha256 = sha256_file(config_path)
    if config["execution_gates"].get("training_enabled") is not True:
        if release_path is None:
            raise ValueError("pilot training is blocked by the pilot config")
        check_pilot_release(release_path, config_sha256)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != config_sha256:
        raise ValueError("pilot plan and config hashes differ")
    unit = next(item for item in plan["units"] if item["key"] == key)
    dataset = next(item for item in plan["datasets"] if item["dataset_id"] == unit["dataset_id"])
    records = root / dataset["records_path"]
    if sha256_file(records) != dataset["records_sha256"]:
        raise ValueError("records file hash changed")
    rows = read_training_rows(records)
    k, seed = int(unit["rotation"]), int(unit["seed"])
    block = [row for row in rows if row.fold == k]
    pool = [row for row in rows if row.fold != k]
    inner_folds = [fold for fold in FOLDS if fold != k]
    settings = model_configuration(config, root, unit["model"], unit["dataset_id"])
    device = str(config["design"]["host"]["device"])
    unit_dir = output_dir / "units" / key
    fingerprint = f"{dataset['records_sha256']}:k{k}"

    def job_config(name: str) -> NeuralTrainingConfig:
        return training_config(settings, seed, unit_dir / name, device)

    for index, fold in enumerate(inner_folds):
        name = f"inner{index}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        train = [row for row in pool if row.fold != fold]
        valid = [row for row in pool if row.fold == fold]
        result = run_training_with_validation(
            [r.sequence for r in train], [r.label for r in train],
            [r.sequence for r in valid], [r.label for r in valid],
            job_config(name), fingerprint, fold,
        )
        _save_job(plan_path, plan, unit, name, {"status": "completed", "validation_fold": fold,
                                                "best_epoch": result.best_epoch,
                                                "best_validation_mcc": result.best_validation_mcc})
    best_epochs = [int(unit["jobs"][f"inner{i}"]["best_epoch"]) for i in range(4)]
    if unit["jobs"]["A"]["status"] != "completed":
        epoch = int(statistics.median_low(best_epochs))
        run_fixed_epoch_training(
            [r.sequence for r in pool], [r.label for r in pool], job_config("A"),
            epochs=epoch, selection_provenance={"rule": "lower_median_fold_best_epoch",
                                                "fold_best_epochs": best_epochs, "rotation": k},
        )
        _save_job(plan_path, plan, unit, "A", {"status": "completed", "selected_epoch": epoch})
    for h in config["design"]["proposed"]["holdout_fractions"]:
        name = f"B{h:.2f}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        held = grouped_holdout(pool, float(h), seed + 1000 * k)
        train = [row for row in pool if row.record_id not in held]
        valid = [row for row in pool if row.record_id in held]
        result = run_training_with_validation(
            [r.sequence for r in train], [r.label for r in train],
            [r.sequence for r in valid], [r.label for r in valid],
            job_config(name), fingerprint, 1000 + int(round(float(h) * 100)),
        )
        _save_job(plan_path, plan, unit, name, {"status": "completed", "holdout_records": len(valid),
                                                "best_epoch": result.best_epoch,
                                                "best_validation_mcc": result.best_validation_mcc})
    if unit["jobs"]["score"]["status"] != "completed":
        sequences = [row.sequence for row in block]
        strategies = {"A": _scores(settings, job_config("A"), sequences)}
        for h in config["design"]["proposed"]["holdout_fractions"]:
            strategies[f"B{h:.2f}"] = _scores(settings, job_config(f"B{h:.2f}"), sequences)
        strategies["C"] = np.mean([_scores(settings, job_config(f"inner{i}"), sequences) for i in range(4)], axis=0)
        labels = [row.label for row in block]
        with (unit_dir / "block_scores.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "group", "label", *strategies])
            for i, row in enumerate(block):
                writer.writerow([row.record_id, row.group, row.label, *(f"{s[i]:.6f}" for s in strategies.values())])
        metrics = {name: score_metrics(labels, values) for name, values in strategies.items()}
        _save_job(plan_path, plan, unit, "score", {"status": "completed", "block_records": len(block),
                                                   "metrics": metrics})
    return next(item for item in plan["units"] if item["key"] == key)


def run_pilot_queue(
    config_path: Path, root: Path, output_dir: Path, *, release_path: Path | None = None, limit: int | None = None
) -> list[str]:
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    pending = [u["key"] for u in plan["units"] if u["jobs"]["score"]["status"] != "completed"]
    for key in pending[:limit]:
        run_unit(config_path, root, output_dir, key, release_path=release_path)
    return pending[:limit]


def decide(plan: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the predeclared rule to completed units: median paired MCC differences."""

    rule = config["decision"]["proposed"]
    delta = float(rule["delta_mcc"])
    cells: dict[tuple[str, str], dict[str, list[float]]] = {}
    sds: dict[tuple[str, str], dict[str, dict[int, list[float]]]] = {}
    for unit in plan["units"]:
        score = unit["jobs"]["score"]
        if score["status"] != "completed":
            continue
        cell = (unit["dataset_id"], unit["model"])
        metrics = score["metrics"]
        for name, values in metrics.items():
            if name != "A":
                cells.setdefault(cell, {}).setdefault(name, []).append(values["mcc"] - metrics["A"]["mcc"])
            sds.setdefault(cell, {}).setdefault(name, {}).setdefault(unit["seed"], []).append(values["mcc"])
    summary = {}
    for cell, diffs in cells.items():
        seed_sd = {
            name: float(np.std([np.mean(v) for v in by_seed.values()], ddof=1)) if len(by_seed) > 1 else float("nan")
            for name, by_seed in sds[cell].items()
        }
        summary["|".join(cell)] = {
            "median_minus_A": {name: float(np.median(v)) for name, v in diffs.items()},
            "between_seed_sd_mcc": seed_sd,
        }
    if not summary:
        return {"decision": None, "cells": {}}
    c_ok = all(cell["median_minus_A"]["C"] >= -delta
               and not cell["between_seed_sd_mcc"]["C"] > cell["between_seed_sd_mcc"]["A"]
               for cell in summary.values())
    b_names = [name for name in next(iter(summary.values()))["median_minus_A"] if name.startswith("B")]
    b_ok = {
        name: float(np.median([cell["median_minus_A"][name] for cell in summary.values()])) > delta
        and all(cell["median_minus_A"][name] >= 0 for cell in summary.values())
        for name in b_names
    }
    if c_ok:
        decision = "C"
    elif any(b_ok.values()):
        decision = max((n for n in b_ok if b_ok[n]),
                       key=lambda n: np.median([c["median_minus_A"][n] for c in summary.values()]))
    else:
        decision = "A"
    return {"decision": decision, "delta_mcc": delta, "C_noninferior": c_ok, "B_superior": b_ok, "cells": summary}
