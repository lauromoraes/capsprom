"""Capsule dimension pilot (pilot Y): d_in x d_out grid on T0 and T3 (configs/modeling_pilot_y_v1.yaml; R-601).

Each arm `{base}-i{d_in}-o{d_out}` is the pilot T base model (T0 S2g, T3 SparseCapsProm) at the
dataset's G3 lock with `primary_dim` and `output_dim` replaced, at twice the lock's learning rate.
A fold job is a G3 trial fit through the pilot Q machinery (`ReconFit` over the contract-v2
materialized training file, which never opens a test file). The lock cell of each base and dataset
(the lock's `primary_dim`, `output_dim` 16) is not run here: `anchor_units` takes the T0 and T3 units
of the pinned pilot T plan after an equivalence check. Each fold job also writes `timing.json`
(seconds per epoch, peak CUDA memory).

`decide` builds the predeclared readout (surfaces against the anchor, the smallest cell within
delta, whether a reduction holds) and `norms` rescores validation rows from each fold's best
checkpoint for the pre-squash class-capsule norm and the share of saturated lengths. Nothing here
reads a test partition.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, lock_capsule, make_fit, unit_key
from .modeling_pilot_t import BATCH, LOCK_MODEL, TIE, _quantiles, rate_factor, start_epochs
from .modeling_pilot_u import _job_dir, read_rows
from .models.capsprom_efficient import efficient_parameter_count
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit, config_key
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

BASES = {"T0": "capsprom_effcaps_pool_gain", "T3": "sparsecapsprom"}
ANCHOR_OUTPUT_DIM = 16
SATURATED = 0.95  # class-capsule length above which the squash is saturated (pilot W, R-592)
ARM = re.compile(r"^(T0|T3)-i(\d+)-o(\d+)$")


def arm_name(base: str, primary_dim: int, output_dim: int) -> str:
    return f"{base}-i{primary_dim}-o{output_dim}"


def parse_arm(arm: str) -> tuple[str, int, int]:
    match = ARM.match(arm)
    if match is None:
        raise ValueError(f"not a pilot Y arm: {arm}")
    return match.group(1), int(match.group(2)), int(match.group(3))


def _entry(config: Mapping[str, Any], dataset: str) -> Mapping[str, Any]:
    return next(d for d in config["design"]["datasets"] if d["dataset_id"] == dataset)


def anchor_arm(config: Mapping[str, Any], dataset: str, base: str) -> str:
    return arm_name(base, int(_entry(config, dataset)["lock_primary_dim"]), ANCHOR_OUTPUT_DIM)


def dataset_arms(config: Mapping[str, Any], dataset: str) -> list[str]:
    """The arms run under this contract for one dataset: every grid cell but the anchor."""

    grid = config["design"]["grid"]
    arms = [arm_name(b, i, o) for b in BASES for i in grid["primary_dim"] for o in grid["output_dim"]]
    return [arm for arm in arms if arm != anchor_arm(config, dataset, parse_arm(arm)[0])]


def parameters(config: Mapping[str, Any], dataset: str, arm: str) -> int:
    base, d_in, d_out = parse_arm(arm)
    return int(config["parameter_counts"][dataset][base][d_in][config["design"]["grid"]["output_dim"].index(d_out)])


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot Y contract; check its pins, its match with pilot T, the rates, and the grid sizes."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    design = config["design"]
    if {b: spec["model_name"] for b, spec in design["bases"].items()} != BASES:
        raise ValueError(f"pilot Y bases must be {BASES}")
    pilot_t = _load(root / inputs["anchor_contract"])
    strip = ("lock_primary_dim", "lock_output_dim")
    same = [{k: v for k, v in d.items() if k not in strip} for d in design["datasets"]] == pilot_t["design"]["datasets"]
    if not same or design["seeds"] != pilot_t["design"]["seeds"] or rate_factor(config) != rate_factor(pilot_t):
        raise ValueError("datasets, rates, or seeds differ from pilot T, so its arms are not the anchors")
    factor = rate_factor(config)
    locks = {}
    for entry in design["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        rate = float(lock["config"]["learning_rate"])
        if rate != entry["lock_learning_rate"] or not math.isclose(entry["learning_rate"], factor * rate, rel_tol=TIE):
            raise ValueError(f"learning rates of {dataset} differ from the lock record and the training change")
        capsule = lock_capsule(lock["config"])
        if (capsule.primary_dim, capsule.output_dim) != (entry["lock_primary_dim"], entry["lock_output_dim"]):
            raise ValueError(f"lock dimensions of {dataset} differ from the lock record")
        for base, model in BASES.items():
            for d_in in design["grid"]["primary_dim"]:
                for d_out in design["grid"]["output_dim"]:
                    cell = dataclasses.replace(capsule, primary_dim=d_in, output_dim=d_out)
                    if efficient_parameter_count(model, cell) != parameters(config, dataset, arm_name(base, d_in, d_out)):
                        raise ValueError(f"cell sizes of {dataset} differ from the pilot contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def prepare_plan(pilot: PilotQ, files: Mapping[str, Mapping[str, str]], output_dir: Path) -> dict[str, Any]:
    """Pin the contract, the locks, and each dataset's files in a new plan; one unit per non-anchor cell and seed."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in dataset_arms(pilot.config, d["dataset_id"]) for seed in pilot.config["design"]["seeds"]
    ]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def adjust_for(arm: str, factor: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the cell's: base model, dimensions, and the rate factor."""

    base, d_in, d_out = parse_arm(arm)

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != LOCK_MODEL:
            raise ValueError("every pilot Y arm starts from the locked CapsProm")
        capsule = dataclasses.replace(config.capsule, primary_dim=d_in, output_dim=d_out)
        return dataclasses.replace(config, model_name=BASES[base], capsule=capsule,
                                   learning_rate=config.learning_rate * factor)  # fmt: skip

    return adjust


class TimedFit:
    """A `ReconFit` that also writes `timing.json` in each job folder: seconds per epoch trained in
    this call (a resumed job counts only the epochs it adds) and peak CUDA memory."""

    def __init__(self, fit: ReconFit) -> None:
        self.fit = fit

    def __getattr__(self, name: str) -> Any:
        return getattr(self.fit, name)

    def __call__(self, config: Mapping[str, Any], identity: str, fold: int) -> float:
        import torch

        job = self.fit.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        state = job / "state.json"

        def epochs() -> int:
            return int(json.loads(state.read_text(encoding="utf-8"))["epochs_completed"]) if state.exists() else 0

        before, cuda = epochs(), torch.cuda.is_available() and self.fit.training.get("device") == "cuda"
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        score = self.fit(config, identity, fold)
        seconds, added = time.perf_counter() - start, epochs() - before
        write_json_atomic(job / "timing.json", {
            "seconds": seconds, "epochs": added, "seconds_per_epoch": seconds / added if added else None,
            "peak_cuda_bytes": int(torch.cuda.max_memory_allocated()) if cuda else None,
        })  # fmt: skip
        return score


def make_y_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
               **options: Any) -> TimedFit:  # fmt: skip
    """The pilot Q fit of a unit with the adjust of its pilot Y cell, timed."""

    return TimedFit(make_fit(pilot, root, plan, unit, output_dir,
                             adjust=adjust_for(unit["arm"], rate_factor(pilot.config)), **options))  # fmt: skip


# ---- anchors ------------------------------------------------------------------------------------


def anchor_units(pilot: PilotQ, root: Path, plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The T0 and T3 units of the pinned pilot T plan, renamed to their lock cells, after the
    equivalence check: the plan of the pinned pilot T contract, the same datasets, locks, and
    training files as this plan, and every fold of every (dataset, base, seed) completed."""

    pinned = pilot.config["design"]["anchor_plan"]
    if not pinned.get("sha256"):
        raise ValueError("the pilot T anchor plan is not pinned yet")
    path = root / pinned["path"]
    if sha256_file(path) != pinned["sha256"]:
        raise ValueError("anchor plan hash differs from the pilot contract")
    source = json.loads(path.read_text(encoding="utf-8"))
    if source["config_sha256"] != pilot.config["inputs"]["anchor_contract_sha256"]:
        raise ValueError("the anchor plan belongs to another pilot T contract")

    def same(p: Mapping[str, Any]) -> list[tuple[Any, ...]]:
        return [(d["dataset_id"], d["lock"], d["files"]) for d in p["datasets"]]

    if same(source) != same(plan):
        raise ValueError("anchor plan datasets, locks, or training files differ from the pilot plan")
    units = []
    for dataset in pilot.locks:
        for base in BASES:
            for seed in pilot.config["design"]["seeds"]:
                found = [u for u in source["units"] if (u["dataset_id"], u["arm"], u["seed"]) == (dataset, base, seed)]
                if len(found) != 1 or set(found[0]["jobs"]) != {f"fold{k}" for k in FOLDS} or any(
                    j["status"] != "completed" for j in found[0]["jobs"].values()
                ):
                    raise ValueError(f"anchor plan lacks a completed {base} unit for {dataset}, seed {seed}")
                arm = anchor_arm(pilot.config, dataset, base)
                units.append({**found[0], "arm": arm, "key": unit_key(dataset, arm, seed),
                              "source_arm": base, "source_key": found[0]["key"]})  # fmt: skip
    return units


def job_dir(output_dir: Path, anchor_dir: Path | None, plan: Mapping[str, Any], unit: Mapping[str, Any],
            fold: int) -> Path | None:  # fmt: skip
    """A fold job's folder; an anchor's lies under the pilot T output root, if given."""

    if "source_arm" not in unit:
        return _job_dir(output_dir, plan, unit, fold)
    if anchor_dir is None:
        return None
    return _job_dir(anchor_dir, plan, {**unit, "arm": unit["source_arm"], "key": unit["source_key"]}, fold)


# ---- readout ------------------------------------------------------------------------------------


def _read(path: Path | None, name: str) -> Any:
    return json.loads((path / name).read_text(encoding="utf-8")) if path is not None and (path / name).exists() else None


def decide(plan: Mapping[str, Any], config: Mapping[str, Any], output_dir: Path | None = None,
           anchor_dir: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """The contract's readout on completed units; `plan` holds the anchors (`anchor_units`) and the grid units."""

    delta = float(config["readout"]["delta_mcc"])
    grid = config["design"]["grid"]
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[tuple[str, str], int] = {}
    starts: dict[tuple[str, str], dict[str, list[int | None]]] = {}
    timing: dict[tuple[str, str], dict[str, list[float]]] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        cell = (unit["dataset_id"], unit["arm"])
        means.setdefault(cell, {})[int(unit["seed"])] = statistics.fmean(float(j["best_validation_mcc"]) for j in jobs)
        collapses[cell] = collapses.get(cell, 0) + sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs)
        if output_dir is None:
            continue
        for fold in FOLDS:
            folder = job_dir(output_dir, anchor_dir, plan, unit, fold)
            if (state := _read(folder, "state.json")) is not None:
                for key, value in start_epochs(state["history"]).items():
                    starts.setdefault(cell, {}).setdefault(key, []).append(value)
            # shortcut: the anchors ran under pilot T without timing.json, so their cells show no
            # seconds per epoch; read their MLflow run times if the anchor cost is needed.
            if (timed := _read(folder, "timing.json")) is not None:
                for key in ("seconds_per_epoch", "peak_cuda_bytes"):
                    if timed[key] is not None:
                        timing.setdefault(cell, {}).setdefault(key, []).append(float(timed[key]))

    def difference(dataset: str, arm: str, anchor: str) -> float | None:
        cell, base = means.get((dataset, arm), {}), means.get((dataset, anchor), {})
        seeds = sorted(set(cell) & set(base))
        return statistics.median(cell[s] - base[s] for s in seeds) if seeds else None

    surfaces: dict[str, dict[str, Any]] = {}
    smallest: dict[str, dict[str, str | None]] = {}
    holds: dict[str, bool | None] = {}
    complete = True
    for base in BASES:
        surfaces[base], smallest[base] = {}, {}
        reductions = 0
        for dataset in datasets:
            anchor = anchor_arm(config, dataset, base)
            anchor_size = parameters(config, dataset, anchor)
            cells = {}
            for d_in in grid["primary_dim"]:
                for d_out in grid["output_dim"]:
                    arm = arm_name(base, d_in, d_out)
                    seen = timing.get((dataset, arm), {})
                    cells[arm] = {
                        "primary_dim": d_in, "output_dim": d_out, "parameters": parameters(config, dataset, arm),
                        "difference": difference(dataset, arm, anchor), "seeds": len(means.get((dataset, arm), {})),
                        "collapses": collapses.get((dataset, arm)),
                        "seconds_per_epoch": _quantiles(seen.get("seconds_per_epoch", [])),
                        "peak_cuda_bytes": max(seen["peak_cuda_bytes"]) if seen.get("peak_cuda_bytes") else None,
                    }  # fmt: skip
            complete &= all(c["seeds"] == len(config["design"]["seeds"]) for c in cells.values())
            within = [arm for arm, c in cells.items() if c["difference"] is not None
                      and c["difference"] >= -delta - TIE and c["parameters"] < anchor_size]  # fmt: skip
            pick = min(within, key=lambda arm: cells[arm]["parameters"]) if within else None
            surfaces[base][dataset] = {"anchor": anchor, "cells": cells,
                                       "d_in_row": [arm_name(base, i, ANCHOR_OUTPUT_DIM) for i in grid["primary_dim"]],
                                       "d_out_column": [arm_name(base, parse_arm(anchor)[1], o) for o in grid["output_dim"]]}  # fmt: skip
            smallest[base][dataset] = pick
            if pick is not None and (cells[pick]["collapses"] or 0) <= (cells[anchor]["collapses"] or 0):
                reductions += 1
        holds[base] = reductions >= 2
    return {
        "delta_mcc": delta,
        "complete": complete,
        "surfaces": surfaces,
        "smallest_within_delta": {
            base: {d: None if arm is None else {"arm": arm, "parameter_ratio": parameters(config, d, arm) /
                                                parameters(config, d, anchor_arm(config, d, base))}
                   for d, arm in by_dataset.items()}
            for base, by_dataset in smallest.items()
        },  # fmt: skip
        "reduction_holds": holds if complete else None,
        "interaction": {d: {"T0": smallest["T0"][d], "T3": smallest["T3"][d],
                            "same_cell": None if None in (smallest["T0"][d], smallest["T3"][d])
                            else parse_arm(smallest["T0"][d])[1:] == parse_arm(smallest["T3"][d])[1:]}
                        for d in datasets},  # fmt: skip
        "start_of_learning": {
            f"{arm}/{dataset}": {key: {"never": sum(v is None for v in values),
                                       "quantiles": _quantiles([float(v) for v in values if v is not None])}
                                 for key, values in facts.items()}
            for (dataset, arm), facts in starts.items()
        } if output_dir is not None else None,  # fmt: skip
    }


# ---- pre-squash norm and saturation at the best checkpoint --------------------------------------


def _norms(model, sequences: list[str]):
    """Pre-squash class-capsule norms ||s_j|| and lengths, both [rows, J], over `sequences`."""

    import torch

    from .neural_training import encode_one_hot

    layer = model.digit_capsules
    squash, seen = layer.squash, []

    def recording(total):
        seen.append(torch.linalg.vector_norm(total.detach(), dim=-1))
        return squash(total)

    layer.squash = recording
    try:
        lengths = []
        with torch.no_grad():
            for start in range(0, len(sequences), BATCH):
                lengths.append(model(encode_one_hot(sequences[start : start + BATCH], 81)).scores)  # the lengths
    finally:
        layer.squash = squash
    return torch.cat(seen), torch.cat(lengths)


def norms(pilot: PilotQ, root: Path, plan: Mapping[str, Any], output_dir: Path, anchor_dir: Path | None = None, *,
          fit_factory: Callable[..., Any] = make_y_fit, device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit, from each fold's best checkpoint on that fold's validation rows: the median
    pre-squash norm and the share of lengths above 0.95, per class capsule."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    report: dict[str, Any] = {"saturated_length": SATURATED, "units": {}}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        if "source_arm" in unit and anchor_dir is None:
            continue
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit.get("source_arm", unit["arm"]), int(unit["seed"]))
        pre, lengths = [], []
        for fold in FOLDS:
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                             job_dir(output_dir, anchor_dir, plan, unit, fold)))  # fmt: skip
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
                             "saturated_share": float((lengths_all[:, j] > SATURATED).float().mean())}
               for j in range(pre_all.shape[1])},
        }  # fmt: skip
    return report


def load_plan(pilot: PilotQ, root: Path, output_dir: Path, *, anchors: bool = True) -> dict[str, Any]:
    """This contract's plan, with the pilot T anchors in front unless `anchors` is False."""

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    return {**plan, "units": [*anchor_units(pilot, root, plan), *plan["units"]]} if anchors else plan
