"""SparseCapsProm content-pooling stage 2: pilot on the pilot P trio (configs/sparse_content_stage2_v1.yaml).

Proposal section 9a, stage 2 (R-618, R-622). Each arm `{base}-o{d_out}` is a base model at the
dataset's G3 lock with `output_dim` replaced, at twice the lock's learning rate, as in pilot T:
T0 (S2g), T3 (SparseCapsProm), R2 (T3 with the plain mean), and the content arms C8, C10, C12 of
stage 1 (`models.content_pool.CONTENT_MODELS`). A fold job is a G3 trial fit through the pilot Q
machinery (`ReconFit` over the contract-v2 materialized training file, which never opens a test
file), timed as in pilot Y.

`content` trains nothing: from each fold's best checkpoint, on that fold's validation rows, it
measures the pooling map (row and class distance, support, shift consistency with a fill drawn
from the fold's validation base composition), the -35 and -10 window mass, the pre-squash norm,
and the saturated share. `decide` applies the contract's rule and the content threshold.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, lock_capsule, make_fit
from .modeling_pilot_t import (
    LOCK_MODEL,
    START_MCC,
    TIE,
    _quantiles,
    _weights,
    batch_support,
    passes,
    position_offsets,
    rate_factor,
    start_epochs,
    summarize_support,
)
from .modeling_pilot_u import _job_dir, read_rows
from .modeling_pilot_y import SATURATED, TimedFit, _norms
from .models.capsprom import CapsPromConfig
from .models.capsprom_efficient import efficient_parameter_count
from .models.content_pool import CONTENT_MODELS, ContentCapsProm
from .neural_training import NeuralTrainingConfig
from .sparse_content_stage1 import shift_consistency, shift_sequences, total_variation
from .stem_norm_pilot import COLLAPSE_MCC

BASES = {"T0": "capsprom_effcaps_pool_gain", "T3": "sparsecapsprom", "R2": "contentcapsprom_mean",
         "C8": "contentcapsprom_c8", "C10": "contentcapsprom_c10", "C12": "contentcapsprom_c12"}  # fmt: skip
CONTENT_ARMS = ("C8", "C10", "C12")
ARM = re.compile(r"^(T0|T3|R2|C8|C10|C12)-o(\d+)$")
LOCK_OUTPUT_DIM = 16


def parse_arm(arm: str) -> tuple[str, int]:
    match = ARM.match(arm)
    if match is None:
        raise ValueError(f"not a stage 2 arm: {arm}")
    return match.group(1), int(match.group(2))


def parameter_count(base: str, capsule: CapsPromConfig) -> int:
    name = BASES[base]
    if name not in CONTENT_MODELS:
        return efficient_parameter_count(name, capsule)
    return sum(
        p.numel()
        for p in ContentCapsProm(capsule, **CONTENT_MODELS[name]).parameters()
        if p.requires_grad
    )


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the stage 2 contract; check its pins, arms, rates, and parameter counts."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the stage 2 contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    design = config["design"]
    for arm in design["arms"]:
        parse_arm(arm)
    if {f"{b}-o{LOCK_OUTPUT_DIM}" for b in BASES} - set(design["arms"]):
        raise ValueError("every base must run at the lock's output dimension")
    factor = rate_factor(config)
    locks = {}
    for entry in design["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        rate = float(lock["config"]["learning_rate"])
        if rate != entry["lock_learning_rate"] or not math.isclose(
            entry["learning_rate"], factor * rate, rel_tol=TIE
        ):
            raise ValueError(
                f"learning rates of {dataset} differ from the lock record and the training change"
            )
        capsule = lock_capsule(lock["config"])
        if capsule.output_dim != LOCK_OUTPUT_DIM:
            raise ValueError(f"the lock of {dataset} does not have output_dim {LOCK_OUTPUT_DIM}")
        counts = {}
        for arm in design["arms"]:
            base, d_out = parse_arm(arm)
            counts[arm] = parameter_count(base, dataclasses.replace(capsule, output_dim=d_out))
        if counts != config["parameter_counts"][dataset]:
            raise ValueError(f"arm sizes of {dataset} differ from the stage 2 contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(
        config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem
    )


def adjust_for(arm: str, factor: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's: model, output dimension, and the rate factor."""

    base, d_out = parse_arm(arm)

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != LOCK_MODEL:
            raise ValueError("every stage 2 arm starts from the locked CapsProm")
        return dataclasses.replace(config, model_name=BASES[base],
                                   capsule=dataclasses.replace(config.capsule, output_dim=d_out),
                                   learning_rate=config.learning_rate * factor)  # fmt: skip

    return adjust


def make_stage2_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                    **options: Any) -> TimedFit:  # fmt: skip
    return TimedFit(make_fit(pilot, root, plan, unit, output_dir,
                             adjust=adjust_for(unit["arm"], rate_factor(pilot.config)), **options))  # fmt: skip


# ---- content diagnostics at the best checkpoint ---------------------------------------------------


def base_composition(sequences: list[str]) -> list[float]:
    counts = np.array([sum(s.count(b) for s in sequences) for b in "ACGT"], dtype=float)
    return (counts / counts.sum()).tolist()


def map_measures(maps: np.ndarray, labels: np.ndarray) -> dict[str, float]:
    """Row distance (median, p90), class distance, and class-1 support size of maps [rows, J, N]."""

    rows = total_variation(maps, maps.mean(axis=0)[None]).mean(axis=1)
    return {
        "row_distance_median": float(np.median(rows)),
        "row_distance_p90": float(np.quantile(rows, 0.9)),
        "class_distance": float(
            total_variation(maps[labels == 1].mean(0), maps[labels == 0].mean(0)).mean()
        ),
        "support_median": float(np.median((maps[:, 1] > 0).sum(axis=-1))),
    }


def fold_content(model, sequences: list[str], labels: list[int], lock: Mapping[str, Any], shifts: list[int],
                 seed: int) -> tuple[dict[str, Any], dict[str, Any]]:  # fmt: skip
    """The measures of one fold's validation rows, and its per-row support quantities (pilot T)."""

    import torch

    channels = model.config.primary_channels
    positions = model.config.primary_capsules // channels
    stride = int(lock["primary_stride"])
    weights = _weights(model, sequences)  # [rows, J, N]
    maps, y = weights.numpy(), np.array(labels)
    record = map_measures(maps, y)
    base = maps.reshape(len(maps), maps.shape[1], channels, positions)
    composition, indices = base_composition(sequences), []
    for k, shift in enumerate(shifts):  # in map positions; the sequence moves by shift x stride nt
        moved = _weights(
            model, shift_sequences(sequences, shift * stride, seed + k, composition)
        ).numpy()
        moved = moved.reshape(base.shape)
        indices.extend(
            shift_consistency(base[:, j], moved[:, j], shift) for j in range(base.shape[1])
        )
    values = np.concatenate(indices)
    record["shift_consistency_median"] = (
        float(np.nanmedian(values)) if np.isfinite(values).any() else None
    )
    pre, lengths = _norms(model, sequences)
    for j in range(pre.shape[1]):
        record[f"class{j}_pre_squash_norm_median"] = float(pre[:, j].median())
        record[f"class{j}_saturated_share"] = float((lengths[:, j] > SATURATED).float().mean())
    layer = model.digit_capsules
    record["gain"] = (
        [float(g) for g in layer.log_gain.detach().exp()]
        if getattr(layer, "log_gain", None) is not None
        else None
    )
    record["base_composition"] = composition
    offsets = position_offsets(lock, positions)
    return record, batch_support(weights, torch.tensor(labels), channels, offsets)


def content(pilot: PilotQ, root: Path, output_dir: Path, *, fit_factory: Callable[..., Any] = make_stage2_fit,
            device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit and fold, the content diagnostics of the contract, from the best checkpoint."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    diagnostics = pilot.config["diagnostics"]
    report: dict[str, Any] = {
        "saturated_length": SATURATED,
        "shifts": diagnostics["shifts"],
        "units": {},
    }
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        folds, parts = {}, []
        for fold in FOLDS:
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                             _job_dir(output_dir, plan, unit, fold)))  # fmt: skip
            model = build_neural_model(settings)
            model.load_state_dict(
                torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)[
                    "model_state"
                ]
            )
            model.eval()
            valid = [(x, y) for x, y, f in rows if f == fold]
            record, part = fold_content(model, [x for x, _ in valid], [y for _, y in valid], dataset["lock"],
                                        list(diagnostics["shifts"]), int(diagnostics["shift_seed"]))  # fmt: skip
            record["learned"] = (
                float(unit["jobs"][f"fold{fold}"]["best_validation_mcc"]) >= START_MCC
            )
            folds[f"fold{fold}"] = record
            parts.append(part)
        merged = {key: torch.cat([p[key] for p in parts]) for key in parts[0]}
        support = summarize_support(merged, entmax=parse_arm(unit["arm"])[0] not in ("T0", "R2"))
        report["units"][unit["key"]] = {
            "folds": folds,
            "motif_mass_ratio_class1": support["motif_mass_ratio_class1"],
        }
    return report


# ---- decision -------------------------------------------------------------------------------------


def _median(values: list[float | None]) -> float | None:
    values = [v for v in values if v is not None and v == v]
    return statistics.median(values) if values else None


def decide(plan: Mapping[str, Any], config: Mapping[str, Any], report: Mapping[str, Any] | None = None,
           output_dir: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """The contract's rule on completed units, the content threshold from the `content` report, and
    the descriptive output-dimension readings."""

    decision = config["decision"]
    delta = float(decision["delta_mcc"])
    threshold = decision["content_threshold"]
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[tuple[str, str], int] = {}
    starts: dict[str, list[int | None]] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        cell = (unit["dataset_id"], unit["arm"])
        means.setdefault(cell, {})[int(unit["seed"])] = statistics.fmean(
            float(j["best_validation_mcc"]) for j in jobs
        )
        collapses[cell] = collapses.get(cell, 0) + sum(
            float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs
        )
        if output_dir is not None:
            for fold in FOLDS:
                state = _job_dir(output_dir, plan, unit, fold) / "state.json"
                if state.exists():
                    first = start_epochs(json.loads(state.read_text(encoding="utf-8"))["history"])[
                        "first_mcc_0.2"
                    ]
                    starts.setdefault(f"{unit['arm']}/{unit['dataset_id']}", []).append(first)

    def difference(dataset: str, arm: str, other: str) -> float | None:
        a, b = means.get((dataset, arm), {}), means.get((dataset, other), {})
        seeds = sorted(set(a) & set(b))
        return statistics.median(a[s] - b[s] for s in seeds) if seeds else None

    folds: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for key, entry in (report or {}).get("units", {}).items():
        unit = next(u for u in plan["units"] if u["key"] == key)
        folds.setdefault((unit["dataset_id"], unit["arm"]), []).extend(entry["folds"].values())

    def measure(dataset: str, arm: str, name: str, learned_only: bool = True) -> float | None:
        return _median(
            [f[name] for f in folds.get((dataset, arm), []) if f["learned"] or not learned_only]
        )

    def dependent(dataset: str, arm: str) -> bool | None:
        shift, row = (
            measure(dataset, arm, "shift_consistency_median"),
            measure(dataset, arm, "row_distance_median"),
        )
        if shift is None or row is None:
            return None
        return (
            shift >= float(threshold["shift_consistency"]) - TIE
            and row >= float(threshold["row_distance"]) - TIE
        )

    lock = f"-o{LOCK_OUTPUT_DIM}"
    rule, content_dependent = {}, {}
    for arm in (*CONTENT_ARMS, "R2", "T3", "T0"):
        content_dependent[arm] = {d: dependent(d, arm + lock) for d in datasets}
    for arm in CONTENT_ARMS:
        rule[arm] = {}
        for reference in ("T3", "T0"):
            values = {d: difference(d, arm + lock, reference + lock) for d in datasets}
            rule[arm][f"against_{reference}"] = {
                "median_differences": values,
                "passes": passes(values, delta),
            }
    kept = {}
    for arm in CONTENT_ARMS:
        flags = content_dependent[arm].values()
        verdict = rule[arm]["against_T3"]["passes"]
        kept[arm] = (
            None
            if verdict is None or None in flags
            else bool(verdict and sum(flags) >= int(threshold["datasets"]))
        )
    arms = config["design"]["arms"]
    output_dims = sorted({parse_arm(a)[1] for a in arms})
    dimension = {
        base: {d: {f"o{o}": {"difference_to_lock": difference(d, f"{base}-o{o}", base + lock),
                             "collapses": collapses.get((d, f"{base}-o{o}")),
                             "saturated_share_class1": measure(d, f"{base}-o{o}", "class1_saturated_share", False),
                             "pre_squash_norm_class1": measure(d, f"{base}-o{o}", "class1_pre_squash_norm_median", False)}
                   for o in output_dims if f"{base}-o{o}" in arms}
               for d in datasets}
        for base in BASES if sum(a.startswith(base + "-") for a in arms) > 1
    }  # fmt: skip
    return {
        "delta_mcc": delta,
        "content_threshold": threshold,
        "rule": rule,
        "content_dependent": content_dependent,
        "kept_for_stage3": None if None in kept.values() else [a for a, ok in kept.items() if ok],
        "kept_by_arm": kept,
        "plain_mean_against_T3": {d: difference(d, "R2" + lock, "T3" + lock) for d in datasets},
        "content_measures": {
            f"{a}/{d}": {
                n: measure(d, a, n)
                for n in (
                    "shift_consistency_median",
                    "row_distance_median",
                    "class_distance",
                    "support_median",
                )
            }
            for a in arms
            for d in datasets
        },  # fmt: skip
        "output_dimension": dimension,
        "collapses": {f"{a}/{d}": n for (d, a), n in collapses.items()},
        "start_of_learning": {
            cell: {
                "never": sum(v is None for v in values),
                "quantiles": _quantiles([float(v) for v in values if v is not None]),
            }
            for cell, values in starts.items()
        }
        if output_dir is not None
        else None,  # fmt: skip
    }
