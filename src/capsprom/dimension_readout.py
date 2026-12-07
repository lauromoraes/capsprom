"""Readout of the capsule-dimension search of T0 (configs/efficient_capsprom_dimension_readout_v1.yaml;
R-648, R-649, R-650).

Two arms are refit with seeds 42 to 44 on the five inner folds of each dataset, on one host: D, the
rule-B lock of the dimension study, and E, the Efficient study lock (R-450). Each fold job is the fit
of the arm's own study (`EfficientStudy.fit`) with the unit's seed, so the arms differ only in their
lock. The plan keeps one lock per (dataset, arm), with `output_dim` where the arm's space searched
it, so this module has its own small plan and unit runner in the form of `capsprom.modeling_pilot_q`.
A dataset whose two locks are equal runs E only (R5). `reading` applies the contract's parsimony
reading and screen summary, which promote nothing; `degenerate_refit` and `degenerate_search` give
the M-20f rates; `norms` repeats the pilot Y measurement at each fold job's best checkpoint.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .efficient_local import EfficientStudy, load_efficient_study
from .final_fit_pilot import FOLDS, check_pilot_release
from .g3_local import check_materialized
from .modeling_pilot_q import LOCK_KEYS, fit_config, unit_key
from .recon_global import ReconFit, config_key, materialized_files
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

ARMS = ("D", "E")
PINS = ("study_contract", "search_release", "lock_record", "comparator_study_contract", "comparator_lock_record")
STUDY_KEY = {"D": "study_contract", "E": "comparator_study_contract"}
RECORD_KEY = {"D": "lock_record", "E": "comparator_lock_record"}
TIE = 1e-12


@dataclass(frozen=True)
class DimensionReadout:
    path: Path
    sha256: str
    config: Mapping[str, Any]
    studies: Mapping[str, EfficientStudy]  # arm -> its study
    locks: Mapping[str, Mapping[str, Mapping[str, Any]]]  # dataset -> arm -> lock configuration
    records: Mapping[str, Mapping[str, Any]]  # arm -> lock record
    output_root: Path

    def gate(self, release_path: Path | None) -> str | None:
        if self.config["execution_gates"].get("training_enabled") is True:
            return None
        if release_path is None:
            raise ValueError("readout training is blocked by the contract and no release was given")
        return check_pilot_release(release_path, self.sha256)

    def identical(self, dataset: str) -> bool:
        """R5: the two locks agree on every axis, output_dim at the E space's fixed value included."""

        if self.studies["D"].model_name != self.studies["E"].model_name:
            return False  # the T3 readout compares two models; equal axes are still different arms
        fixed = dict(self.studies["E"].space().fixed_axes).get("output_dim")
        d, e = self.locks[dataset]["D"], self.locks[dataset]["E"]
        return {**d, "output_dim": d.get("output_dim", fixed)} == {**e, "output_dim": e.get("output_dim", fixed)}

    def arms_of(self, dataset: str) -> tuple[str, ...]:
        return ("E",) if self.identical(dataset) else ARMS


def _lock(config: Mapping[str, Any]) -> dict[str, Any]:
    return {key: config[key] for key in (*LOCK_KEYS, "output_dim") if key in config}


def load_dimension_readout(config_path: Path, root: Path) -> DimensionReadout:
    """Load the contract; check its pins, both studies and lock records, the trials, and the counts."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    if inputs["lock_record_sha256"] is None:
        raise ValueError("the D lock record is pending; fill it from the returned search report first")
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the readout contract: {inputs[key]}")
    studies = {arm: load_efficient_study(root / inputs[STUDY_KEY[arm]], root) for arm in ARMS}
    entries = config["design"]["datasets"]
    if any([e["dataset_id"] for e in entries] != list(study.datasets) for study in studies.values()):
        raise ValueError("the readout datasets must be those of both studies, in their order")
    records = {arm: json.loads((root / inputs[RECORD_KEY[arm]]).read_text(encoding="utf-8")) for arm in ARMS}
    for arm in ARMS:
        if records[arm]["study_contract_sha256"] != studies[arm].sha256 or records[arm]["model"] != studies[arm].model_name:
            raise ValueError(f"the {arm} lock record belongs to another study or model")
    if records["D"]["search_release_sha256"] != inputs["search_release_sha256"]:
        raise ValueError("the D lock record comes from another search release")
    locks: dict[str, dict[str, dict[str, Any]]] = {}
    for entry in entries:
        dataset = entry["dataset_id"]
        locks[dataset] = {}
        for arm in ARMS:
            lock = records[arm]["datasets"][dataset]
            if lock["trial"] != entry[f"lock_trial_{arm}"]:
                raise ValueError(f"{arm} lock trial of {dataset} differs from its lock record")
            if studies[arm].space().parameter_count(lock["config"]) != lock["parameters"]:
                raise ValueError(f"parameter count of the {dataset} {arm} lock differs from its lock record")
            if lock["parameters"] != config["parameter_counts"][dataset][arm]:
                raise ValueError(f"parameter count of the {dataset} {arm} lock differs from the readout contract")
            locks[dataset][arm] = _lock(lock["config"])
    return DimensionReadout(config_path, sha256_file(config_path), config, studies, locks, records,
                            root / "outputs" / config_path.stem)


def materialized_inputs(readout: DimensionReadout, root: Path) -> dict[str, dict[str, str]]:
    """The searches' training files, checked against both studies' materialization record."""

    for study in readout.studies.values():
        check_materialized(study, root)
    return {d: materialized_files(readout.studies["D"].training_contract, root, d) for d in readout.locks}


def prepare_plan(readout: DimensionReadout, files: Mapping[str, Mapping[str, str]], output_dir: Path) -> dict[str, Any]:
    """Pin the contract, both locks, and each dataset's materialized files in a new plan."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a readout plan is never rebuilt")
    datasets = [{"dataset_id": d, "locks": {arm: dict(lock) for arm, lock in readout.locks[d].items()},
                 "identical": readout.identical(d), "files": dict(files[d])} for d in readout.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in readout.arms_of(d["dataset_id"]) for seed in readout.config["design"]["seeds"]
    ]
    plan = {"config_sha256": readout.sha256, "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def make_fit(readout: DimensionReadout, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any],
             output_dir: Path, *, release_sha256: str | None = None, device: str | None = None) -> ReconFit:
    """The fit of the unit's arm study with the unit's seed, its own job folder, and the readout's MLflow store."""

    dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    fit = readout.studies[unit["arm"]].fit(root, device=device or str(readout.config["design"]["host"]["device"]),
                                           release_sha256=release_sha256)
    return dataclasses.replace(
        fit,
        output_dir=output_dir / "units" / unit["key"],
        datasets={unit["dataset_id"]: dataset["files"]},
        seed=int(unit["seed"]),
        tracking_uri=f"sqlite:///{(output_dir / 'mlflow.db').as_posix()}",
        experiment_name=str(readout.config["contract"]["name"]),
        tags={**fit.tags, "capsprom.readout_config_sha256": readout.sha256, "capsprom.pilot_arm": unit["arm"]},
    )


def _job_dir(fit: ReconFit, config: Mapping[str, Any], dataset: str, fold: int) -> Path:
    return fit.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"


def run_unit(readout: DimensionReadout, root: Path, output_dir: Path, key: str, *, release_path: Path | None = None,
             fit_factory: Callable[..., Any] = make_fit, device: str | None = None) -> dict[str, Any]:
    """Run the pending fold jobs of one (dataset, arm, seed) unit; the plan is rewritten after each."""

    release_sha256 = readout.gate(release_path)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != readout.sha256:
        raise ValueError("readout plan and config hashes differ")
    unit = next(item for item in plan["units"] if item["key"] == key)
    dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    lock = dataset["locks"][unit["arm"]]
    if lock != dict(readout.locks[unit["dataset_id"]][unit["arm"]]):
        raise ValueError("the plan's lock differs from the readout contract")
    fit = fit_factory(readout, root, plan, unit, output_dir, release_sha256=release_sha256, device=device)
    config = fit_config(lock, unit["arm"], int(unit["seed"]))
    for fold in FOLDS:
        name = f"fold{fold}"
        if unit["jobs"][name]["status"] == "completed":
            continue
        fit(config, unit["dataset_id"], fold)
        result = json.loads((_job_dir(fit, config, unit["dataset_id"], fold) / "result.json").read_text(encoding="utf-8"))
        unit["jobs"][name].update({
            "status": "completed", "best_epoch": result["best_epoch"],
            "best_validation_mcc": result["best_validation_mcc"], "epochs_completed": result["epochs_completed"],
            "mlflow_run_id": result.get("mlflow_run_id"),
        })  # fmt: skip
        write_json_atomic(plan_path, plan)
    return unit


def run_queue(readout: DimensionReadout, root: Path, output_dir: Path, *, release_path: Path | None = None,
              limit: int | None = None, fit_factory: Callable[..., Any] = make_fit,
              device: str | None = None) -> list[str]:
    """Run pending units in plan order (dataset, arm, seed)."""

    readout.gate(release_path)
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    pending = [u["key"] for u in plan["units"] if any(job["status"] != "completed" for job in u["jobs"].values())]
    for key in pending[:limit]:
        run_unit(readout, root, output_dir, key, release_path=release_path, fit_factory=fit_factory, device=device)
    return pending[:limit]


# ---- readings -----------------------------------------------------------------------------------


def _means(plan: Mapping[str, Any], seeds: tuple[int, ...]) -> dict[tuple[str, str, int], float]:
    """Mean best validation MCC over five folds of each completed unit with a seed in `seeds`."""

    return {(u["dataset_id"], u["arm"], int(u["seed"])):
            statistics.fmean(float(u["jobs"][f"fold{k}"]["best_validation_mcc"]) for k in FOLDS)
            for u in plan["units"]
            if int(u["seed"]) in seeds and all(j["status"] == "completed" for j in u["jobs"].values())}  # fmt: skip


def _read(plan: Mapping[str, Any], readout: DimensionReadout, seeds: tuple[int, ...]) -> dict[str, Any]:
    delta, counts = float(readout.config["reading"]["delta_mcc"]), readout.config["parameter_counts"]
    means, datasets = _means(plan, seeds), {}
    for dataset in readout.locks:
        if readout.identical(dataset):
            datasets[dataset] = {"identical": True, "median_difference": 0.0, "parsimony": False}
            continue
        pairs = [(means.get((dataset, "D", s)), means.get((dataset, "E", s))) for s in seeds]
        median = None if any(d is None or e is None for d, e in pairs) else statistics.median(d - e for d, e in pairs)
        datasets[dataset] = {
            "identical": False,
            "median_difference": median,
            "parsimony": median is not None and median >= -delta - TIE and counts[dataset]["D"] < counts[dataset]["E"],
        }
    medians = [v["median_difference"] for v in datasets.values()]
    if any(m is None for m in medians):
        summary = "incomplete"
    elif sum(v["parsimony"] for v in datasets.values()) >= 2 and all(m >= -delta - TIE for m in medians):
        summary = "positive"
    else:
        summary = "exploratory_null"
    return {"seeds": list(seeds), "datasets": datasets, "screen_summary": summary}


def degenerate_refit(plan: Mapping[str, Any]) -> dict[str, dict[str, dict[str, float | int]]]:
    """M-20f: share of completed fold jobs with best validation MCC below 0.05, per dataset and arm."""

    scores: dict[str, dict[str, list[float]]] = {}
    for u in plan["units"]:
        done = [float(j["best_validation_mcc"]) for j in u["jobs"].values() if j["status"] == "completed"]
        scores.setdefault(u["dataset_id"], {}).setdefault(u["arm"], []).extend(done)
    return {d: {arm: {"fits": len(v), "rate": sum(x < COLLAPSE_MCC for x in v) / len(v) if v else None}
                for arm, v in arms.items()} for d, arms in scores.items()}  # fmt: skip


def degenerate_search(ledger: Mapping[str, Any]) -> dict[str, dict[str, float | int]]:
    """M-20f: share of completed fold fits below 0.05 per (d_in, d_out) cell of one search ledger."""

    cells: dict[str, list[float]] = {}
    for trial in ledger["trials"]:
        scores = cells.setdefault(f"i{trial['config']['primary_dim']}-o{trial['config']['output_dim']}", [])
        for folds in trial["fold_scores"].values():
            scores.extend(float(score) for score in folds.values())
    return {cell: {"fits": len(v), "rate": sum(x < COLLAPSE_MCC for x in v) / len(v) if v else None}
            for cell, v in sorted(cells.items())}  # a sampled cell without a completed fold keeps rate None


def reading(plan: Mapping[str, Any], readout: DimensionReadout) -> dict[str, Any]:
    """The primary and seed 43 to 44 readings, parameter ratios, reproduction checks, and degenerate fits."""

    counts = readout.config["parameter_counts"]
    reproduction: dict[str, dict[str, float]] = {}
    for u in plan["units"]:
        if int(u["seed"]) == 42 and all(j["status"] == "completed" for j in u["jobs"].values()):
            ledger = readout.records[u["arm"]]["datasets"][u["dataset_id"]]["lock_fold_scores"]
            reproduction.setdefault(u["arm"], {})[u["dataset_id"]] = max(
                abs(float(u["jobs"][f"fold{k}"]["best_validation_mcc"]) - float(ledger[str(k)])) for k in FOLDS
            )
    search = {}  # the dimension search ledgers, in the shared run folder
    for dataset in readout.locks:
        path = readout.studies["D"].ledger_path(dataset)
        if path.exists():
            search[dataset] = degenerate_search(json.loads(path.read_text(encoding="utf-8")))
    return {
        "primary": _read(plan, readout, tuple(readout.config["design"]["seeds"])),
        "sensitivity_seeds_43_44": _read(plan, readout, (43, 44)),
        "parameter_ratio_d_over_e": {d: counts[d]["D"] / counts[d]["E"] for d in readout.locks},
        "seed_42_reproduction_max_abs_difference": reproduction,
        "degenerate_fits": {"threshold": COLLAPSE_MCC, "refit": degenerate_refit(plan), "search": search},
        "parameter_counts": counts,
    }


def norms(readout: DimensionReadout, root: Path, plan: Mapping[str, Any], output_dir: Path, *,
          fit_factory: Callable[..., Any] = make_fit, device: str = "cpu") -> dict[str, Any]:
    """Per completed unit, from each fold's best checkpoint on that fold's validation rows: the median
    pre-squash norm and length, and the share of lengths above 0.95, per class capsule (pilot Y)."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .modeling_pilot_u import read_rows
    from .modeling_pilot_y import SATURATED, _norms
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    report: dict[str, Any] = {"saturated_length": SATURATED, "units": {}}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(readout, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["locks"][unit["arm"]], unit["arm"], int(unit["seed"]))
        pre, lengths = [], []
        for fold in FOLDS:
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                             _job_dir(fit, config, unit["dataset_id"], fold)))  # fmt: skip
            model = build_neural_model(settings)
            model.load_state_dict(torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"])
            model.eval()
            fold_pre, fold_lengths = _norms(model, [x for x, _, f in rows if f == fold])
            pre.append(fold_pre)
            lengths.append(fold_lengths)
        pre_all, lengths_all = torch.cat(pre), torch.cat(lengths)
        report["units"][unit["key"]] = {
            "rows": len(pre_all),
            **{f"class{j}": {"pre_squash_norm_median": float(pre_all[:, j].median()),
                             "length_median": float(lengths_all[:, j].median()),
                             "saturated_share": float((lengths_all[:, j] > SATURATED).float().mean())}
               for j in range(pre_all.shape[1])},
        }  # fmt: skip
    return report
