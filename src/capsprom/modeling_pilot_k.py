"""Pilot K (configs/modeling_pilot_k_v1.yaml): consolidation arms on the G3 lock (R-782, R-825).

Each fold job is an inner-fold fit of the G3 refit v3 (`ReconFit` with `training_adjust` of the v3
contract: F1, twice the lock's rate, the learned per-class bias SB2) plus one change: K1 the A4
3-mer and GC vector branch (`LockBranchCapsProm`), K2 the same branch with its vector permuted
across records, K3 shift augmentation of training rows, K4 an exponential stem activation.
Validation rows are never shifted; no test file is read.

K0 is not rerun: `decide` reads its fold results from the pinned v3 plan. `run` first reruns one
K0 job (design.anchor.equivalence_check) and stops unless its best epoch and validation MCC equal
the plan's. The plan is rewritten atomically after each fold job; completed jobs are never rerun,
and an interrupted fit resumes from its own state file.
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
ARMS = ("K0", "K1", "K2", "K3", "K4")
TRAINED = ARMS[1:]
ARM_ENGINE = {  # the engine values each trained arm sets (contract arms.<arm>.engine)
    "K1": {"model_name": "capsprom_lock_branch", "vector_hidden": 64, "vector_capsules": 8},
    "K2": {"model_name": "capsprom_lock_branch_permuted", "vector_hidden": 64, "vector_capsules": 8},
    "K3": {"shift_augmentation": 2},
    "K4": {"stem_activation": "exp"},
}


@dataclass(frozen=True)
class PilotK:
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


def load_pilot(config_path: Path, root: Path) -> PilotK:
    """The contract, its pins (the v3 contract and plan), and its datasets, seeds, and arm values."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    for key in ("final_contract", "final_plan"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    stage = load_final_stage(root / inputs["final_contract"], root, check_ledgers=False)
    if "class_bias" not in stage.contract.get("changes_from_v1", {}):
        raise ValueError("pilot K trains under the G3 refit v3 change (F1, rate factor, learned class bias)")
    design = config["design"]
    if list(design["arms"]) != list(ARMS):
        raise ValueError(f"pilot K arms must be {ARMS}")
    if not set(design["datasets"]) <= set(stage.study.datasets):
        raise ValueError("pilot K datasets must be datasets of the v3 contract")
    if not set(design["seeds"]) <= set(stage.seeds):
        raise ValueError("pilot K seeds must be run seeds of the v3 contract")
    for arm, engine in ARM_ENGINE.items():
        if dict(config["arms"][arm]["engine"]) != engine:
            raise ValueError(f"arm {arm} must set exactly {engine}")
    check = design["anchor"]["equivalence_check"]
    if check["dataset"] not in design["datasets"] or check["seed"] not in design["seeds"]:
        raise ValueError("the equivalence check must be a pilot dataset and seed")
    return PilotK(config_path, sha256_file(config_path), config, stage, root / "outputs" / config_path.stem)


# ---- fits -----------------------------------------------------------------------------------------


def permutation_seed(seed: int, fold: int) -> int:
    """K2: one fixed permutation per fold job, seeded as A6 of pilot P (R-226)."""

    return 1000 * seed + fold


def arm_adjust(arm: str, base: Callable[[Any], Any], seed: int, fold: int) -> Callable[[Any], Any]:
    """The v3 change (`base`), then the arm's one change."""

    from .models.capsprom_variants import CapsPromVariantConfig, vector_size

    engine = ARM_ENGINE.get(arm, {})

    def adjust(config: Any) -> Any:
        config = base(config)
        if arm == "K3":
            return dataclasses.replace(config, shift_augmentation=engine["shift_augmentation"])
        if arm == "K4":
            capsule = dataclasses.replace(config.capsule, stem_activation=engine["stem_activation"])
            return dataclasses.replace(config, capsule=capsule)
        if arm in ("K1", "K2"):
            variant = CapsPromVariantConfig(
                vector_size=vector_size(), vector_hidden=engine["vector_hidden"],
                vector_capsules=engine["vector_capsules"],
                permutation_seed=permutation_seed(seed, fold) if arm == "K2" else None,
            )  # fmt: skip
            return dataclasses.replace(config, model_name=engine["model_name"], capsprom_variant=variant)
        return config

    return adjust


def job_root(pilot: PilotK, arm: str, seed: int) -> Path:
    return pilot.output_root / ("check" if arm == "K0" else f"units/{arm}") / f"seed-{seed}"


def make_fit(pilot: PilotK, root: Path, dataset: str, arm: str, seed: int, fold: int, *, device: str,
             release_sha256: str | None) -> Any:  # fmt: skip
    """The v3 inner fit (`recon_inner_fit`'s `ReconFit`) of one arm, seed, and fold, in the pilot's folders."""

    base = pilot.stage.study.fit(root, device=device, release_sha256=release_sha256)
    return dataclasses.replace(
        base,
        output_dir=job_root(pilot, arm, seed),
        seed=seed,
        tracking_uri=f"sqlite:///{(pilot.output_root / 'mlflow.db').as_posix()}",
        experiment_name=str(pilot.config["contract"]["name"]),
        tags={**base.tags, "capsprom.pilot_config_sha256": pilot.sha256, "capsprom.pilot_arm": arm},
        adjust=arm_adjust(arm, training_adjust(pilot.stage.contract), seed, fold),
    )


def _fit_job(pilot: PilotK, root: Path, dataset: str, arm: str, seed: int, fold: int, *, device: str,
             release_sha256: str | None, fit_factory: Callable[..., Any]) -> dict[str, Any]:  # fmt: skip
    fit = fit_factory(pilot, root, dataset, arm, seed, fold, device=device, release_sha256=release_sha256)
    config = pilot.stage.locks[dataset]["config"]
    fit(config, dataset, fold)
    job_dir = fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
    result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    return {k: result.get(k) for k in ("best_epoch", "best_validation_mcc", "epochs_completed", "mlflow_run_id")}


# ---- plan and run ---------------------------------------------------------------------------------


def anchor_jobs(pilot: PilotK, root: Path) -> dict[tuple[str, int, int], Mapping[str, Any]]:
    """(dataset, seed, fold) -> completed v3 inner-fold job, for the pilot's datasets and seeds."""

    plan = json.loads((root / pilot.config["inputs"]["final_plan"]).read_text(encoding="utf-8"))
    jobs = {(j["dataset"], j["seed"], j["fold"]): j for j in plan["jobs"] if j["stage"] == "inner_fold"}
    wanted = [(d, s, f) for d in pilot.datasets for s in pilot.seeds for f in FOLDS]
    if any(k not in jobs or jobs[k]["status"] != "completed" for k in wanted):
        raise ValueError("the v3 plan lacks a completed inner-fold job for some dataset, seed, and fold")
    return {k: jobs[k] for k in wanted}


def prepare_plan(pilot: PilotK, root: Path) -> dict[str, Any]:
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
            {"key": f"{d}--{arm}--s{s}", "dataset_id": d, "arm": arm, "seed": s,
             "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
            for d in pilot.datasets for arm in TRAINED for s in pilot.seeds
        ],
    }  # fmt: skip
    pilot.output_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run(pilot: PilotK, root: Path, *, release_path: Path | None = None, limit: int | None = None,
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
        observed = _fit_job(pilot, root, check["dataset"], "K0", int(check["seed"]), int(check["fold"]), **kwargs)
        same = observed["best_epoch"] == check["expected"]["best_epoch"] and abs(
            float(observed["best_validation_mcc"]) - float(check["expected"]["best_validation_mcc"])) <= TIE  # fmt: skip
        check.update(status="passed" if same else "failed",
                     observed={k: observed[k] for k in ("best_epoch", "best_validation_mcc")})  # fmt: skip
        write_json_atomic(plan_path, plan)
    if check["status"] != "passed":
        raise RuntimeError("the K0 equivalence check failed: the anchor must be rerun under a new contract")
    pending = [u for u in plan["units"] if any(j["status"] != "completed" for j in u["jobs"].values())]
    for unit in pending[:limit]:
        for fold in FOLDS:
            job = unit["jobs"][f"fold{fold}"]
            if job["status"] == "completed":
                continue
            job.update(status="completed", **_fit_job(pilot, root, unit["dataset_id"], unit["arm"], int(unit["seed"]),
                                                      fold, **kwargs))  # fmt: skip
            write_json_atomic(plan_path, plan)
    return {"check": check["status"], "ran": [u["key"] for u in pending[:limit]]}


# ---- decision -------------------------------------------------------------------------------------


def _median_difference(pilot: PilotK, means: Mapping[tuple[str, str, int], float], dataset: str, arm: str,
                       reference: str) -> float | None:  # fmt: skip
    seeds = [s for s in pilot.seeds if (dataset, arm, s) in means and (dataset, reference, s) in means]
    if len(seeds) != len(pilot.seeds):
        return None
    return statistics.median(means[(dataset, arm, s)] - means[(dataset, reference, s)] for s in seeds)


def decide(pilot: PilotK, plan: Mapping[str, Any], anchor: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> dict[str, Any]:
    """The contract's rule per trained arm on completed units (K1 also against K2), with collapses,
    seed SDs, and best epochs."""

    delta = float(pilot.config["decision"]["delta_mcc"])
    jobs: dict[tuple[str, str, int], list[Mapping[str, Any]]] = {}
    for (dataset, seed, _), job in anchor.items():
        jobs.setdefault((dataset, "K0", seed), []).append(job)
    for unit in plan["units"]:
        if all(j["status"] == "completed" for j in unit["jobs"].values()):
            jobs[(unit["dataset_id"], unit["arm"], int(unit["seed"]))] = list(unit["jobs"].values())
    means = {k: statistics.fmean(float(j["best_validation_mcc"]) for j in v) for k, v in jobs.items()}
    collapses = {f"{a}/{d}": 0 for d in pilot.datasets for a in ARMS}
    for (dataset, arm, _), values in jobs.items():
        collapses[f"{arm}/{dataset}"] += sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in values)
    per_dataset: dict[str, Any] = {}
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
    arms: dict[str, Any] = {}
    for arm in TRAINED:
        differences = {d: _median_difference(pilot, means, d, arm, "K0") for d in pilot.datasets}
        if None in differences.values():
            arms[arm] = {"median_differences": differences, "helps": None}
            continue
        guard = {d: collapses[f"{arm}/{d}"] <= collapses[f"K0/{d}"] for d in pilot.datasets}
        up = [d for d, v in differences.items() if v >= delta - TIE]
        down = [d for d, v in differences.items() if v < -delta - TIE]
        helps = len(up) >= 2 and not down and all(guard.values())
        arms[arm] = {"median_differences": differences, "up": up, "down": down, "collapse_guard": guard}
        if arm == "K1":  # the gain must come from the vector's information: K1 - K2 >= +delta where K1 gains
            control = {d: _median_difference(pilot, means, d, "K1", "K2") for d in pilot.datasets}
            arms[arm]["k1_minus_k2"] = control
            if None in control.values():
                arms[arm]["helps"] = None
                continue
            helps = helps and all(control[d] >= delta - TIE for d in up)
        arms[arm]["helps"] = helps
    return {"delta_mcc": delta, "check": plan["check"], "arms": arms, "per_dataset": per_dataset,
            "collapses": collapses}  # fmt: skip
