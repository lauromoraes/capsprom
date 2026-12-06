"""Pilot Z (configs/modeling_pilot_z_v1.yaml): noise-robust training loss for the G3 lock (R-675, R-684).

Each fold job is an inner-fold fit of the G3 refit v2 (`g3_final.recon_inner_fit`'s `ReconFit`, with
`training_adjust` of the v2 contract: F1 and twice the lock's rate) plus one change of the training
loss: Z1 label smoothing, Z2 small-loss trimming, Z3 a weight on intergenic negatives (the training
rows' `negative_family`, coded as training label 2; `neural_training._robust_capsule_loss`).
Validation rows keep their labels and the unweighted loss; no test file is read.

Z0 is not rerun: `decide` reads its fold results from the pinned v2 plan. `run` first reruns one
Z0 job (design.anchor.equivalence_check) and stops unless its best epoch and validation MCC equal
the plan's. The plan is rewritten atomically after each fold job; completed jobs are never rerun,
and an interrupted fit resumes from its own state file.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import statistics
from collections.abc import Callable, Mapping, Sequence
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
ARMS = ("Z0", "Z1", "Z2", "Z3")
TRAINED = ARMS[1:]
ARM_FIELDS = {  # engine fields each trained arm sets; every other field keeps the v2 value
    "Z1": ("label_smoothing",),
    "Z2": ("trim_fraction", "trim_start_epoch"),
    "Z3": ("intergenic_negative_weight",),
}
INTERGENIC = "negative_intergenic"


@dataclass(frozen=True)
class PilotZ:
    path: Path
    sha256: str
    config: Mapping[str, Any]
    stage: FinalStage  # the G3 refit v2 contract
    output_root: Path

    @property
    def datasets(self) -> list[str]:
        return list(self.config["design"]["datasets"])

    @property
    def seeds(self) -> list[int]:
        return [int(s) for s in self.config["design"]["seeds"]]

    def gate(self, release_path: Path | None) -> str | None:
        return _gate(self.config, GATE, release_path, "pilot_contract_sha256", self.sha256)


def load_pilot(config_path: Path, root: Path) -> PilotZ:
    """The contract, its pins (the v2 contract and plan), and its datasets, seeds, and arm values."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    for key in ("final_contract", "final_plan"):
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    stage = load_final_stage(root / inputs["final_contract"], root, check_ledgers=False)
    if training_adjust(stage.contract) is None or "class_bias" in stage.contract["changes_from_v1"]:
        raise ValueError("pilot Z trains under the G3 refit v2 change (F1, rate factor, no class bias)")
    design = config["design"]
    if list(design["arms"]) != list(ARMS):
        raise ValueError(f"pilot Z arms must be {ARMS}")
    if not set(design["datasets"]) <= set(stage.study.datasets):
        raise ValueError("pilot Z datasets must be datasets of the v2 contract")
    if not set(design["seeds"]) <= set(stage.seeds):
        raise ValueError("pilot Z seeds must be run seeds of the v2 contract")
    for arm, fields in ARM_FIELDS.items():
        if set(config["arms"][arm]["engine"]) != set(fields):
            raise ValueError(f"arm {arm} must set exactly {fields}")
    check = design["anchor"]["equivalence_check"]
    if check["dataset"] not in design["datasets"] or check["seed"] not in design["seeds"]:
        raise ValueError("the equivalence check must be a pilot dataset and seed")
    return PilotZ(config_path, sha256_file(config_path), config, stage, root / "outputs" / config_path.stem)


# ---- fits -----------------------------------------------------------------------------------------


def intergenic_row_ids(root: Path, files: Mapping[str, str]) -> set[str]:
    """Row ids (as `read_dataset` names them) of the intergenic negatives of a training file."""

    with (root / files["train_path"]).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if any(r["negative_family"] == INTERGENIC and r["label"] != "0" for r in rows):
        raise ValueError(f"an intergenic row is not a negative in {files['train_path']}")
    return {f"row-{n:09d}" for n, r in enumerate(rows, start=1) if r["negative_family"] == INTERGENIC}


def recode_intergenic(intergenic: set[str]) -> Callable[..., Any]:
    """`ReconFit.prepare_train` of Z3: intergenic training negatives get label 2 (y = 0, weighted)."""

    def prepare(rows: list[tuple[str, int, str]], config: Any):
        out = [(x, 2 if r in intergenic else y) for x, y, r in rows]
        share = sum(y == 2 for _, y in out) / len(out)
        return out, config, {"training_intergenic_share": share}

    return prepare


def arm_adjust(pilot: PilotZ, arm: str) -> Callable[[Any], Any]:
    """The v2 change, then the arm's loss fields."""

    base = training_adjust(pilot.stage.contract)
    engine = {} if arm == "Z0" else dict(pilot.config["arms"][arm]["engine"])

    def adjust(config: Any) -> Any:
        return dataclasses.replace(base(config), **engine)

    return adjust


def job_root(pilot: PilotZ, arm: str, seed: int) -> Path:
    return pilot.output_root / ("check" if arm == "Z0" else f"units/{arm}") / f"seed-{seed}"


def make_fit(pilot: PilotZ, root: Path, dataset: str, arm: str, seed: int, *, device: str,
             release_sha256: str | None) -> Any:  # fmt: skip
    """The v2 inner fit (`recon_inner_fit`'s `ReconFit`) of one arm and seed, in the pilot's folders."""

    base = pilot.stage.study.fit(root, device=device, release_sha256=release_sha256)
    fit = dataclasses.replace(
        base,
        output_dir=job_root(pilot, arm, seed),
        seed=seed,
        tracking_uri=f"sqlite:///{(pilot.output_root / 'mlflow.db').as_posix()}",
        experiment_name=str(pilot.config["contract"]["name"]),
        tags={**base.tags, "capsprom.pilot_config_sha256": pilot.sha256, "capsprom.pilot_arm": arm},
        adjust=arm_adjust(pilot, arm),
    )
    if arm == "Z3":
        fit = dataclasses.replace(fit, prepare_train=recode_intergenic(intergenic_row_ids(root, base.datasets[dataset])))
    return fit


def _fit_job(pilot: PilotZ, root: Path, dataset: str, arm: str, seed: int, fold: int, *, device: str,
             release_sha256: str | None, fit_factory: Callable[..., Any]) -> dict[str, Any]:  # fmt: skip
    fit = fit_factory(pilot, root, dataset, arm, seed, device=device, release_sha256=release_sha256)
    config = pilot.stage.locks[dataset]["config"]
    fit(config, dataset, fold)
    job_dir = fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
    result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    return {k: result.get(k) for k in ("best_epoch", "best_validation_mcc", "epochs_completed", "mlflow_run_id",
                                       "training_intergenic_share")}  # fmt: skip


# ---- plan and run ---------------------------------------------------------------------------------


def anchor_jobs(pilot: PilotZ, root: Path) -> dict[tuple[str, int, int], Mapping[str, Any]]:
    """(dataset, seed, fold) -> completed v2 inner-fold job, for the pilot's datasets and seeds."""

    plan = json.loads((root / pilot.config["inputs"]["final_plan"]).read_text(encoding="utf-8"))
    jobs = {(j["dataset"], j["seed"], j["fold"]): j for j in plan["jobs"] if j["stage"] == "inner_fold"}
    wanted = [(d, s, f) for d in pilot.datasets for s in pilot.seeds for f in FOLDS]
    if any(k not in jobs or jobs[k]["status"] != "completed" for k in wanted):
        raise ValueError("the v2 plan lacks a completed inner-fold job for some dataset, seed, and fold")
    return {k: jobs[k] for k in wanted}


def prepare_plan(pilot: PilotZ, root: Path) -> dict[str, Any]:
    plan_path = pilot.output_root / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    check = pilot.config["design"]["anchor"]["equivalence_check"]
    expected = anchor_jobs(pilot, root)[(check["dataset"], check["seed"], check["fold"])]
    plan = {
        "config_sha256": pilot.sha256,
        "final_plan_sha256": pilot.config["inputs"]["final_plan_sha256"],
        "check": {**check, "status": "pending",
                  "expected": {k: expected[k] for k in ("best_epoch", "best_validation_mcc")}},
        "units": [
            {"key": f"{d}--{arm}--s{s}", "dataset_id": d, "arm": arm, "seed": s,
             "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
            for d in pilot.datasets for arm in TRAINED for s in pilot.seeds
        ],
    }  # fmt: skip
    pilot.output_root.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def run(pilot: PilotZ, root: Path, *, release_path: Path | None = None, limit: int | None = None,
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
        observed = _fit_job(pilot, root, check["dataset"], "Z0", int(check["seed"]), int(check["fold"]), **kwargs)
        same = observed["best_epoch"] == check["expected"]["best_epoch"] and abs(
            float(observed["best_validation_mcc"]) - float(check["expected"]["best_validation_mcc"])) <= TIE  # fmt: skip
        check.update(status="passed" if same else "failed",
                     observed={k: observed[k] for k in ("best_epoch", "best_validation_mcc")})  # fmt: skip
        write_json_atomic(plan_path, plan)
    if check["status"] != "passed":
        raise RuntimeError("the Z0 equivalence check failed: the anchor must be rerun under a new contract")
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


def decide(pilot: PilotZ, plan: Mapping[str, Any], anchor: Mapping[tuple[str, int, int], Mapping[str, Any]]) -> dict[str, Any]:
    """The contract's rule per trained arm on completed units, with collapses and seed SDs."""

    design = pilot.config["decision"]
    delta = float(design["delta_mcc"])
    noisy = list(design["noisy_datasets"])
    jobs: dict[tuple[str, str, int], list[float]] = {}
    for (dataset, seed, _), job in anchor.items():
        jobs.setdefault((dataset, "Z0", seed), []).append(float(job["best_validation_mcc"]))
    for unit in plan["units"]:
        if all(j["status"] == "completed" for j in unit["jobs"].values()):
            jobs[(unit["dataset_id"], unit["arm"], int(unit["seed"]))] = [
                float(j["best_validation_mcc"]) for j in unit["jobs"].values()]  # fmt: skip
    means = {key: statistics.fmean(values) for key, values in jobs.items()}
    collapses = {f"{a}/{d}": 0 for d in pilot.datasets for a in ARMS}
    for (dataset, arm, _), values in jobs.items():
        collapses[f"{arm}/{dataset}"] += sum(v < COLLAPSE_MCC for v in values)
    per_dataset = {}
    for dataset in pilot.datasets:
        per_dataset[dataset] = {}
        for arm in ARMS:
            values = [means[(dataset, arm, s)] for s in pilot.seeds if (dataset, arm, s) in means]
            per_dataset[dataset][arm] = {"seeds": len(values), "median": statistics.median(values) if values else None,
                                         "sd": statistics.stdev(values) if len(values) > 1 else None}  # fmt: skip
    arms = {}
    for arm in TRAINED:
        differences = {}
        for dataset in pilot.datasets:
            seeds = [s for s in pilot.seeds if (dataset, arm, s) in means]
            differences[dataset] = (statistics.median(means[(dataset, arm, s)] - means[(dataset, "Z0", s)] for s in seeds)
                                    if len(seeds) == len(pilot.seeds) else None)  # fmt: skip
        if None in differences.values():
            arms[arm] = {"median_differences": differences, "helps": None}
            continue
        guard = {d: collapses[f"{arm}/{d}"] <= collapses[f"Z0/{d}"] for d in pilot.datasets}
        up = [d for d in noisy if differences[d] >= delta - TIE]
        down = [d for d, v in differences.items() if v < -delta - TIE]
        arms[arm] = {"median_differences": differences, "noisy_up": up, "down": down, "collapse_guard": guard,
                     "helps": len(up) >= 2 and not down and all(guard.values())}  # fmt: skip
    return {"delta_mcc": delta, "check": plan["check"], "arms": arms, "per_dataset": per_dataset,
            "collapses": collapses}  # fmt: skip


# ---- diagnostics ----------------------------------------------------------------------------------


def family_rates(labels: Sequence[int], families: Sequence[str], scores: Sequence[float]) -> dict[str, float]:
    """Positive recall and the false-positive rate of each negative family (positive only above 0.5)."""

    out = {}
    for name, keep in (("positive_recall", "positive"), ("fpr_cds", "negative_cds"), ("fpr_intergenic", INTERGENIC)):
        picked = [s > 0.5 for f, s in zip(families, scores) if f == keep]
        out[name] = sum(picked) / len(picked) if picked else float("nan")
    if any(f == "positive" and y != 1 for y, f in zip(labels, families)):
        raise ValueError("a positive-family row is not labeled 1")
    return out


def diagnose(pilot: PilotZ, root: Path, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Family rates per (dataset, arm), the mean over seeds and folds, from each fold's best checkpoint on
    that fold's validation rows only (Z0 from the v2 run folder)."""

    import numpy as np

    from .g3_seed_ensemble import checkpoint_predictor

    predict = checkpoint_predictor(pilot.stage)
    done = {(u["dataset_id"], u["arm"], int(u["seed"])) for u in plan["units"]
            if all(j["status"] == "completed" for j in u["jobs"].values())}  # fmt: skip
    report: dict[str, Any] = {}
    for dataset in pilot.datasets:
        files = pilot.stage.study.fit(root, device="cpu").datasets[dataset]
        with (root / files["train_path"]).open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        from .canonical_neural import _read_fold_assignments

        folds = _read_fold_assignments(root / files["fold_manifest"])
        fold_of = np.array([folds[f"row-{n:09d}"] for n in range(1, len(rows) + 1)])
        config = pilot.stage.locks[dataset]["config"]
        key = config_key(config)
        report[dataset] = {}
        for arm in ARMS:
            seeds = pilot.seeds if arm == "Z0" else [s for s in pilot.seeds if (dataset, arm, s) in done]
            rates = []
            for seed in seeds:
                base = pilot.stage.output_root / "epochs" if arm == "Z0" else pilot.output_root / "units" / arm
                for fold in FOLDS:
                    path = base / f"seed-{seed}" / "jobs" / key / dataset / f"fold-{fold}" / "best.pt"
                    valid = [r for r, f in zip(rows, fold_of) if f == fold]
                    scores = predict(path, config, seed, [r["sequence"] for r in valid])
                    rates.append(family_rates([int(r["label"]) for r in valid], [r["negative_family"] for r in valid],
                                              scores.tolist()))  # fmt: skip
            report[dataset][arm] = {k: statistics.fmean(r[k] for r in rates) for k in rates[0]} if rates else None
    return report
