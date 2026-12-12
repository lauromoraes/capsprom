"""Shift control of the PGCaps trio pilot (configs/pgcaps_shift_control_v1.yaml; R-917 to R-919).

W0s is pilot W's W0 trained with the engine's shift augmentation at 10 nt (pilot K's mechanism: each
training row of each batch moves by a uniform shift in -10..+10, vacated positions N), on the trio's
inner folds. W0's 75 fold jobs are reused from the pinned pilot W plan after one is rerun on the host
and matched within 1e-12. `diagnose` reads the widened shift test (-20..+20 nt) from every best
checkpoint of W0, W0s and the trio's PG1, PG2v5 and PG2pv5 on the fold's validation rows; `decide`
applies the contract's retention readings. No test row is read.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS, check_pilot_release
from .modeling_pilot_q import (LOCK_KEYS, PilotQ, _load, fit_config, make_fit, materialized_inputs, unit_key,
                               with_anchor)  # fmt: skip
from .modeling_pilot_u import _job_dir, rate_factor, read_rows
from .pgcaps_trio import build_model, pgcaps_job_diagnostics, w0_job_diagnostics
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

CONTRACT_SHA256 = "6226076176d2b158b0b85b36c8d9d1236b47b8187b55af7d9cf22f3c411bff12"  # R-919
ANCHOR_ARM, ARM = "W0", "W0s"
READ_ARMS = ("PG1", "PG2v5", "PG2pv5")  # the trio's kept checkpoints
TESTED = ("PG2v5", "PG2pv5")
SEEDS = (42, 43, 44, 45, 46)
TRAINING_SHIFT = 10
INSIDE, OUTSIDE = (-10, -5, 5, 10), (-20, -15, 15, 20)
TEST_SHIFTS = (-20, -15, -10, -5, 5, 10, 15, 20)
READ_DATASETS = ("cdbprom-chlamydophila-pneumoniae.orig-common-v1", "cnnprom-ecoli-sigma70.orig-common-v1")
ANCHOR_CHECK = {"dataset_id": READ_DATASETS[0], "seed": 42, "fold": 0}
UNPINNED_ON_HOST = ("trio_diagnostics",)  # read on the workstation only; checked where present
TIE = 1e-12


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the approved contract; check its hash, pins, arms, seeds and the G3 locks of its datasets."""

    sha = sha256_file(config_path)
    if sha != CONTRACT_SHA256:
        raise ValueError("the shift control contract differs from the approved one (R-919)")
    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        path = root / inputs[key]
        if not path.exists() and key in UNPINNED_ON_HOST:
            continue
        if sha256_file(path) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the shift control contract: {inputs[key]}")
    if list(config["design"]["arms"]) != [ANCHOR_ARM, ARM, *READ_ARMS] or tuple(config["design"]["seeds"]) != SEEDS:
        raise ValueError("the contract's arms or seeds differ from the runner's")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    locks = {
        entry["dataset_id"]: {k: record["datasets"][entry["dataset_id"]]["config"][k] for k in LOCK_KEYS}
        for entry in config["design"]["datasets"]
    }
    anchor = {"plan_state": inputs["anchor_plan"], "plan_state_sha256": inputs["anchor_plan_sha256"], "arm": ANCHOR_ARM}
    return PilotQ(config_path, sha, {**config, "anchor": anchor}, locks, root / "outputs" / config_path.stem)


def gate(pilot: PilotQ, release_path: Path | None) -> str:
    """Every training step needs a release that opens this contract's training and nothing else."""

    if release_path is None:
        raise ValueError("the shift control is blocked by its contract and no release was given")
    return check_pilot_release(release_path, pilot.sha256)


def _pilot_w(pilot: PilotQ, root: Path) -> PilotQ:
    from .modeling_pilot_w import load_pilot as load_pilot_w

    return load_pilot_w(root / pilot.config["inputs"]["anchor_contract"], root)


def adjust_w0s(factor: float):
    """W0's engine config (pilot W) with the training shift on."""

    from .modeling_pilot_w import adjust_for

    w0 = adjust_for(ANCHOR_ARM, factor)
    return lambda config: dataclasses.replace(w0(config), shift_augmentation=TRAINING_SHIFT)


def make_w0s_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path, *,
                 release_sha256: str | None = None, device: str | None = None):  # fmt: skip
    if unit["arm"] != ARM:
        raise ValueError("only W0s is trained by the shift control")
    factor = rate_factor(_pilot_w(pilot, root).config)
    return make_fit(pilot, root, plan, unit, output_dir, release_sha256=release_sha256, device=device,
                    adjust=adjust_w0s(factor))  # fmt: skip


# ---- plan, equivalence, training ------------------------------------------------------------------


def prepare(pilot: PilotQ, root: Path, output_dir: Path) -> dict[str, Any]:
    """A new plan: the locks and materialized files, the W0s units, and W0's pinned units."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    files = materialized_inputs(pilot, root)
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], ARM, seed), "dataset_id": d["dataset_id"], "arm": ARM, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for seed in SEEDS
    ]  # fmt: skip
    plan = with_anchor({"config_sha256": pilot.sha256, "datasets": datasets, "units": units}, pilot, root)
    plan["anchor_check"] = {"status": "pending", **ANCHOR_CHECK}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def _plan(pilot: PilotQ, output_dir: Path) -> dict[str, Any]:
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    return plan


def _result(fit, config: Mapping[str, Any], dataset_id: str, fold: int) -> dict[str, Any]:
    from .recon_global import config_key

    job = fit.output_dir / "jobs" / config_key(config) / dataset_id / f"fold-{fold}"
    return json.loads((job / "result.json").read_text(encoding="utf-8"))


def check_anchor(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None,
                 device: str | None = None, fit_factory=None) -> dict[str, Any]:  # fmt: skip
    """Rerun one W0 fold job of pilot W (shift off) on this host; it must match the pinned plan within 1e-12."""

    from .modeling_pilot_w import make_w_fit

    gate(pilot, release_path)
    plan = _plan(pilot, output_dir)
    anchor = json.loads((root / pilot.config["anchor"]["plan_state"]).read_text(encoding="utf-8"))
    dataset_id, seed, fold = ANCHOR_CHECK["dataset_id"], ANCHOR_CHECK["seed"], ANCHOR_CHECK["fold"]
    unit = next(u for u in anchor["units"] if (u["arm"], u["dataset_id"], u["seed"]) == (ANCHOR_ARM, dataset_id, seed))
    lock = next(d["lock"] for d in anchor["datasets"] if d["dataset_id"] == dataset_id)
    fit = (fit_factory or make_w_fit)(_pilot_w(pilot, root), root, anchor, unit, output_dir / "anchor_check",
                                      device=device)  # fmt: skip
    config = fit_config(lock, ANCHOR_ARM, seed)
    fit(config, dataset_id, fold)
    result = _result(fit, config, dataset_id, fold)
    expected = unit["jobs"][f"fold{fold}"]
    passed = int(result["best_epoch"]) == int(expected["best_epoch"]) and abs(
        float(result["best_validation_mcc"]) - float(expected["best_validation_mcc"])
    ) <= TIE
    plan["anchor_check"] = {"status": "passed" if passed else "failed", **ANCHOR_CHECK,
                            "best_epoch": result["best_epoch"], "best_validation_mcc": result["best_validation_mcc"],
                            "expected_best_epoch": expected["best_epoch"],
                            "expected_best_validation_mcc": expected["best_validation_mcc"]}  # fmt: skip
    write_json_atomic(output_dir / "plan_state.json", plan)
    if not passed:
        raise RuntimeError("W0 does not reproduce on this host; the run stops (contract equivalence)")
    return plan["anchor_check"]


def run_queue(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None,
              limit: int | None = None, device: str | None = None, fit_factory=make_w0s_fit) -> list[str]:  # fmt: skip
    """Run pending W0s units in plan order after the W0 check passed; plan rewritten after each fold job."""

    release_sha256 = gate(pilot, release_path)
    plan = _plan(pilot, output_dir)
    if plan["anchor_check"]["status"] != "passed":
        raise ValueError("the W0 equivalence check has not passed on this host")
    pending = [u for u in plan["units"] if u["arm"] == ARM and any(j["status"] != "completed" for j in u["jobs"].values())]
    for unit in pending[:limit]:
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        if dataset["lock"] != dict(pilot.locks[unit["dataset_id"]]):
            raise ValueError("the plan's lock differs from the contract")
        fit = fit_factory(pilot, root, plan, unit, output_dir, release_sha256=release_sha256, device=device)
        config = fit_config(dataset["lock"], ARM, int(unit["seed"]))
        for fold in FOLDS:
            job = unit["jobs"][f"fold{fold}"]
            if job["status"] == "completed":
                continue
            fit(config, unit["dataset_id"], fold)
            result = _result(fit, config, unit["dataset_id"], fold)
            job.update(status="completed", best_epoch=result["best_epoch"],
                       best_validation_mcc=result["best_validation_mcc"],
                       epochs_completed=result["epochs_completed"], mlflow_run_id=result.get("mlflow_run_id"))  # fmt: skip
            write_json_atomic(output_dir / "plan_state.json", plan)
    return [u["key"] for u in pending[:limit]]


def timing_probe(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None, epochs: int = 2,
                 device: str | None = None) -> dict[str, Any]:  # fmt: skip
    """W0s, seed 42, fold 0 for a few epochs per dataset, outside the plan; seconds per epoch only."""

    gate(pilot, release_path)
    files = materialized_inputs(pilot, root)
    plan = {"datasets": [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]}
    report = {}
    for dataset_id, lock in pilot.locks.items():
        unit = {"key": unit_key(dataset_id, ARM, SEEDS[0]), "dataset_id": dataset_id, "arm": ARM, "seed": SEEDS[0]}
        fit = make_w0s_fit(pilot, root, plan, unit, output_dir / "timing_probe", device=device)
        fit = dataclasses.replace(fit, training={**fit.training, "maximum_epochs": epochs, "patience": epochs})
        start = time.perf_counter()
        fit(fit_config(lock, ARM, SEEDS[0]), dataset_id, 0)
        seconds = (time.perf_counter() - start) / epochs
        report[dataset_id] = {"seconds_per_epoch": seconds, "estimated_hours_for_25_fits_at_50_epochs": seconds * 50 * 25 / 3600}
    write_json_atomic(output_dir / "timing_probe" / "timing.json", report)
    return report


# ---- shift test ------------------------------------------------------------------------------------


def _capsprom_models(fit, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path):
    """Each fold's best checkpoint of a CapsProm unit (W0 or W0s), rebuilt as pilot W's diagnose does."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    lock = next(d["lock"] for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    config = fit_config(lock, unit["arm"], int(unit["seed"]))
    for fold in FOLDS:
        settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                         _job_dir(output_dir, plan, unit, fold)))  # fmt: skip
        if not Path(settings.checkpoint_path).exists():
            yield fold, None, settings.model_name
            continue
        model = build_neural_model(settings)
        model.load_state_dict(torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"])
        yield fold, model, settings.model_name


def diagnose(pilot: PilotQ, root: Path, output_dir: Path, *, anchor_output: Path, trio_output: Path,
             device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """The widened shift test per unit and fold, from the best checkpoint on that fold's validation rows:
    W0 from pilot W's run folder, W0s from this run, PG1, PG2v5 and PG2pv5 from the trio's run folder."""

    import torch

    from .modeling_pilot_w import make_w_fit

    plan = _plan(pilot, output_dir)
    trio_plan_path = trio_output / "plan_state.json"
    if sha256_file(trio_plan_path) != pilot.config["inputs"]["trio_plan_sha256"]:
        raise ValueError("the trio plan differs from the one the contract pins")
    trio_plan = json.loads(trio_plan_path.read_text(encoding="utf-8"))
    units = [*plan["units"], *[u for u in trio_plan["units"] if u["arm"] in READ_ARMS and u["seed"] in SEEDS]]
    pilot_w = _pilot_w(pilot, root)
    report: dict[str, Any] = {}
    rows: dict[str, list] = {}
    for unit in units:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        if dataset["dataset_id"] not in rows:
            rows = {dataset["dataset_id"]: read_rows(root, dataset["files"])}
        data = rows[dataset["dataset_id"]]
        folds: dict[str, Any] = {}
        if unit["arm"] in (ANCHOR_ARM, ARM):
            source, fit = (
                (anchor_output, make_w_fit(pilot_w, root, plan, unit, anchor_output, device="cpu"))
                if unit["arm"] == ANCHOR_ARM else (output_dir, make_w0s_fit(pilot, root, plan, unit, output_dir, device="cpu"))
            )  # fmt: skip
            for fold, model, name in _capsprom_models(fit, plan, unit, source):
                valid = [(x, y) for x, y, f in data if f == fold]
                folds[str(fold)] = None if model is None else w0_job_diagnostics(model, name, valid, shifts=TEST_SHIFTS)
        else:
            for fold in FOLDS:
                model = build_model(unit["arm"])
                path = trio_output / "units" / unit["key"] / f"fold-{fold}" / "best.pt"
                model.load_state_dict(torch.load(path, map_location="cpu", weights_only=False)["model_state"])
                valid = [(x, y) for x, y, f in data if f == fold]
                folds[str(fold)] = pgcaps_job_diagnostics(model.to(device), valid, device, shifts=TEST_SHIFTS)
        report[unit["key"]] = {"dataset_id": unit["dataset_id"], "arm": unit["arm"], "seed": unit["seed"], "folds": folds}
    write_json_atomic(output_dir / "diagnostics.json", report)
    return report


# ---- decision ------------------------------------------------------------------------------------


def retention(folds: Mapping[str, Any], shifts: tuple[int, ...]) -> float | None:
    """Mean over folds of the validation MCC at the shifts (averaged), minus the mean at no shift."""

    entries = [f for f in folds.values() if f is not None]
    if len(entries) != len(FOLDS):
        return None
    shifted = statistics.fmean(statistics.fmean(f["shift_test"][str(s)]["validation_mcc"] for s in shifts) for f in entries)
    return shifted - statistics.fmean(f["validation_mcc"] for f in entries)


def label(values: Mapping[str, float | None], delta: float) -> str | None:
    if None in values.values():
        return None
    if all(v <= delta + TIE for v in values.values()):
        return "the training shift explains the robustness"
    if all(v > delta + TIE for v in values.values()):
        return "PGCaps adds robustness"
    return "mixed"


def decide(plan: Mapping[str, Any], diagnostics: Mapping[str, Any], config: Mapping[str, Any],
           output_dir: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """The contract's readings: retention inside and outside the training range, PGCaps against W0s;
    W0s against W0 unshifted; collapses and late starts of W0s."""

    from .dropout_pilot import curve_facts

    delta = float(config["decision"]["delta_mcc"])
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    kept: dict[str, dict[tuple[str, str], dict[int, float | None]]] = {"inside": {}, "outside": {}}
    for entry in diagnostics.values():
        for name, shifts in (("inside", INSIDE), ("outside", OUTSIDE)):
            kept[name].setdefault((entry["dataset_id"], entry["arm"]), {})[int(entry["seed"])] = retention(entry["folds"], shifts)

    def paired(cells: Mapping, dataset: str, a: str, b: str) -> float | None:
        x, y = cells.get((dataset, a), {}), cells.get((dataset, b), {})
        seeds = [s for s in SEEDS if x.get(s) is not None and y.get(s) is not None]
        return statistics.median(x[s] - y[s] for s in seeds) if len(seeds) == len(SEEDS) else None

    differences = {f"{arm}_vs_W0s_{name}": {d: paired(kept[name], d, arm, ARM) for d in datasets}
                   for arm in TESTED for name in ("inside", "outside")}  # fmt: skip
    labels = {key: label({d: values[d] for d in READ_DATASETS}, delta) for key, values in differences.items()}
    means = {(u["dataset_id"], u["arm"]): {} for u in plan["units"]}
    collapses = {d: 0 for d in datasets}
    late = {d: 0 for d in datasets}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        means[(unit["dataset_id"], unit["arm"])][int(unit["seed"])] = statistics.fmean(float(j["best_validation_mcc"]) for j in jobs)
        if unit["arm"] == ARM:
            collapses[unit["dataset_id"]] += sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs)
            for fold in FOLDS if output_dir is not None else ():
                state = _job_dir(output_dir, plan, unit, fold) / "state.json"
                if state.exists():
                    late[unit["dataset_id"]] += int(curve_facts(json.loads(state.read_text(encoding="utf-8"))["history"])["late_start"])
    return {
        "delta_mcc": delta,
        "read_datasets": list(READ_DATASETS),
        "retention": {name: {f"{d}/{a}": cells for (d, a), cells in kept[name].items()} for name in kept},
        "median_differences": differences,
        "labels": labels,
        "w0s_minus_w0_unshifted": {d: paired(means, d, ARM, ANCHOR_ARM) for d in datasets},
        "w0s_collapses": collapses,
        "w0s_late_starts": late if output_dir is not None else None,
        "anchor_check": plan.get("anchor_check"),
    }
