"""Modeling pilot W: OrthCaps pruning, orthogonal votes, and the full OrthCaps head at the G3 locks
(configs/modeling_pilot_w_v1.yaml; R-560, R-562, R-563, R-566 to R-568).

Five arms (W0 to W4) on the pilot R trio, seeds 42 to 46, and the five inner folds of training
contract v2. A fold job is a G3 trial fit through the pilot Q machinery (`ReconFit` over the
contract-v2 materialized training file, which never opens a test file). Every arm's `adjust`
applies the training changes (F1 and twice the lock's learning rate) and swaps the model for the
arm's engine name (`models/capsprom_orth.py`); W4 takes no vote scaling, as its head scales the
pooled sum itself. The plan and queue are those of pilot Q.

`decide` labels the pruning (W1 - W0), orthogonal-votes (W2 - W0), combined (W3 - W0), and
full-head (W4 - W0) readings, and adds the interaction, W4 - W3, collapses, and late starts.
`diagnose` trains nothing: it rescores the validation rows of each completed fold from its best
checkpoint and reports the contract's diagnostics.
"""

from __future__ import annotations

import dataclasses
import json
import math
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .dropout_pilot import curve_facts
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, lock_capsule, make_fit
from .modeling_pilot_u import _job_dir, rate_factor, read_rows
from .models.capsprom_orth import ORTHCAPS_MODEL, PRUNING_THRESHOLD, OrthCapsHead, build_orth, keep_mask
from .models.capsprom import CapsProm
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit
from .stem_norm_pilot import COLLAPSE_MCC

ARMS = ("W0", "W1", "W2", "W3", "W4")
ENGINE_MODELS = {"W0": "capsprom_basic", "W1": "capsprom_pruned", "W2": "capsprom_orthvotes",
                 "W3": "capsprom_pruned_orthvotes", "W4": ORTHCAPS_MODEL}  # fmt: skip
CONTRACT_ARMS = {  # the fields the contract must state for each arm
    "W0": {"model_name": "capsprom_basic", "pruning": False, "orthogonal_votes": False},
    "W1": {"model_name": "capsprom_basic", "pruning": True, "orthogonal_votes": False},
    "W2": {"model_name": "capsprom_basic", "pruning": False, "orthogonal_votes": True},
    "W3": {"model_name": "capsprom_basic", "pruning": True, "orthogonal_votes": True},
    "W4": {"model_name": ORTHCAPS_MODEL, "pruning": True, "orthogonal_votes": True},
}
COUNT_GROUPS = {"W0_W1": "W0", "W2_W3": "W2", "W4": "W4"}  # contract count key -> arm built
READINGS = {"pruning": ("W1", "W0"), "orthogonal_votes": ("W2", "W0"), "combined": ("W3", "W0"),
            "full_head": ("W4", "W0")}  # fmt: skip
TIE = 1e-12  # a difference equal to a bound within this reaches it
INACTIVE_NORM = 0.1  # F-223
SATURATED_LENGTH, WEAK_LENGTH = 0.95, 0.9
BATCH = 128


def arm_capsule(capsule, arm: str):
    """The capsule config of an arm from the lock's: F1 for W0 to W3, no vote scaling for W4."""

    return dataclasses.replace(capsule, stem_normalization="none",
                               vote_scaling="none" if arm == "W4" else "inverse_sqrt")  # fmt: skip


def _model(arm: str, capsule):
    capsule = arm_capsule(capsule, arm)
    return CapsProm(capsule) if arm == "W0" else build_orth(ENGINE_MODELS[arm], capsule)


def arm_parameter_counts(lock: Mapping[str, Any]) -> dict[str, int]:
    capsule = lock_capsule(lock)
    return {key: sum(p.numel() for p in _model(arm, capsule).parameters() if p.requires_grad)
            for key, arm in COUNT_GROUPS.items()}  # fmt: skip


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot W contract; check its pins, arms, threshold, training changes, rates, and sizes."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if config["design"]["arms"] != list(ARMS):
        raise ValueError(f"pilot W arms must be {ARMS}")
    for arm, fields in CONTRACT_ARMS.items():
        if {k: config["arms"][arm].get(k) for k in fields} != fields:
            raise ValueError(f"arm {arm} must state {fields}")
    if float(str(config["architecture"]["pruning"]["theta"]).split()[0]) != PRUNING_THRESHOLD:
        raise ValueError("the pruning threshold differs from the model's")
    factor = rate_factor(config)
    locks = {}
    for entry in config["design"]["datasets"]:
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
        if arm_parameter_counts(lock["config"]) != config["parameter_matching"]["counts"][dataset]:
            raise ValueError(f"arm sizes of {dataset} differ from the pilot contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(
        config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem
    )


def adjust_for(arm: str, factor: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's, training changes included."""

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != ENGINE_MODELS["W0"]:
            raise ValueError("every pilot W arm starts from the locked CapsProm")
        return dataclasses.replace(config, model_name=ENGINE_MODELS[arm], capsule=arm_capsule(config.capsule, arm),
                                   learning_rate=config.learning_rate * factor)  # fmt: skip

    return adjust


def make_w_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
               **options: Any) -> ReconFit:  # fmt: skip
    """The pilot Q fit of a unit with the adjust of its pilot W arm."""

    return make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"], rate_factor(pilot.config)),
                    **options)  # fmt: skip


# ---- decision -------------------------------------------------------------------------------------


def label(values: Mapping[str, float | None], delta: float) -> str | None:
    """'helps' at >= +delta on every dataset, 'harmless' at >= -delta, else 'hurts or mixed'."""

    if None in values.values():
        return None
    if all(v >= delta - TIE for v in values.values()):
        return "helps"
    return "harmless" if all(v >= -delta - TIE for v in values.values()) else "hurts or mixed"


def decide(
    plan: Mapping[str, Any], config: Mapping[str, Any], output_dir: Path | None = None
) -> dict[str, Any]:
    """The contract's labels on completed units, with collapses (and late starts when job states exist)."""

    delta = float(config["decision"]["delta_mcc"])
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[str, int] = {}
    late: dict[str, int] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        cell = f"{unit['arm']}/{unit['dataset_id']}"
        means.setdefault((unit["dataset_id"], unit["arm"]), {})[int(unit["seed"])] = statistics.fmean(
            float(j["best_validation_mcc"]) for j in jobs)  # fmt: skip
        collapses[cell] = collapses.get(cell, 0) + sum(
            float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs
        )
        if output_dir is not None:
            for fold in FOLDS:
                state = _job_dir(output_dir, plan, unit, fold) / "state.json"
                if state.exists():
                    history = json.loads(state.read_text(encoding="utf-8"))["history"]
                    late[cell] = late.get(cell, 0) + int(curve_facts(history)["late_start"])

    def paired(dataset: str, a: str, b: str, c: str | None = None, d: str | None = None) -> float | None:
        cells = [means.get((dataset, arm), {}) for arm in (a, b, c, d) if arm]
        seeds = sorted(set.intersection(*(set(cell) for cell in cells)))
        if not seeds:
            return None
        sign = (1, -1, -1, 1)
        return statistics.median(sum(s * cell[seed] for s, cell in zip(sign, cells)) for seed in seeds)

    differences = {name: {d: paired(d, a, b) for d in datasets} for name, (a, b) in READINGS.items()}
    differences["interaction"] = {d: paired(d, "W3", "W2", "W1", "W0") for d in datasets}
    differences["routing_on_both"] = {d: paired(d, "W4", "W3") for d in datasets}
    labels = {name: label(differences[name], delta) for name in READINGS}
    return {
        "delta_mcc": delta,
        "median_differences": differences,
        "labels": labels,
        "kept_as_candidates": None if None in labels.values() else [n for n, v in labels.items() if v == "helps"],
        "collapses": collapses,
        "late_starts": late if output_dir is not None else None,
        "parameter_counts": config["parameter_matching"]["counts"],
    }


# ---- diagnostics ----------------------------------------------------------------------------------


def batch_diagnostics(model, features, labels) -> dict[str, Any]:
    """Per-row diagnostics of one batch: primary-capsule activity and redundancy, pruning, vote scale,
    coupling, class sums, and (W4) the pooling weights."""

    import torch

    layer = model.digit_capsules
    captured = {}
    handle = layer.register_forward_pre_hook(lambda _, args: captured.__setitem__("u", args[0]))
    layer.record_routing = True
    try:
        lengths = model(features).scores
        weights, votes, summed = layer.last_routing
    finally:
        handle.remove()
        layer.record_routing, layer.last_routing = False, None
    u = captured["u"]
    channels = model.config.primary_channels
    norms = torch.linalg.vector_norm(u, dim=-1)
    active = norms > INACTIVE_NORM
    out: dict[str, Any] = {
        "inactive": (~active).float().mean(1),
        "redundant_0.9": (~keep_mask(u, channels, 0.9)).float().mean(1),
        "redundant_0.95": (~keep_mask(u, channels, 0.95)).float().mean(1),
        "s_norm": torch.linalg.vector_norm(summed, dim=-1),  # [B, J]
        "length": lengths,
    }
    head = isinstance(layer, OrthCapsHead)
    keep = layer.last_keep if getattr(layer, "pruning_channels", None) is not None else None
    vote_norms = torch.linalg.vector_norm(votes, dim=-1)  # [B, I, J]; [B, J, I] for W4
    ratio = (vote_norms.transpose(1, 2) if head else vote_norms) / norms.clamp_min(1e-8).unsqueeze(-1)
    counted = active if keep is None else active & keep  # a zeroed capsule casts a zero vote
    out["vote_ratio"] = torch.stack([ratio[b][counted[b]].mean() if counted[b].any() else ratio.new_tensor(float("nan"))
                                     for b in range(len(u))])  # fmt: skip
    if keep is not None:
        out["zeroed"] = (~keep).float().mean(1)
        out["zeroed_by_position"] = (~keep).float().reshape(len(u), channels, -1).mean(1)  # [B, positions]
        out["cross_type"] = (keep & ~keep_mask(u, 1, PRUNING_THRESHOLD)).float().mean(1)
    if not head:  # dynamic routing: coupling [B, I, J]
        deviation = (weights - 0.5).abs().mean(-1)  # [B, I]
        out["coupling_deviation"] = (deviation * keep).sum(1) / keep.sum(1) if keep is not None else deviation.mean(1)
    else:  # W4: weights [B, J, I]
        out["entmax_zero_among_kept"] = ((weights == 0) & keep.unsqueeze(1)).float().sum(-1) / keep.sum(1, keepdim=True)
    out["label"] = labels
    return out


def _median(values) -> float | None:
    values = [v for v in values if v == v]
    return statistics.median(values) if values else None


def diagnose(pilot: PilotQ, root: Path, output_dir: Path, *, fit_factory: Callable[..., Any] = make_w_fit,
             device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit, from each fold's best checkpoint on that fold's validation rows only."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .neural_training import build_neural_model, encode_one_hot
    from .recon_global import model_contract

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    report: dict[str, Any] = {}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        parts: list[dict[str, Any]] = []
        gains = []
        for fold in FOLDS:
            job_dir = _job_dir(output_dir, plan, unit, fold)
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training),
                                                             fit.seed, job_dir))  # fmt: skip
            model = build_neural_model(settings)
            state = torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"]
            model.load_state_dict(state)
            model.eval()
            valid = [(x, y) for x, y, f in rows if f == fold]
            with torch.no_grad():
                for start in range(0, len(valid), BATCH):
                    chunk = valid[start : start + BATCH]
                    features = encode_one_hot([x for x, _ in chunk], 81)
                    parts.append(batch_diagnostics(model, features, torch.tensor([y for _, y in chunk])))
                gain = getattr(model.digit_capsules, "log_gain", None)
                if gain is not None:
                    gains.append(gain.exp().tolist())
        merged = {key: torch.cat([p[key] for p in parts]) for key in parts[0]}
        labels = merged.pop("label")
        s_norm, length = merged.pop("s_norm"), merged.pop("length")
        entry: dict[str, Any] = {"rows": len(labels)}
        for key in ("inactive", "redundant_0.9", "redundant_0.95", "vote_ratio", "coupling_deviation", "zeroed",
                    "cross_type"):  # fmt: skip
            if key in merged:
                entry[f"median_{key}"] = _median(merged[key].tolist())
        if "zeroed" in merged:
            entry["mean_zeroed_by_label"] = {f"label{y}": float(merged["zeroed"][labels == y].mean())
                                             for y in (0, 1) if (labels == y).any()}  # fmt: skip
            entry["mean_zeroed_by_position"] = merged["zeroed_by_position"].mean(0).tolist()
        if "entmax_zero_among_kept" in merged:
            entry["median_entmax_zero_among_kept_by_class"] = [
                _median(merged["entmax_zero_among_kept"][:, j].tolist()) for j in (0, 1)
            ]
        entry["median_s_norm_by_class"] = [_median(s_norm[:, j].tolist()) for j in (0, 1)]
        entry["share_lengths_above_0.95"] = float((length > SATURATED_LENGTH).float().mean())
        entry["share_rows_larger_below_0.9"] = float((length.max(1).values < WEAK_LENGTH).float().mean())
        if gains:
            entry["class_gain_by_fold"] = gains
        report[unit["key"]] = entry
    return report
