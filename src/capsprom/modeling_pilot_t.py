"""Modeling pilot T: SparseCapsProm at the G3 locks (configs/modeling_pilot_t_v1.yaml; R-594, R-596).

Six arms (T0 to T5) on the pilot P trio, seeds 42 to 44, and the five inner folds of training
contract v2: S2g (T0), entmax-1.5 pooling (T1), position-shared votes (T2), both (T3, SparseCapsProm),
and the two rank-2 arms (T5 on T2, T4 on T3). A fold job is a G3 trial fit through the pilot Q
machinery (`ReconFit` over the contract-v2 materialized training file, which never opens a test
file); every arm's `adjust` swaps the locked CapsProm for the arm's Efficient model and multiplies
the learning rate by the contract's factor. No vote scaling (F1): the Efficient models do not read it.

`decide` applies the contract's rule (T1, T2, T3 against T0: at least +delta in two datasets and
not below -delta in the third) and adds the parsimony, interaction, and rank-2 readings,
collapses, and the start-of-learning epochs (R-592). `support` trains nothing: it rescores the
validation rows of each fold from its best checkpoint and measures the pooling weights
(proposal section 6.1).
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, lock_capsule, make_fit
from .modeling_pilot_u import _job_dir, read_rows
from .models.capsprom_efficient import ENTMAX_MODELS, efficient_parameter_count
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit
from .stem_norm_pilot import COLLAPSE_MCC

ARM_MODELS = {"T0": "capsprom_effcaps_pool_gain", "T1": "capsprom_effcaps_entmax", "T2": "capsprom_effcaps_shared",
              "T3": "sparsecapsprom", "T4": "sparsecapsprom_rank2", "T5": "capsprom_effcaps_rank2"}  # fmt: skip
ARMS = tuple(ARM_MODELS)
PROMOTION = ("T1", "T2", "T3")  # each against T0 under the contract rule
LOCK_MODEL = "capsprom_basic"
TIE = 1e-12  # a difference equal to a bound within this reaches it
START_MCC = 0.2  # R-509, R-592
SYMMETRY_GAP = 0.1  # class-1 capsule norm, promoter rows minus control rows (R-592)
BATCH = 128
# Motif windows on 81-nt windows with the TSS at index 60 (offset 0), as pilot U: the -10 hexamer
# starts at offsets -16 to -8 (span -16 to -3); a 15 to 19 nt spacer puts the -35 hexamer at -41 to -24.
TSS_INDEX = 60
WINDOWS = {"minus35": (-41, -24), "minus10": (-16, -3)}


def rate_factor(config: Mapping[str, Any]) -> float:
    """The factor of `design.training_changes.learning_rate` ('<factor> x the lock's learning rate')."""

    match = re.match(r"(\d+(?:\.\d+)?) x the lock's learning rate", str(config["design"]["training_changes"]["learning_rate"]))
    if match is None:
        raise ValueError("training_changes.learning_rate must read '<factor> x the lock's learning rate'")
    return float(match.group(1))


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot T contract; check its pins, arms, rates, and parameter counts."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if config["design"]["arms"] != list(ARMS):
        raise ValueError(f"pilot T arms must be {ARMS}")
    if {arm: config["arms"][arm]["model_name"] for arm in ARMS} != ARM_MODELS:
        raise ValueError(f"pilot T arms must use {ARM_MODELS}")
    factor = rate_factor(config)
    locks = {}
    for entry in config["design"]["datasets"]:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        rate = float(lock["config"]["learning_rate"])
        if rate != entry["lock_learning_rate"] or not math.isclose(entry["learning_rate"], factor * rate, rel_tol=TIE):
            raise ValueError(f"learning rates of {dataset} differ from the lock record and the training change")
        capsule = lock_capsule(lock["config"])
        counts = {"Q0": lock["parameters"], **{arm: efficient_parameter_count(m, capsule) for arm, m in ARM_MODELS.items()}}
        if counts != config["parameter_matching"]["counts"][dataset]:
            raise ValueError(f"arm sizes of {dataset} differ from the pilot contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return PilotQ(config_path, sha256_file(config_path), config, locks, root / "outputs" / config_path.stem)


def adjust_for(arm: str, factor: float) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's: its model and the rate factor."""

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != LOCK_MODEL:
            raise ValueError("every pilot T arm starts from the locked CapsProm")
        return dataclasses.replace(config, model_name=ARM_MODELS[arm], learning_rate=config.learning_rate * factor)

    return adjust


def make_t_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
               **options: Any) -> ReconFit:  # fmt: skip
    """The pilot Q fit of a unit with the adjust of its pilot T arm."""

    return make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"], rate_factor(pilot.config)),
                    **options)  # fmt: skip


# ---- decision -------------------------------------------------------------------------------------


def passes(values: Mapping[str, float | None], delta: float, at_or_above: int = 2) -> bool | None:
    """The contract rule: at least +delta in `at_or_above` datasets and not below -delta in any."""

    if None in values.values():
        return None
    return sum(v >= delta - TIE for v in values.values()) >= at_or_above and all(v >= -delta - TIE for v in values.values())


def start_epochs(history: list[Mapping[str, Any]]) -> dict[str, int | None]:
    """The first epoch with validation MCC >= 0.2, and the first where the class-1 capsule norm on
    promoter rows exceeds that on control rows by at least 0.1 (R-592); None if never."""

    def first(test) -> int | None:
        return next((int(h["epoch"]) for h in sorted(history, key=lambda h: h["epoch"]) if test(h)), None)

    return {
        "first_mcc_0.2": first(lambda h: float(h["validation_mcc"]) >= START_MCC),
        "symmetry_break": first(lambda h: "validation_true_1_capsule_1_norm_mean" in h and
                                float(h["validation_true_1_capsule_1_norm_mean"]) -
                                float(h["validation_true_0_capsule_1_norm_mean"]) >= SYMMETRY_GAP),
    }  # fmt: skip


def _quantiles(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    values = sorted(values)
    return {"p10": values[int(0.1 * (len(values) - 1))], "median": statistics.median(values),
            "p90": values[int(0.9 * (len(values) - 1))]}  # fmt: skip


def decide(plan: Mapping[str, Any], config: Mapping[str, Any], output_dir: Path | None = None) -> dict[str, Any]:
    """The contract's rule on completed units, with collapses and start-of-learning epochs."""

    delta = float(config["decision"]["delta_mcc"])
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[str, int] = {}
    starts: dict[str, dict[str, list[int | None]]] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        cell = f"{unit['arm']}/{unit['dataset_id']}"
        means.setdefault((unit["dataset_id"], unit["arm"]), {})[int(unit["seed"])] = statistics.fmean(
            float(j["best_validation_mcc"]) for j in jobs)  # fmt: skip
        collapses[cell] = collapses.get(cell, 0) + sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs)
        if output_dir is not None:
            for fold in FOLDS:
                state = _job_dir(output_dir, plan, unit, fold) / "state.json"
                if state.exists():
                    facts = start_epochs(json.loads(state.read_text(encoding="utf-8"))["history"])
                    for key, value in facts.items():
                        starts.setdefault(cell, {}).setdefault(key, []).append(value)

    def paired(dataset: str, *arms: str) -> float | None:
        cells = [means.get((dataset, arm), {}) for arm in arms]
        seeds = sorted(set.intersection(*(set(cell) for cell in cells)))
        if not seeds:
            return None
        sign = (1, -1, -1, 1)
        return statistics.median(sum(s * cell[seed] for s, cell in zip(sign, cells)) for seed in seeds)

    readings = {"pooling": ("T1", "T0"), "shared_votes": ("T2", "T0"), "sparsecapsprom": ("T3", "T0"),
                "interaction": ("T3", "T2", "T1", "T0"), "rank2_without_pooling": ("T5", "T2"),
                "rank2_with_pooling": ("T4", "T3")}  # fmt: skip
    differences = {name: {d: paired(d, *arms) for d in datasets} for name, arms in readings.items()}
    names = dict(zip(PROMOTION, ("pooling", "shared_votes", "sparsecapsprom")))
    verdicts = {arm: passes(differences[name], delta) for arm, name in names.items()}
    counts = config["parameter_matching"]["counts"]
    starts_summary = {
        cell: {key: {"never": sum(v is None for v in values),
                     "quantiles": _quantiles([float(v) for v in values if v is not None])}
               for key, values in facts.items()}
        for cell, facts in starts.items()
    }  # fmt: skip
    return {
        "delta_mcc": delta,
        "median_differences": differences,
        "passes": verdicts,
        "kept_as_candidates": None if None in verdicts.values() else [a for a, ok in verdicts.items() if ok],
        "parsimony": {d: {"at_least_minus_delta": None if (v := differences["sparsecapsprom"][d]) is None
                          else v >= -delta - TIE, "parameter_ratio_T3_T0": counts[d]["T3"] / counts[d]["T0"]}
                      for d in datasets},  # fmt: skip
        "collapses": collapses,
        "start_of_learning": starts_summary if output_dir is not None else None,
        "parameter_counts": counts,
    }


# ---- support measurement (proposal section 6.1) ---------------------------------------------------


def position_offsets(lock: Mapping[str, Any], positions: int) -> list[float]:
    """The TSS offset of the centre of each primary position's receptive field in the 81-nt window."""

    kernel, stride, conv = int(lock["primary_kernel"]), int(lock["primary_stride"]), int(lock["convolution_kernel"])
    return [p * stride + (kernel + conv - 2) / 2 - TSS_INDEX for p in range(positions)]


def batch_support(weights, labels, channels: int, offsets: list[float]) -> dict[str, Any]:
    """Per-row support quantities of pooling weights [B, J, N] (capsule i = channel x positions + position)."""

    import torch

    batch, classes, capsules = weights.shape
    by_cell = weights.reshape(batch, classes, channels, capsules // channels)  # [B, J, C, P]
    positive = weights > 0
    out = {
        "k_share": positive.float().mean(-1),  # [B, J]
        "effective": 1 / weights.square().sum(-1),
        "largest": weights.max(-1).values,
        "position_mass": by_cell.sum(2),  # [B, J, P]
        "position_hit": (by_cell > 0).any(2).float(),
        "channel_mass": by_cell.sum(3),  # [B, J, C]
        "label": labels,
    }
    offsets_t = torch.tensor(offsets)
    for name, (low, high) in WINDOWS.items():
        inside = (offsets_t >= low) & (offsets_t <= high)
        share = float(inside.float().mean())
        out[f"{name}_ratio"] = out["position_mass"][:, 1, inside].sum(-1) / share if share else torch.full((batch,), float("nan"))
    return out


def _median(values) -> float | None:
    values = [v for v in values if v == v]
    return statistics.median(values) if values else None


def summarize_support(merged: Mapping[str, Any], entmax: bool) -> dict[str, Any]:
    """The per-unit record of section 6.1 from the merged per-row quantities of every fold."""

    labels = merged["label"]
    entry: dict[str, Any] = {"rows": len(labels)}
    for j in (0, 1):
        cls: dict[str, Any] = {
            "effective_support": _median(merged["effective"][:, j].tolist()),
            "largest_weight": _median(merged["largest"][:, j].tolist()),
        }
        if entmax:  # under softmax every input is in the support
            cls["k_share"] = _quantiles(merged["k_share"][:, j].tolist())
            cls["k_share_median_by_label"] = {f"label{y}": _median(merged["k_share"][labels == y, j].tolist())
                                              for y in (0, 1) if (labels == y).any()}  # fmt: skip
        for y in (0, 1):
            rows = labels == y
            if not rows.any():
                continue
            cls[f"position_mass_label{y}"] = merged["position_mass"][rows, j].mean(0).tolist()
            if entmax:
                cls[f"position_hit_label{y}"] = merged["position_hit"][rows, j].mean(0).tolist()
            cls[f"channel_share_label{y}"] = merged["channel_mass"][rows, j].mean(0).tolist()
        entry[f"class{j}"] = cls
    entry["motif_mass_ratio_class1"] = {
        f"{name}_label{y}": _median(merged[f"{name}_ratio"][labels == y].tolist())
        for name in WINDOWS for y in (0, 1) if (labels == y).any()
    }
    return entry


def _weights(model, sequences: list[str]):
    import torch

    from .neural_training import encode_one_hot

    layer = model.digit_capsules
    layer.record_weights = True
    try:
        chunks = []
        with torch.no_grad():
            for start in range(0, len(sequences), BATCH):
                model(encode_one_hot(sequences[start : start + BATCH], 81))
                chunks.append(layer.last_weights)
    finally:
        layer.record_weights, layer.last_weights = False, None
    return torch.cat(chunks)


def support(pilot: PilotQ, root: Path, output_dir: Path, *, fit_factory: Callable[..., Any] = make_t_fit,
            device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit, from each fold's best checkpoint: the support quantities on that fold's
    validation rows, and (entmax arms) the channels never in any support on its training rows."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    report: dict[str, Any] = {"windows": WINDOWS, "tss_index": TSS_INDEX, "units": {}}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        entmax = ARM_MODELS[unit["arm"]] in ENTMAX_MODELS
        parts, dead = [], []
        for fold in FOLDS:
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                             _job_dir(output_dir, plan, unit, fold)))  # fmt: skip
            model = build_neural_model(settings)
            state = torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"]
            model.load_state_dict(state)
            model.eval()
            channels = model.config.primary_channels
            offsets = position_offsets(dataset["lock"], model.config.primary_capsules // channels)
            valid = [(x, y) for x, y, f in rows if f == fold]
            weights = _weights(model, [x for x, _ in valid])
            parts.append(batch_support(weights, torch.tensor([y for _, y in valid]), channels, offsets))
            if entmax:
                train = _weights(model, [x for x, _, f in rows if f != fold])
                used = (train.reshape(len(train), 2, channels, -1) > 0).any(-1).any(1).any(0)  # [C]
                dead.append(int((~used).sum()))
        merged = {key: torch.cat([p[key] for p in parts]) for key in parts[0]}
        entry = summarize_support(merged, entmax)
        entry["position_offsets"] = offsets
        if entmax:
            entry["dead_channels_by_fold"] = dead
        # shortcut: the support per epoch of section 6.1 needs a per-epoch record in training, which the
        # engine does not keep; only the best checkpoint is read. Upgrade before a support-over-training claim.
        report["units"][unit["key"]] = entry
    return report
