"""Epoch-floor sensitivity of the local G1 and G3 final fits (contract
configs/epoch_floor_sensitivity_v1.yaml; owner decisions of 2026-11-29, R-313, R-315).

Strategy A stays the primary: each final fit trains for the selected epoch, the lower
median of its five fold best epochs. This sensitivity trains the same final fit for
max(selected epoch, K) epochs. K belongs to one unit (an execution contract: the G3
stage-3 contract or one of the three G1 contracts) and one dataset:

    loss_K(fold) = MCC(best epoch) - MCC(epoch max(best epoch, K)), on the fold's own
    inner validation curve; K is the largest value such that the median of loss_k over
    the dataset's 50 inner folds (10 seeds x 5 folds) is at most the tolerance for every
    k <= K, up to the maximum epoch count.

The inner folds stopped at best epoch + patience, so a curve may end before epoch K. The
rule is evaluated only while every fold covers the epoch it needs; when it would go on
past that horizon, the dataset is marked `needs_extension` and its 50 inner folds are
rerun with early stopping off, up to the maximum epoch count. Each unit's own training
path is reused (G3: `ReconFit`, rows shuffled by the run seed; G1: the canonical runner,
rows shuffled by seed 42), so the rerun reproduces the stored curve on every epoch the
two share; the driver checks that before using it.

Final fits whose floor equals the selected epoch are strategy-A fits already; they are
reused by hash and not trained again. No test file is read here, and no confirmatory
p-value is attached to the sensitivity (as for C, R-189).
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

import yaml

from .data.loading import sha256_file
from .state import write_json_atomic

Curve = Mapping[str, Any]  # {"best_epoch": int, "validation_mcc": [mcc per epoch, epoch 1 first]}
InnerRerun = Callable[[str, int, int], Curve]  # dataset, seed, fold -> full curve
FloorFit = Callable[[str, int, int, Mapping[str, Any]], Mapping[str, Any]]  # dataset, seed, epochs, provenance


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


# The rule ------------------------------------------------------------------------------


def floor_k(curves: Sequence[Curve], tolerance: float, maximum_epochs: int) -> dict[str, Any]:
    """K of one unit and dataset from its inner validation curves."""

    if not curves:
        raise ValueError("no inner fold curves")
    k = 1
    for candidate in range(2, maximum_epochs + 1):
        losses = []
        for curve in curves:
            best = int(curve["best_epoch"])
            mcc = curve["validation_mcc"]
            needed = max(best, candidate)
            if len(mcc) < needed:
                return {"k": k, "status": "needs_extension", "horizon": candidate}
            losses.append(float(mcc[best - 1]) - float(mcc[needed - 1]))
        if statistics.median(losses) > tolerance:
            return {"k": k, "status": "determined", "first_failing_k": candidate,
                    "median_loss_at_failure": statistics.median(losses)}  # fmt: skip
        k = candidate
    return {"k": k, "status": "determined", "first_failing_k": None, "median_loss_at_failure": None}


def floor_epochs(selected_epoch: int, k: int) -> int:
    return max(int(selected_epoch), int(k))


def curves_agree(stored: Sequence[float], rerun: Sequence[float]) -> bool:
    """A rerun without early stopping must reproduce every stored epoch exactly."""

    return len(rerun) >= len(stored) and list(rerun[: len(stored)]) == list(stored)


# Units ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Unit:
    name: str  # g3, g1_table2_ecoli, g1_table2_bacillus, g1_usual
    group: str  # G3 or G1
    contract: Path  # execution contract of the unit, relative to its run folder
    plan: Path  # strategy-A plan state, relative to its run folder
    datasets: tuple[str, ...]
    seeds: tuple[int, ...]
    maximum_epochs: int


@dataclass(frozen=True)
class Sensitivity:
    path: Path
    sha256: str
    contract: Mapping[str, Any]
    tolerance: float
    units: Mapping[str, Unit]
    rule_sha256: str  # the rule, measurement, and units blocks: records stay valid across status edits

    def gate(self, gate: str, release_path: Path | None) -> str | None:
        from .recon_global import _gate

        if self.contract["execution_gates"].get("owner_contract_approval") is not True:
            raise ValueError("the sensitivity contract is not approved in design")
        return _gate(self.contract, gate, release_path, "sensitivity_contract_sha256", self.sha256)

    def output_root(self, root: Path, unit: str) -> Path:
        return root / "outputs" / self.path.stem / unit


def load_sensitivity(contract_path: Path, root: Path) -> Sensitivity:
    """Load the contract and check the pins that live in this checkout."""

    contract = _load(contract_path)
    for pin in contract["inherits"]:
        if sha256_file(root / pin["path"]) != pin["sha256"]:
            raise ValueError(f"pinned file hash differs from the sensitivity contract: {pin['path']}")
    rule = contract["rule"]
    units = {}
    for name, spec in contract["units"].items():
        units[name] = Unit(
            name=name,
            group=spec["group"],
            contract=Path(spec["execution_contract"]),
            plan=Path(spec["strategy_a_plan"]),
            datasets=tuple(spec["datasets"]),
            seeds=tuple(int(seed) for seed in rule["seeds"]),
            maximum_epochs=int(rule["maximum_epochs"]),
        )
    import hashlib

    payload = {key: contract[key] for key in ("rule", "measurement", "units")}
    rule_sha256 = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    return Sensitivity(contract_path, sha256_file(contract_path), contract, float(rule["tolerance"]), units, rule_sha256)


def _strategy_a_jobs(unit: Unit, root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    plan = json.loads((root / unit.plan).read_text(encoding="utf-8"))
    name = lambda job: job.get("dataset") or job["dataset_id"]  # noqa: E731  (G3 and G1 plans)
    inner = [{**job, "dataset": name(job)} for job in plan["jobs"] if job["stage"] == "inner_fold"]
    final = [{**job, "dataset": name(job)} for job in plan["jobs"] if job["stage"] == "final_fit"]
    return inner, final


def _state_path(unit: Unit, root: Path, job: Mapping[str, Any], locks: Mapping[str, Any] | None) -> Path:
    dataset, seed, fold = job["dataset"], job["seed"], job["fold"]
    if unit.group == "G3":
        from .recon_global import config_key

        key = config_key(locks[dataset]["config"])
        return root / "outputs" / "capsprom_g3_local_final_v1" / "epochs" / f"seed-{seed}" / "jobs" / key / dataset / f"fold-{fold}" / "state.json"
    output_dir = root / unit.plan.parent
    return output_dir / "jobs" / dataset / f"seed-{seed}" / f"fold-{fold}" / "state.json"


def collect_curves(sensitivity: Sensitivity, unit_name: str, root: Path) -> dict[str, Any]:
    """Read the stored inner validation curves of one unit from its run folder (read only)."""

    unit = sensitivity.units[unit_name]
    locks = None
    if unit.group == "G3":
        stage = _load(root / unit.contract)
        locks = json.loads((root / stage["inherits"]["lock_record"]).read_text(encoding="utf-8"))["datasets"]
    plan = json.loads((root / unit.plan).read_text(encoding="utf-8"))
    plan_contract = plan.get("contract_sha256") or plan.get("protocol_sha256")
    if plan_contract != sha256_file(root / unit.contract):
        raise ValueError(f"the strategy-A plan of {unit_name} belongs to another execution contract")
    inner, _ = _strategy_a_jobs(unit, root)
    curves: dict[str, list[dict[str, Any]]] = {dataset: [] for dataset in unit.datasets}
    for job in inner:
        if job["dataset"] not in curves:
            continue
        if job["status"] != "completed":
            raise ValueError(f"inner fold not completed: {job['dataset']} seed {job['seed']} fold {job['fold']}")
        state = json.loads(_state_path(unit, root, job, locks).read_text(encoding="utf-8"))
        if int(state["best_epoch"]) != int(job["best_epoch"]):
            raise ValueError(f"stored state and plan disagree on the best epoch: {job['dataset']} {job['seed']} {job['fold']}")
        curves[job["dataset"]].append({
            "seed": job["seed"], "fold": job["fold"], "best_epoch": int(state["best_epoch"]),
            "validation_mcc": [float(item["validation_mcc"]) for item in state["history"]],
        })  # fmt: skip
    for dataset, items in curves.items():
        if len(items) != len(unit.seeds) * 5:
            raise ValueError(f"{dataset} has {len(items)} inner folds, not {len(unit.seeds) * 5}")
    return {"schema_version": 1, "unit": unit_name, "rule_sha256": sensitivity.rule_sha256,
            "execution_contract_sha256": plan_contract, "source": "state.json of each strategy-A inner fold",
            "selected_epochs": selected_epochs(unit, root), "curves": curves}  # fmt: skip


def k_record(sensitivity: Sensitivity, unit_name: str, curves: Mapping[str, Any], *, curves_sha256: str,
             extended: Mapping[str, Any] | None = None, measurement_sha256: str | None = None) -> dict[str, Any]:  # fmt: skip
    """K per dataset of one unit, the floor epochs per seed, and which datasets need reruns."""

    unit = sensitivity.units[unit_name]
    if curves["unit"] != unit_name or curves["rule_sha256"] != sensitivity.rule_sha256:
        raise ValueError("the curves record belongs to another unit or contract")
    selected = curves["selected_epochs"]
    datasets = {}
    for dataset in unit.datasets:
        items = (extended or {}).get(dataset) or curves["curves"][dataset]
        result = floor_k(items, sensitivity.tolerance, unit.maximum_epochs)
        epochs = {str(seed): floor_epochs(selected[dataset][str(seed)], result["k"]) for seed in unit.seeds}
        changed = sum(epochs[str(seed)] != selected[dataset][str(seed)] for seed in unit.seeds)
        datasets[dataset] = {**result, "source": "rerun_without_early_stopping" if extended and dataset in extended else "strategy_a_inner_folds",
                             "selected_epochs": {str(s): selected[dataset][str(s)] for s in unit.seeds},
                             "floor_epochs": epochs, "changed_final_fits": changed}  # fmt: skip
    return {"schema_version": 1, "unit": unit_name, "rule_sha256": sensitivity.rule_sha256,
            "tolerance": sensitivity.tolerance, "maximum_epochs": unit.maximum_epochs, "curves_sha256": curves_sha256,
            "execution_contract_sha256": curves["execution_contract_sha256"],
            **({"measurement_plan_sha256": measurement_sha256} if measurement_sha256 else {}),
            "datasets": datasets, "needs_extension": [d for d, item in datasets.items() if item["status"] == "needs_extension"]}  # fmt: skip


def selected_epochs(unit: Unit, root: Path) -> dict[str, dict[str, int]]:
    _, final = _strategy_a_jobs(unit, root)
    out: dict[str, dict[str, int]] = {}
    for job in final:
        if job["dataset"] in unit.datasets:
            out.setdefault(job["dataset"], {})[str(job["seed"])] = int(job["selected_epoch"])
    return out


# Plan of one unit ----------------------------------------------------------------------


def load_or_create_plan(sensitivity: Sensitivity, unit_name: str, root: Path, provisional: Mapping[str, Any]) -> dict[str, Any]:
    path = sensitivity.output_root(root, unit_name) / "plan_state.json"
    if path.exists():
        plan = json.loads(path.read_text(encoding="utf-8"))
        if plan["sensitivity_contract_sha256"] != sensitivity.sha256:
            raise ValueError("the plan state belongs to another sensitivity contract")
        return plan
    if provisional["unit"] != unit_name or provisional["rule_sha256"] != sensitivity.rule_sha256:
        raise ValueError("the provisional K record belongs to another unit or rule")
    unit = sensitivity.units[unit_name]
    jobs = [{"stage": "measure", "dataset": d, "seed": s, "fold": f, "status": "pending", "attempts": 0, "error": None}
            for d in provisional["needs_extension"] for s in unit.seeds for f in range(5)]  # fmt: skip
    plan = {"schema_version": 1, "unit": unit_name, "sensitivity_contract_sha256": sensitivity.sha256,
            "provisional_k": provisional, "test_partitions_read": False, "jobs": jobs}  # fmt: skip
    write_json_atomic(path, plan)
    return plan


def run_measurement(sensitivity: Sensitivity, unit_name: str, root: Path, plan: dict[str, Any], stored: Mapping[str, Any],
                    rerun: InnerRerun, *, max_fits: int | None = None) -> dict[str, Any]:  # fmt: skip
    """Rerun the inner folds of the datasets that need extension; stop at the first failure."""

    path = sensitivity.output_root(root, unit_name) / "plan_state.json"
    index = {(c["seed"], c["fold"], d): c for d, items in stored["curves"].items() for c in items}
    done = 0
    for job in plan["jobs"]:
        if job["stage"] != "measure" or job["status"] == "completed":
            continue
        if max_fits is not None and done >= max_fits:
            break
        job["attempts"] += 1
        write_json_atomic(path, plan)
        try:
            curve = rerun(job["dataset"], job["seed"], job["fold"])
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(path, plan)
            raise
        old = index[(job["seed"], job["fold"], job["dataset"])]
        job.update(status="completed", error=None, best_epoch=int(curve["best_epoch"]),
                   validation_mcc=list(curve["validation_mcc"]),
                   agrees_with_stored_curve=curves_agree(old["validation_mcc"], curve["validation_mcc"]))  # fmt: skip
        write_json_atomic(path, plan)
        done += 1
    return plan


def extended_curves(plan: Mapping[str, Any], stored: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Rerun curves per dataset; refuses an incomplete or disagreeing measurement."""

    out: dict[str, list[dict[str, Any]]] = {}
    for job in plan["jobs"]:
        if job["stage"] != "measure":
            continue
        if job["status"] != "completed":
            raise ValueError("the measurement is not complete")
        if not job["agrees_with_stored_curve"]:
            raise ValueError(f"rerun curve differs from the stored one: {job['dataset']} seed {job['seed']} fold {job['fold']}")
        stored_best = next(c["best_epoch"] for c in stored["curves"][job["dataset"]] if (c["seed"], c["fold"]) == (job["seed"], job["fold"]))
        out.setdefault(job["dataset"], []).append(
            {"seed": job["seed"], "fold": job["fold"], "best_epoch": stored_best, "validation_mcc": job["validation_mcc"]}
        )  # fmt: skip
    return out


def add_final_jobs(sensitivity: Sensitivity, unit_name: str, root: Path, plan: dict[str, Any], final_k: Mapping[str, Any],
                   final_k_sha256: str, strategy_a_final: Iterable[Mapping[str, Any]]) -> dict[str, Any]:  # fmt: skip
    """One floor job per dataset and seed: reuse the strategy-A fit when the floor equals it."""

    if any(job["stage"] == "floor_fit" for job in plan["jobs"]):
        if plan["final_k_sha256"] != final_k_sha256:
            raise ValueError("the floor jobs were planned from another K record")
        return plan
    if final_k["needs_extension"]:
        raise ValueError("K is not determined for every dataset")
    a = {(job["dataset"], int(job["seed"])): job for job in strategy_a_final}
    for dataset, item in final_k["datasets"].items():
        for seed, epochs in item["floor_epochs"].items():
            job_a = a[(dataset, int(seed))]
            if job_a["status"] != "completed_final_fit_training":
                raise ValueError(f"strategy-A final fit not completed: {dataset} seed {seed}")
            reuse = epochs == int(job_a["selected_epoch"])
            plan["jobs"].append({
                "stage": "floor_fit", "dataset": dataset, "seed": int(seed), "epochs": epochs, "k": item["k"],
                "selected_epoch": int(job_a["selected_epoch"]),
                "status": "reused_strategy_a" if reuse else "pending", "attempts": 0, "error": None,
                **({"checkpoint_sha256": job_a["checkpoint_sha256"]} if reuse else {}),
            })  # fmt: skip
    if final_k["unit"] != unit_name or final_k["rule_sha256"] != sensitivity.rule_sha256:
        raise ValueError("the K record belongs to another unit or contract")
    plan["final_k_sha256"] = final_k_sha256
    write_json_atomic(sensitivity.output_root(root, unit_name) / "plan_state.json", plan)
    return plan


def run_floor_fits(sensitivity: Sensitivity, unit_name: str, root: Path, plan: dict[str, Any], fit: FloorFit,
                   *, release_sha256: str | None = None, max_fits: int | None = None) -> dict[str, Any]:  # fmt: skip
    path = sensitivity.output_root(root, unit_name) / "plan_state.json"
    done = 0
    for job in plan["jobs"]:
        if job["stage"] != "floor_fit" or job["status"] != "pending":
            continue
        if max_fits is not None and done >= max_fits:
            break
        job["attempts"] += 1
        write_json_atomic(path, plan)
        provenance = {"rule": "max(lower_median_fold_best_epoch, K)", "selected_epoch": job["selected_epoch"], "k": job["k"],
                      "final_k_sha256": plan["final_k_sha256"], "sensitivity_contract_sha256": sensitivity.sha256}  # fmt: skip
        try:
            result = fit(job["dataset"], job["seed"], job["epochs"], provenance)
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(path, plan)
            raise
        job.update({**dict(result), "status": "completed_floor_fit", "error": None,
                    **({"release_sha256": release_sha256} if release_sha256 else {})})  # fmt: skip
        write_json_atomic(path, plan)
        done += 1
    return plan


# Training paths of the two groups ------------------------------------------------------


def g3_paths(sensitivity: Sensitivity, unit_name: str, root: Path, *, device: str, release_sha256: str | None) -> tuple[InnerRerun, FloorFit]:
    """G3: the stage-3 training path (`ReconFit` and `recon_final_fit`) with early stopping off."""

    from . import g3_final
    from .recon_global import config_key

    unit = sensitivity.units[unit_name]
    stage = g3_final.load_final_stage(root / unit.contract, root)
    out = sensitivity.output_root(root, unit_name)
    base = stage.study.fit(root, device=device, release_sha256=release_sha256)
    if int(base.training["maximum_epochs"]) != unit.maximum_epochs:
        raise ValueError("the stage-3 epoch ceiling differs from the sensitivity contract")
    no_stop = {**base.training, "patience": unit.maximum_epochs}

    def rerun(dataset: str, seed: int, fold: int) -> Curve:
        config = stage.locks[dataset]["config"]
        fit = replace(base, training=no_stop, seed=seed, output_dir=out / "measure" / f"seed-{seed}",
                      tracking_uri=f"sqlite:///{(out / 'mlflow.db').as_posix()}",
                      experiment_name=f"{sensitivity.path.stem}-{unit_name}-measure-seed-{seed}",
                      tags={**base.tags, "capsprom.sensitivity_contract_sha256": sensitivity.sha256})  # fmt: skip
        fit(config, dataset, fold)
        state = json.loads((fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}" / "state.json").read_text(encoding="utf-8"))
        return {"best_epoch": int(state["best_epoch"]), "validation_mcc": [float(h["validation_mcc"]) for h in state["history"]]}

    floor_stage = replace(stage, output_root=out / "floor")
    final = g3_final.recon_final_fit(floor_stage, root, device=device, release_sha256=release_sha256)

    def floor_fit(dataset: str, seed: int, epochs: int, provenance: Mapping[str, Any]) -> Mapping[str, Any]:
        return final(stage.locks[dataset]["config"], dataset, seed, epochs, provenance)

    return rerun, floor_fit


def g1_paths(sensitivity: Sensitivity, unit_name: str, root: Path, *, device: str, release_sha256: str | None) -> tuple[InnerRerun, FloorFit]:
    """G1: the canonical runner's data and training configuration with early stopping off."""

    import mlflow
    from mlflow import MlflowClient

    from .canonical_neural import (_canonical_training_config, _data_config, _get_or_create_experiment,
                                   _get_or_create_mlflow_run, _read_fold_assignments)  # fmt: skip
    from .data.loading import read_dataset
    from .neural_training import run_fixed_epoch_training, run_training_with_validation
    from .tracking import log_run_environment

    unit = sensitivity.units[unit_name]
    raw = _load(root / unit.contract)
    raw = {**raw, "training": {**raw["training"], "device": device}}
    if int(raw["training"]["maximum_epochs"]) != unit.maximum_epochs:
        raise ValueError("the G1 epoch ceiling differs from the sensitivity contract")
    no_stop = {**raw, "training": {**raw["training"], "patience": unit.maximum_epochs}}
    plan = json.loads((root / unit.plan).read_text(encoding="utf-8"))
    output_dir = root / unit.plan.parent
    datasets = {item["dataset_id"]: item for item in plan["datasets"]}
    out = sensitivity.output_root(root, unit_name)
    tags = {"capsprom.sensitivity_contract_sha256": sensitivity.sha256, "capsprom.execution_contract_sha256": plan["protocol_sha256"],
            **({"capsprom.release_sha256": release_sha256} if release_sha256 else {})}  # fmt: skip

    def rows(dataset: str):
        item = datasets[dataset]
        train_path, manifest = root / item["train_path"], output_dir / item["fold_manifest"]
        if sha256_file(train_path) != item["train_sha256"] or sha256_file(manifest) != item["fold_manifest_sha256"]:
            raise ValueError(f"training file or fold manifest of {dataset} changed")
        return read_dataset(train_path, _data_config(train_path, raw), max_samples=None), manifest, item

    def run_id(experiment: str, key: str, role: str) -> tuple[Any, str]:
        mlflow.set_tracking_uri(f"sqlite:///{(out / 'mlflow.db').as_posix()}")
        client = MlflowClient()
        experiment_id = _get_or_create_experiment(client, experiment, None)
        rid = _get_or_create_mlflow_run(client, experiment_id, run_name=key, identity_tag="capsprom.fit_key",
                                        identity_value=key, extra_tags={"capsprom.run_role": role, **tags})  # fmt: skip
        log_run_environment(client, rid, device)
        return client, rid

    def rerun(dataset: str, seed: int, fold: int) -> Curve:
        split, manifest, item = rows(dataset)
        assignments = _read_fold_assignments(manifest)
        held = [assignments[row_id] == fold for row_id in split.row_ids]
        job_dir = out / "measure" / dataset / f"seed-{seed}" / f"fold-{fold}"
        config = _canonical_training_config(no_stop, seed, job_dir)
        client, rid = run_id(f"{sensitivity.path.stem}-{unit_name}-measure", f"{dataset}/seed-{seed}/fold-{fold}", "measure")
        result = run_training_with_validation(
            [x for x, h in zip(split.sequences, held) if not h], [y for y, h in zip(split.labels, held) if not h],
            [x for x, h in zip(split.sequences, held) if h], [y for y, h in zip(split.labels, held) if h],
            config, item["fold_manifest_sha256"], fold,
        )  # fmt: skip
        client.log_metric(rid, "best_epoch", float(result.best_epoch))
        client.set_terminated(rid, status="FINISHED")
        state = json.loads(config.state_path.read_text(encoding="utf-8"))
        return {"best_epoch": int(state["best_epoch"]), "validation_mcc": [float(h["validation_mcc"]) for h in state["history"]]}

    def floor_fit(dataset: str, seed: int, epochs: int, provenance: Mapping[str, Any]) -> Mapping[str, Any]:
        split, _, item = rows(dataset)
        job_dir = out / "floor" / dataset / f"seed-{seed}"
        config = _canonical_training_config(raw, seed, job_dir)
        client, rid = run_id(f"{sensitivity.path.stem}-{unit_name}-floor", f"{dataset}/seed-{seed}/floor-fit", "floor_fit")
        checkpoint = run_fixed_epoch_training(split.sequences, split.labels, config, epochs=epochs,
                                              selection_provenance={**dict(provenance), "fold_manifest_sha256": item["fold_manifest_sha256"]})  # fmt: skip
        client.set_terminated(rid, status="FINISHED")
        return {"checkpoint_sha256": sha256_file(checkpoint), "training_state_sha256": sha256_file(config.state_path),
                "training_rows": len(split.labels), "run_id": rid}  # fmt: skip

    return rerun, floor_fit
