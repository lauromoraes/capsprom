"""G3 dimension screening, stage S1 (configs/g3_dimension_screening_v1.yaml; R-1001, R-1008, R-1011).

A cell `i{d_in}-o{d_out}` is the dataset's G3 lock with `primary_dim` and `output_dim` replaced and
nothing else; `model_contract` already carries `output_dim` through (R-629), so no model code
changes. Each fold job is an inner-fold fit of the G3 refit v3 (`ReconFit` with `training_adjust` of
the v3 contract: F1, twice the lock's rate, SB2), as in pilot J. No test file is read.

The anchor cell (the lock's own `primary_dim`, `output_dim` 16) is not rerun: `decide` reads its
fold results from the pinned v3 plan. `run` first reruns one anchor job
(design.anchor.equivalence_check) and stops unless its best epoch and validation MCC equal the
plan's. The plan is rewritten atomically after each fold job; completed jobs are never rerun.

The rule is parsimony, not accuracy: a cell qualifies if its five-fold mean is within delta of the
anchor's **with fewer trainable parameters** and no collapsed fold the anchor does not have.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .g3_final import FinalStage, load_final_stage, training_adjust
from .models.capsprom import CapsProm
from .modeling_pilot_q import lock_capsule
from .recon_global import _gate, config_key
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

GATE = "training_enabled"
TIE = 1e-12
ANCHOR_OUTPUT_DIM = 16  # the frozen space's fixed value, so the anchor cell is the v3 inner fold
LOCK = "lock"  # the grid's third primary_dim value: each dataset's own


def cell_name(d_in: int, d_out: int) -> str:
    return f"i{d_in}-o{d_out}"


def parse_cell(cell: str) -> tuple[int, int]:
    d_in, d_out = cell.split("-")
    return int(d_in[1:]), int(d_out[1:])


@dataclass(frozen=True)
class Screening:
    path: Path
    sha256: str
    config: Mapping[str, Any]
    stage: FinalStage  # the G3 refit v3 contract
    output_root: Path

    @property
    def datasets(self) -> list[str]:
        return list(self.config["design"]["datasets"])

    @property
    def seeds(self) -> list[int]:
        return [int(s) for s in self.config["design"]["seeds"]]

    def lock(self, dataset: str) -> Mapping[str, Any]:
        return self.stage.locks[dataset]["config"]

    def gate(self, release_path: Path | None) -> str | None:
        return _gate(self.config, GATE, release_path, "screening_config_sha256", self.sha256)


def load_screening(config_path: Path, root: Path) -> Screening:
    """The contract, its pins (the v3 contract and plan), its datasets, seed, and grid."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    for key in ("frozen_space", "lock_record", "final_contract", "final_plan", "training_contract"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the screening contract: {inputs[key]}")
    stage = load_final_stage(root / inputs["final_contract"], root, check_ledgers=False)
    if "class_bias" not in stage.contract.get("changes_from_v1", {}):
        raise ValueError("the screening trains under the G3 refit v3 change (F1, rate factor, SB2)")
    design = config["design"]
    if not set(design["datasets"]) <= set(stage.study.datasets):
        raise ValueError("the screening datasets must be datasets of the v3 contract")
    if not set(design["seeds"]) <= set(stage.seeds):
        raise ValueError("the screening seeds must be run seeds of the v3 contract")
    grid = design["grid"]
    if LOCK not in grid["primary_dim"]:
        raise ValueError(
            f"the grid's primary_dim must hold {LOCK!r}, each dataset's own lock value"
        )
    if ANCHOR_OUTPUT_DIM not in [int(o) for o in grid["output_dim"]]:
        raise ValueError(f"the grid's output_dim must hold {ANCHOR_OUTPUT_DIM}, the anchor cell's")
    check = design["anchor"]["equivalence_check"]
    if check["dataset"] not in design["datasets"] or check["seed"] not in design["seeds"]:
        raise ValueError("the equivalence check must be a screening dataset and seed")
    return Screening(
        config_path, sha256_file(config_path), config, stage, root / "outputs" / config_path.stem
    )


def anchor_cell(screening: Screening, dataset: str) -> str:
    return cell_name(int(screening.lock(dataset)["primary_dim"]), ANCHOR_OUTPUT_DIM)


def cells(screening: Screening, dataset: str) -> list[str]:
    """The dataset's grid cells, the anchor cell first, with `lock` resolved to its own value."""

    grid = screening.config["design"]["grid"]
    lock_dim = int(screening.lock(dataset)["primary_dim"])
    dims = sorted({lock_dim if d == LOCK else int(d) for d in grid["primary_dim"]})
    names = [cell_name(i, int(o)) for i in dims for o in grid["output_dim"]]
    anchor = anchor_cell(screening, dataset)
    return [anchor] + [c for c in names if c != anchor]


def cell_config(screening: Screening, dataset: str, cell: str) -> dict[str, Any]:
    """The lock config with the cell's two dimensions; every other axis stays at the lock."""

    d_in, d_out = parse_cell(cell)
    return {**dict(screening.lock(dataset)), "primary_dim": d_in, "output_dim": d_out}


def parameters(screening: Screening, dataset: str, cell: str) -> int:
    d_in, d_out = parse_cell(cell)
    capsule = dataclasses.replace(
        lock_capsule(screening.lock(dataset)), primary_dim=d_in, output_dim=d_out
    )
    return sum(p.numel() for p in CapsProm(capsule).parameters() if p.requires_grad)


def job_root(screening: Screening, dataset: str, cell: str, seed: int) -> Path:
    anchor = cell == anchor_cell(screening, dataset)
    return screening.output_root / ("check" if anchor else f"units/{cell}") / f"seed-{seed}"


def make_fit(screening: Screening, root: Path, dataset: str, cell: str, seed: int, *, device: str,
             release_sha256: str | None) -> Any:  # fmt: skip
    """The v3 inner fit (`recon_inner_fit`'s `ReconFit`) of one cell and seed, in the screening's folders."""

    base = screening.stage.study.fit(root, device=device, release_sha256=release_sha256)
    return dataclasses.replace(
        base,
        output_dir=job_root(screening, dataset, cell, seed),
        seed=seed,
        tracking_uri=f"sqlite:///{(screening.output_root / 'mlflow.db').as_posix()}",
        experiment_name=str(screening.config["contract"]["name"]),
        tags={
            **base.tags,
            "capsprom.screening_config_sha256": screening.sha256,
            "capsprom.cell": cell,
        },
        adjust=training_adjust(screening.stage.contract),
    )


def _fit_job(screening: Screening, root: Path, dataset: str, cell: str, seed: int, fold: int, *, device: str,
             release_sha256: str | None, fit_factory: Callable[..., Any]) -> dict[str, Any]:  # fmt: skip
    fit = fit_factory(
        screening, root, dataset, cell, seed, device=device, release_sha256=release_sha256
    )
    config = cell_config(screening, dataset, cell)
    fit(config, dataset, fold)
    job_dir = fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
    result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    return {
        k: result.get(k)
        for k in ("best_epoch", "best_validation_mcc", "epochs_completed", "mlflow_run_id")
    }


def anchor_jobs(screening: Screening, root: Path) -> dict[tuple[str, int, int], Mapping[str, Any]]:
    """(dataset, seed, fold) -> completed v3 inner-fold job, for the screening's datasets and seed."""

    plan = json.loads((root / screening.config["inputs"]["final_plan"]).read_text(encoding="utf-8"))
    jobs = {
        (j["dataset"], j["seed"], j["fold"]): j for j in plan["jobs"] if j["stage"] == "inner_fold"
    }
    wanted = [(d, s, f) for d in screening.datasets for s in screening.seeds for f in FOLDS]
    if any(k not in jobs or jobs[k]["status"] != "completed" for k in wanted):
        raise ValueError(
            "the v3 plan lacks a completed inner-fold job for some dataset, seed, and fold"
        )
    return {k: jobs[k] for k in wanted}


def prepare_plan(screening: Screening, root: Path) -> dict[str, Any]:
    """One unit per (dataset, cell, seed) except the anchor cell, which the v3 plan already holds."""

    plan_path = screening.output_root / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a screening plan is never rebuilt")
    check = {
        k: v
        for k, v in screening.config["design"]["anchor"]["equivalence_check"].items()
        if k != "expected"
    }
    job = anchor_jobs(screening, root)[(check["dataset"], check["seed"], check["fold"])]
    expected = {k: job[k] for k in ("best_epoch", "best_validation_mcc")}
    if expected != screening.config["design"]["anchor"]["equivalence_check"]["expected"]:
        raise ValueError("the contract's expected check values differ from the v3 plan")
    units = [
        {"key": f"{d}--{c}--s{s}", "dataset_id": d, "cell": c, "seed": s,
         "parameters": parameters(screening, d, c),
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in screening.datasets for c in cells(screening, d)[1:] for s in screening.seeds
    ]  # fmt: skip
    plan = {
        "config_sha256": screening.sha256,
        "final_plan_sha256": screening.config["inputs"]["final_plan_sha256"],
        "check": {**check, "status": "pending", "expected": expected},
        "anchors": {
            d: {
                "cell": anchor_cell(screening, d),
                "parameters": parameters(screening, d, anchor_cell(screening, d)),
            }
            for d in screening.datasets
        },  # fmt: skip
        "units": units,
    }
    screening.output_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run(screening: Screening, root: Path, *, release_path: Path | None = None, limit: int | None = None,
        device: str = "cuda", fit_factory: Callable[..., Any] = make_fit) -> dict[str, Any]:  # fmt: skip
    """The equivalence check first (the run stops on a mismatch), then pending units in plan order."""

    release_sha256 = screening.gate(release_path)
    plan_path = screening.output_root / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != screening.sha256:
        raise ValueError("screening plan and config hashes differ")
    kwargs = {"device": device, "release_sha256": release_sha256, "fit_factory": fit_factory}
    check = plan["check"]
    if check["status"] == "pending":
        anchor = anchor_cell(screening, check["dataset"])
        observed = _fit_job(
            screening,
            root,
            check["dataset"],
            anchor,
            int(check["seed"]),
            int(check["fold"]),
            **kwargs,
        )
        same = observed["best_epoch"] == check["expected"]["best_epoch"] and abs(
            float(observed["best_validation_mcc"]) - float(check["expected"]["best_validation_mcc"])) <= TIE  # fmt: skip
        check.update(status="passed" if same else "failed",
                     observed={k: observed[k] for k in ("best_epoch", "best_validation_mcc")})  # fmt: skip
        write_json_atomic(plan_path, plan)
    if check["status"] != "passed":
        raise RuntimeError(
            "the anchor equivalence check failed: the anchor must be rerun under a new contract"
        )
    pending = [
        u for u in plan["units"] if any(j["status"] != "completed" for j in u["jobs"].values())
    ]
    for unit in pending[:limit]:
        for fold in FOLDS:
            job = unit["jobs"][f"fold{fold}"]
            if job["status"] == "completed":
                continue
            job.update(status="completed", **_fit_job(screening, root, unit["dataset_id"], unit["cell"],
                                                      int(unit["seed"]), fold, **kwargs))  # fmt: skip
            write_json_atomic(plan_path, plan)
    return {"check": check["status"], "ran": [u["key"] for u in pending[:limit]]}


def _collapses(values: list[Mapping[str, Any]]) -> int:
    return sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in values)


def decide(screening: Screening, plan: Mapping[str, Any],
           anchor: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> dict[str, Any]:  # fmt: skip
    """The contract's parsimony rule on completed units: qualifying cells, parameter ratios, pass."""

    delta = float(screening.config["decision"]["delta_mcc"])
    seed = screening.seeds[0]
    per_dataset: dict[str, Any] = {}
    for dataset in screening.datasets:
        folds = [anchor[(dataset, seed, f)] for f in FOLDS]
        anchor_mean = statistics.fmean(float(j["best_validation_mcc"]) for j in folds)
        anchor_entry = plan["anchors"][dataset]
        anchor_collapses = _collapses(folds)
        qualifying: dict[str, Any] = {}
        cells_read: dict[str, Any] = {}
        for unit in plan["units"]:
            if unit["dataset_id"] != dataset or int(unit["seed"]) != seed:
                continue
            if any(j["status"] != "completed" for j in unit["jobs"].values()):
                continue
            jobs = list(unit["jobs"].values())
            mean = statistics.fmean(float(j["best_validation_mcc"]) for j in jobs)
            collapses = _collapses(jobs)
            qualifies = (mean >= anchor_mean - delta - TIE
                         and int(unit["parameters"]) < int(anchor_entry["parameters"])
                         and collapses <= anchor_collapses)  # fmt: skip
            cells_read[unit["cell"]] = {
                "mean": mean, "difference": mean - anchor_mean, "parameters": int(unit["parameters"]),
                "parameter_ratio": int(unit["parameters"]) / int(anchor_entry["parameters"]),
                "collapses": collapses, "median_best_epoch": statistics.median(int(j["best_epoch"]) for j in jobs),
                "qualifies": qualifies,
            }  # fmt: skip
            if qualifies:
                qualifying[unit["cell"]] = cells_read[unit["cell"]]
        complete = len(cells_read) == sum(1 for u in plan["units"]
                                          if u["dataset_id"] == dataset and int(u["seed"]) == seed)  # fmt: skip
        smallest = min(qualifying, key=lambda c: qualifying[c]["parameters"], default=None)
        per_dataset[dataset] = {
            "anchor": {**anchor_entry, "mean": anchor_mean, "collapses": anchor_collapses},
            "cells": cells_read, "complete": complete,
            "qualifying": sorted(qualifying), "smallest_qualifying": smallest,
            "loss_at_smallest": None if smallest is None else -qualifying[smallest]["difference"],
        }  # fmt: skip
    needed = int(screening.config["decision"].get("datasets_needed", 5))
    complete = all(v["complete"] for v in per_dataset.values())
    with_cell = [d for d, v in per_dataset.items() if v["qualifying"]]
    too_far = [d for d, v in per_dataset.items()
               if v["loss_at_smallest"] is not None and v["loss_at_smallest"] > delta + TIE]  # fmt: skip
    by_value: dict[str, int] = {}
    for value in per_dataset.values():
        for cell in value["qualifying"]:
            by_value[cell] = by_value.get(cell, 0) + 1
    return {
        "delta_mcc": delta, "check": plan["check"], "seed": seed, "datasets_needed": needed,
        "per_dataset": per_dataset, "datasets_with_a_qualifying_cell": sorted(with_cell),
        "datasets_losing_more_than_delta": sorted(too_far), "qualifying_by_cell": by_value,
        "passes": None if not complete else (len(with_cell) >= needed and not too_far),
    }  # fmt: skip
