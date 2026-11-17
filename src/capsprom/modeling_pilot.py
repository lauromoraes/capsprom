"""Modeling pilot P (specs/modeling_methodology.md, Part 4; decisions R-226).

Seven arms (A0 to A6) on the CapsProm reference configuration, three datasets, seeds 42 to
44, and the five inherited inner folds: each job trains on four folds and selects its epoch
on the fifth. The pilot score of an (arm, dataset, seed) cell is the mean over folds of the
best validation MCC. Test rows are skipped while the records file is read and are never
kept, scored, or written. The plan is rewritten atomically after each job, and completed
jobs are never rerun.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.loading import sha256_file
from .features.physicochemical import load_physicochemical_table
from .final_fit_pilot import FOLDS, check_pilot_release, model_configuration, read_training_rows, training_config
from .models.capsprom_variants import CapsPromVariantConfig, vector_size
from .neural_training import NeuralTrainingConfig, run_training_with_validation
from .state import write_json_atomic

ARMS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def property_table(path: Path, expected_sha256: str) -> tuple[tuple[float, ...], ...]:
    """The 16 dinucleotide rows in AA, AC, ..., TT order, after the hash check."""

    if sha256_file(path) != expected_sha256:
        raise ValueError(f"property table hash changed: {path}")
    table = load_physicochemical_table(path)
    return tuple(table.encode_kmer(a + b) for a in "ACGT" for b in "ACGT")


def arm_config(config: Mapping[str, Any], root: Path, arm: str, seed: int, fold: int, job_dir: Path,
               device: str) -> NeuralTrainingConfig:
    """The engine config of one job: the A0 reference, then the arm's model and variant block."""

    dataset_id = config["design"]["datasets"][0]["dataset_id"]  # the reference does not depend on it
    base = training_config(model_configuration(config, root, "capsprom", dataset_id), seed, job_dir, device)
    spec = config["arms"][arm]
    if arm == "A0":
        if spec["model_name"] != base.model_name:
            raise ValueError("A0 must be the reference model")
        return base
    branch = config["branch"]
    variant = {
        "A1": lambda: CapsPromVariantConfig(embedding_dim=int(spec["embedding_dim"])),
        "A2": lambda: CapsPromVariantConfig(embedding_dim=int(spec["embedding_dim"])),
        "A3": lambda: CapsPromVariantConfig(property_table=property_table(
            root / config["inputs"]["property_table"], config["inputs"]["property_table_sha256"])),
        "A4": lambda: CapsPromVariantConfig(vector_size=vector_size(), vector_hidden=int(branch["hidden"]),
                                            vector_capsules=int(branch["capsules"])),
        "A5": lambda: CapsPromVariantConfig(vector_size=vector_size(), vector_hidden=int(branch["hidden"]),
                                            vector_capsules=int(branch["capsules"])),
        "A6": lambda: CapsPromVariantConfig(vector_size=vector_size(), vector_hidden=int(branch["hidden"]),
                                            vector_capsules=int(branch["capsules"]),
                                            permutation_seed=permutation_seed(seed, fold)),
    }[arm]()
    return dataclasses.replace(base, model_name=spec["model_name"], capsprom_variant=variant)


def permutation_seed(seed: int, fold: int) -> int:
    """A6: one fixed permutation per fold job, seeded by seed and fold (R-226)."""

    return 1000 * seed + fold


def unit_key(dataset_id: str, arm: str, seed: int) -> str:
    return f"{dataset_id}--{arm}--s{seed}"


def prepare_plan(config_path: Path, root: Path, output_dir: Path) -> dict[str, Any]:
    """Pin the config and each dataset's records file in a new plan."""

    config = _load(config_path)
    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    datasets = []
    for entry in config["design"]["datasets"]:
        build = _load(root / entry["build"])
        records = root / build["output_root"] / entry["dataset_id"] / "records.csv"
        datasets.append({"dataset_id": entry["dataset_id"], "records_path": records.relative_to(root).as_posix(),
                         "records_sha256": sha256_file(records)})
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in config["design"]["arms"] for seed in config["design"]["seeds"]
    ]
    plan = {"config_sha256": sha256_file(config_path), "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run_unit(config_path: Path, root: Path, output_dir: Path, key: str, *,
             release_path: Path | None = None) -> dict[str, Any]:
    """Run the pending fold jobs of one (dataset, arm, seed) unit."""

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
    seed, device = int(unit["seed"]), str(config["design"]["host"]["device"])
    for fold in FOLDS:
        name = f"fold{fold}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        train = [row for row in rows if row.fold != fold]
        valid = [row for row in rows if row.fold == fold]
        job = arm_config(config, root, unit["arm"], seed, fold, output_dir / "units" / key / name, device)
        result = run_training_with_validation(
            [r.sequence for r in train], [r.label for r in train],
            [r.sequence for r in valid], [r.label for r in valid],
            job, dataset["records_sha256"], fold,
        )
        unit["jobs"][name].update({"status": "completed", "best_epoch": result.best_epoch,
                                   "best_validation_mcc": result.best_validation_mcc,
                                   "epochs_completed": result.epochs_completed})
        write_json_atomic(plan_path, plan)
    return unit


def run_queue(config_path: Path, root: Path, output_dir: Path, *, release_path: Path | None = None,
              limit: int | None = None) -> list[str]:
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    order = {d["dataset_id"]: i for i, d in enumerate(plan["datasets"])}
    pending = [u["key"] for u in sorted(plan["units"], key=lambda u: order[u["dataset_id"]])
               if any(job["status"] != "completed" for job in u["jobs"].values())]
    for key in pending[:limit]:
        run_unit(config_path, root, output_dir, key, release_path=release_path)
    return pending[:limit]


def decide(plan: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the promotion rule of R-226 to the completed cells."""

    rule = config["promotion"]
    delta = float(rule["delta_mcc"])
    score: dict[tuple[str, str, int], float] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if all(job["status"] == "completed" for job in jobs):
            score[(unit["dataset_id"], unit["arm"], int(unit["seed"]))] = statistics.fmean(
                float(job["best_validation_mcc"]) for job in jobs)
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    seeds = sorted({key[2] for key in score})

    def median_difference(arm: str, against: str, dataset: str) -> float | None:
        pairs = [score[(dataset, arm, s)] - score[(dataset, against, s)] for s in seeds
                 if (dataset, arm, s) in score and (dataset, against, s) in score]
        return statistics.median(pairs) if len(pairs) == len(seeds) and pairs else None

    def passes(arm: str, against: str) -> dict[str, Any]:
        diffs = {d: median_difference(arm, against, d) for d in datasets}
        if any(v is None for v in diffs.values()):
            return {"against": against, "median_difference": diffs, "passes": None}
        tolerance = 1e-12  # float noise at exactly delta
        ok = sum(v >= delta - tolerance for v in diffs.values()) >= int(rule["datasets_at_or_above_delta"]) and \
            min(diffs.values()) >= -delta - tolerance
        return {"against": against, "median_difference": diffs, "passes": ok}

    readings = {arm: [passes(arm, against) for against in rule["comparisons"][arm]] for arm in rule["comparisons"]}
    promoted = {}
    for arm, checks in readings.items():
        verdicts = [c["passes"] for c in checks]
        promoted[arm] = None if None in verdicts else all(verdicts)
    if promoted.get("A1") and not promoted.get("A2"):
        promoted["A1"] = False  # A1 is promoted only as a control beside A2
    descriptive = {f"{arm}_vs_{against}": {d: median_difference(arm, against, d) for d in datasets}
                   for arm, against in rule.get("readings_only", [])}
    return {"delta_mcc": delta, "cells": {"|".join(map(str, k)): v for k, v in sorted(score.items())},
            "readings": readings, "promoted": promoted, "readings_only": descriptive}
