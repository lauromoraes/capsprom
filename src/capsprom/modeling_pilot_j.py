"""Pilot J (configs/modeling_pilot_j_v1.yaml): primary-capsule kernel 5 at the G3 lock (R-785, R-786).

Each fold job is an inner-fold fit of the G3 refit v3 (`ReconFit` with `training_adjust` of the v3
contract: F1, twice the lock's rate, the learned per-class bias SB2). J1 sets the lock's
`primary_kernel` to the contract value and changes nothing else; no test file is read.

J0 is not rerun: `decide` reads its fold results from the pinned v3 plan. `run` first reruns one J0
job (design.anchor.equivalence_check) and stops unless its best epoch and validation MCC equal the
plan's. The plan is rewritten atomically after each fold job; completed jobs are never rerun, and an
interrupted fit resumes from its own state file.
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
from .recon_global import _gate, config_key
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

GATE = "training_enabled"
TIE = 1e-12
ARMS = ("J0", "J1")
PRIMARY_KERNEL = 5  # J1 (contract arms.J1)
LOCK_KERNEL = 7


@dataclass(frozen=True)
class PilotJ:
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

    def gate(self, release_path: Path | None) -> str | None:
        return _gate(self.config, GATE, release_path, "pilot_contract_sha256", self.sha256)


def load_pilot(config_path: Path, root: Path) -> PilotJ:
    """The contract, its pins (the v3 contract and plan), and its datasets, seeds, and arm."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    for key in ("final_contract", "final_plan"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    stage = load_final_stage(root / inputs["final_contract"], root, check_ledgers=False)
    if "class_bias" not in stage.contract.get("changes_from_v1", {}):
        raise ValueError("pilot J trains under the G3 refit v3 change (F1, rate factor, learned class bias)")
    design = config["design"]
    if list(design["arms"]) != list(ARMS):
        raise ValueError(f"pilot J arms must be {ARMS}")
    if not set(design["datasets"]) <= set(stage.study.datasets):
        raise ValueError("pilot J datasets must be datasets of the v3 contract")
    if not set(design["seeds"]) <= set(stage.seeds):
        raise ValueError("pilot J seeds must be run seeds of the v3 contract")
    for dataset in design["datasets"]:
        lock = stage.locks[dataset]["config"]
        if lock["primary_kernel"] != LOCK_KERNEL or lock["primary_stride"] != 1:
            raise ValueError(f"pilot J needs a lock at primary kernel {LOCK_KERNEL}, stride 1: {dataset}")
    check = design["anchor"]["equivalence_check"]
    if check["dataset"] not in design["datasets"] or check["seed"] not in design["seeds"]:
        raise ValueError("the equivalence check must be a pilot dataset and seed")
    return PilotJ(config_path, sha256_file(config_path), config, stage, root / "outputs" / config_path.stem)


def arm_config(pilot: PilotJ, dataset: str, arm: str) -> dict[str, Any]:
    """The lock config of the dataset, with J1's primary kernel."""

    config = dict(pilot.stage.locks[dataset]["config"])
    return config if arm == "J0" else {**config, "primary_kernel": PRIMARY_KERNEL}


def job_root(pilot: PilotJ, arm: str, seed: int) -> Path:
    return pilot.output_root / ("check" if arm == "J0" else f"units/{arm}") / f"seed-{seed}"


def make_fit(pilot: PilotJ, root: Path, dataset: str, arm: str, seed: int, *, device: str,
             release_sha256: str | None) -> Any:  # fmt: skip
    """The v3 inner fit (`recon_inner_fit`'s `ReconFit`) of one arm and seed, in the pilot's folders."""

    base = pilot.stage.study.fit(root, device=device, release_sha256=release_sha256)
    return dataclasses.replace(
        base,
        output_dir=job_root(pilot, arm, seed),
        seed=seed,
        tracking_uri=f"sqlite:///{(pilot.output_root / 'mlflow.db').as_posix()}",
        experiment_name=str(pilot.config["contract"]["name"]),
        tags={**base.tags, "capsprom.pilot_config_sha256": pilot.sha256, "capsprom.pilot_arm": arm},
        adjust=training_adjust(pilot.stage.contract),
    )


def _fit_job(pilot: PilotJ, root: Path, dataset: str, arm: str, seed: int, fold: int, *, device: str,
             release_sha256: str | None, fit_factory: Callable[..., Any]) -> dict[str, Any]:  # fmt: skip
    fit = fit_factory(pilot, root, dataset, arm, seed, device=device, release_sha256=release_sha256)
    config = arm_config(pilot, dataset, arm)
    fit(config, dataset, fold)
    job_dir = fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
    result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    return {k: result.get(k) for k in ("best_epoch", "best_validation_mcc", "epochs_completed", "mlflow_run_id")}


def anchor_jobs(pilot: PilotJ, root: Path) -> dict[tuple[str, int, int], Mapping[str, Any]]:
    """(dataset, seed, fold) -> completed v3 inner-fold job, for the pilot's datasets and seeds."""

    plan = json.loads((root / pilot.config["inputs"]["final_plan"]).read_text(encoding="utf-8"))
    jobs = {(j["dataset"], j["seed"], j["fold"]): j for j in plan["jobs"] if j["stage"] == "inner_fold"}
    wanted = [(d, s, f) for d in pilot.datasets for s in pilot.seeds for f in FOLDS]
    if any(k not in jobs or jobs[k]["status"] != "completed" for k in wanted):
        raise ValueError("the v3 plan lacks a completed inner-fold job for some dataset, seed, and fold")
    return {k: jobs[k] for k in wanted}


def prepare_plan(pilot: PilotJ, root: Path) -> dict[str, Any]:
    plan_path = pilot.output_root / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    check = {k: v for k, v in pilot.config["design"]["anchor"]["equivalence_check"].items() if k != "expected"}
    job = anchor_jobs(pilot, root)[(check["dataset"], check["seed"], check["fold"])]
    expected = {k: job[k] for k in ("best_epoch", "best_validation_mcc")}
    if expected != pilot.config["design"]["anchor"]["equivalence_check"]["expected"]:
        raise ValueError("the contract's expected check values differ from the v3 plan")
    plan = {
        "config_sha256": pilot.sha256,
        "final_plan_sha256": pilot.config["inputs"]["final_plan_sha256"],
        "check": {**check, "status": "pending", "expected": expected},
        "units": [
            {"key": f"{d}--J1--s{s}", "dataset_id": d, "arm": "J1", "seed": s,
             "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
            for d in pilot.datasets for s in pilot.seeds
        ],
    }  # fmt: skip
    pilot.output_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run(pilot: PilotJ, root: Path, *, release_path: Path | None = None, limit: int | None = None,
        device: str = "cuda", fit_factory: Callable[..., Any] = make_fit) -> dict[str, Any]:  # fmt: skip
    """The equivalence check first (the run stops on a mismatch), then pending units in plan order."""

    release_sha256 = pilot.gate(release_path)
    plan_path = pilot.output_root / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    kwargs = {"device": device, "release_sha256": release_sha256, "fit_factory": fit_factory}
    check = plan["check"]
    if check["status"] == "pending":
        observed = _fit_job(pilot, root, check["dataset"], "J0", int(check["seed"]), int(check["fold"]), **kwargs)
        same = observed["best_epoch"] == check["expected"]["best_epoch"] and abs(
            float(observed["best_validation_mcc"]) - float(check["expected"]["best_validation_mcc"])) <= TIE  # fmt: skip
        check.update(status="passed" if same else "failed",
                     observed={k: observed[k] for k in ("best_epoch", "best_validation_mcc")})  # fmt: skip
        write_json_atomic(plan_path, plan)
    if check["status"] != "passed":
        raise RuntimeError("the J0 equivalence check failed: the anchor must be rerun under a new contract")
    pending = [u for u in plan["units"] if any(j["status"] != "completed" for j in u["jobs"].values())]
    for unit in pending[:limit]:
        for fold in FOLDS:
            job = unit["jobs"][f"fold{fold}"]
            if job["status"] == "completed":
                continue
            job.update(status="completed", **_fit_job(pilot, root, unit["dataset_id"], "J1", int(unit["seed"]),
                                                      fold, **kwargs))  # fmt: skip
            write_json_atomic(plan_path, plan)
    return {"check": check["status"], "ran": [u["key"] for u in pending[:limit]]}


def decide(pilot: PilotJ, plan: Mapping[str, Any], anchor: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> dict[str, Any]:
    """The contract's rule on completed units, with collapses, seed SDs, and best epochs."""

    delta = float(pilot.config["decision"]["delta_mcc"])
    jobs: dict[tuple[str, str, int], list[Mapping[str, Any]]] = {}
    for (dataset, seed, _), job in anchor.items():
        jobs.setdefault((dataset, "J0", seed), []).append(job)
    for unit in plan["units"]:
        if all(j["status"] == "completed" for j in unit["jobs"].values()):
            jobs[(unit["dataset_id"], "J1", int(unit["seed"]))] = list(unit["jobs"].values())
    means = {k: statistics.fmean(float(j["best_validation_mcc"]) for j in v) for k, v in jobs.items()}
    collapses = {f"{a}/{d}": 0 for d in pilot.datasets for a in ARMS}
    for (dataset, arm, _), values in jobs.items():
        collapses[f"{arm}/{dataset}"] += sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in values)
    per_dataset = {}
    for dataset in pilot.datasets:
        per_dataset[dataset] = {}
        for arm in ARMS:
            keys = [(dataset, arm, s) for s in pilot.seeds if (dataset, arm, s) in means]
            values = [means[k] for k in keys]
            epochs = [int(j["best_epoch"]) for k in keys for j in jobs[k]]
            per_dataset[dataset][arm] = {
                "seeds": len(values), "median": statistics.median(values) if values else None,
                "sd": statistics.stdev(values) if len(values) > 1 else None,
                "median_best_epoch": statistics.median(epochs) if epochs else None,
            }  # fmt: skip
    differences = {}
    for dataset in pilot.datasets:
        seeds = [s for s in pilot.seeds if (dataset, "J1", s) in means]
        differences[dataset] = (statistics.median(means[(dataset, "J1", s)] - means[(dataset, "J0", s)] for s in seeds)
                                if len(seeds) == len(pilot.seeds) else None)  # fmt: skip
    if None in differences.values():
        j1 = {"median_differences": differences, "helps": None}
    else:
        guard = {d: collapses[f"J1/{d}"] <= collapses[f"J0/{d}"] for d in pilot.datasets}
        up = [d for d, v in differences.items() if v >= delta - TIE]
        down = [d for d, v in differences.items() if v < -delta - TIE]
        j1 = {"median_differences": differences, "up": up, "down": down, "collapse_guard": guard,
              "helps": len(up) >= 2 and not down and all(guard.values())}  # fmt: skip
    return {"delta_mcc": delta, "check": plan["check"], "J1": j1, "per_dataset": per_dataset, "collapses": collapses}
