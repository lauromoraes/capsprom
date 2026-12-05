"""Pilot V (configs/modeling_pilot_v_v1.yaml): strand-swapped label augmentation (R-656, R-658, R-660).

Divergent-TSS exclusion (augmentation.divergent_exclusion, R-663): a training positive is not
augmented if an annotated TSS on the opposite strand lies within 25 bp of its own; the annotated
TSSs are the positive records of the dataset's own source collection.

Runner. V1 (lock) and V2 (oriented RC head, pilot U's U1) train on the four training folds plus the
reverse complement of each non-excluded training positive labeled 0, with the negatives weighted
so the loss keeps the positive share of the rows as given (`negative_class_weight`). V0 and V3 are
pilot U's U0 and U1 (design.reuse): `run` first reruns one fold job of each from pilot U's pinned
plan and stops unless the best epoch and validation MCC match. Fold jobs are pilot U's fits
(`ReconFit` through pilot Q), so validation rows and test files are never touched. `decide`
applies the contract's rule (V1 - V0 >= +delta on two datasets with the collapse guard, below
-delta on none); `diagnose` rescores validation rows from each best checkpoint.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from . import modeling_pilot_u as pu
from .data.eligibility_audit import tss_index_position
from .data.loading import sha256_file
from .dropout_pilot import curve_facts
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import PilotQ, _load, fit_config, make_fit, run_queue, unit_key
from .neural_training import NeuralTrainingConfig
from .recon_global import ReconFit, config_key
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

DIVERGENT_WINDOW_BP = 25

Locus = tuple[str, int, int, str]  # contig, 0-based start, end (exclusive), strand


def positive_tss(
    positives: Iterable[tuple[str, int]], loci: Mapping[str, list[Locus]]
) -> tuple[dict[str, tuple[str, int, str]], list[str]]:
    """TSS (contig, position, strand) of each positive ``(record_id, tss_index)`` with exactly one locus,
    and the record_ids that have none or several."""

    placed, unplaced = {}, []
    for record_id, index in positives:
        candidates = loci.get(record_id, [])
        if len(candidates) != 1:
            unplaced.append(record_id)
            continue
        contig, start, end, strand = candidates[0]
        placed[record_id] = (contig, tss_index_position(start, end, strand, index), strand)
    return placed, unplaced


def divergent_exclusions(
    train_positives: Iterable[str],
    tss: Mapping[str, tuple[str, int, str]],
    window: int = DIVERGENT_WINDOW_BP,
) -> list[str]:
    """Training positives with an annotated TSS on the opposite strand of the same contig within ``window`` bp."""

    by_strand: dict[tuple[str, str], list[int]] = {}
    for contig, position, strand in tss.values():
        by_strand.setdefault((contig, strand), []).append(position)
    for positions in by_strand.values():
        positions.sort()
    opposite = {"+": "-", "-": "+"}
    excluded = []
    for record_id in train_positives:
        if record_id not in tss:
            continue
        contig, position, strand = tss[record_id]
        others = by_strand.get((contig, opposite[strand]), [])
        if bisect_right(others, position + window) > bisect_left(others, position - window):
            excluded.append(record_id)
    return sorted(excluded)


# ---- contract -------------------------------------------------------------------------------------

ARMS = ("V0", "V1", "V2", "V3")
TRAINED = {"V1": "U0", "V2": "U1"}  # each trained arm takes the model and capsule of a pilot U arm
REUSED = {"V0": "U0", "V3": "U1"}  # design.reuse
CONTRACT_ARMS = {
    "V0": {"model_name": "capsprom_basic"},
    "V1": {"model_name": "capsprom_basic"},
    "V2": {"model_name": "capsprom_rc", "head": "oriented"},
    "V3": {"model_name": "capsprom_rc", "head": "oriented"},
}
# Pins that determine what runs. The contract's specification_file pin names the spec before its
# status lines were updated; it is documentation and is not checked (R-672).
COMPUTED_PINS = ("pilot_u_contract", "pilot_u_release", "pilot_u_plan", "pilot_u_decide", "eligibility_audit")
CHECK = {"seed": 42, "fold": 0}  # design.reuse.equivalence_check: the first dataset, seed 42, fold 0
EXCLUSIONS = Path("data/interim/modeling_pilot_v_v1/divergent_exclusions")
EXCLUSION_SUMMARY = Path("manifests/provenance/modeling_pilot_v_v1_exclusions/summary.json")


def load_pilot(config_path: Path, root: Path) -> tuple[PilotQ, PilotQ]:
    """The pilot V contract and pilot U's (pinned), checked against each other."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in COMPUTED_PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    if config["design"]["arms"] != list(ARMS):
        raise ValueError(f"pilot V arms must be {ARMS}")
    for arm, fields in CONTRACT_ARMS.items():
        if {k: config["arms"][arm].get(k) for k in fields} != fields:
            raise ValueError(f"arm {arm} must state {fields}")
    pilot_u = pu.load_pilot(root / inputs["pilot_u_contract"], root)
    if config["design"]["seeds"] != pilot_u.config["design"]["seeds"]:
        raise ValueError("pilot V seeds differ from pilot U's")
    u_rates = {d["dataset_id"]: d for d in pilot_u.config["design"]["datasets"]}
    for entry in config["design"]["datasets"]:
        u = u_rates[entry["dataset_id"]]
        if (entry["lock_trial"], entry["learning_rate"]) != (u["lock_trial"], u["learning_rate"]):
            raise ValueError(f"lock or rate of {entry['dataset_id']} differs from pilot U")
    if [e["dataset_id"] for e in config["design"]["datasets"]] != list(pilot_u.locks):
        raise ValueError("pilot V datasets differ from pilot U's")
    pilot = PilotQ(config_path, sha256_file(config_path), config, pilot_u.locks, root / "outputs" / config_path.stem)
    return pilot, pilot_u


# ---- augmentation ---------------------------------------------------------------------------------


def augment_rows(
    rows: Sequence[tuple[str, int, str]], excluded: set[str]
) -> tuple[list[tuple[str, int]], dict[str, float]]:
    """The rows as given, then the RC of each positive not in ``excluded`` labeled 0; with the
    negative weight that keeps the positive share of the loss as given."""

    out = [(x, y) for x, y, _ in rows]
    added = [(pu.reverse_complement(x), 0) for x, y, r in rows if y == 1 and r not in excluded]
    positives = sum(y for _, y, _ in rows)
    negatives = len(rows) - positives
    facts = {
        "rows_added": float(len(added)),
        "rows_excluded": float(sum(y == 1 and r in excluded for _, y, r in rows)),
        "training_positive_share": positives / (len(rows) + len(added)),
        "negative_class_weight": negatives / (negatives + len(added)),
    }
    return out + added, facts


def excluded_row_ids(root: Path, files: Mapping[str, str], list_path: Path) -> set[str]:
    """Row ids (as `read_dataset` names them) of the listed record_ids; each must be a training positive."""

    listed = {line for line in (root / list_path).read_text(encoding="utf-8").splitlines() if line}
    found = {}
    with (root / files["train_path"]).open(encoding="utf-8", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=1):
            if row["record_id"] in listed:
                if row["label"] != "1":
                    raise ValueError(f"excluded record is not a positive: {row['record_id']}")
                found[row["record_id"]] = f"row-{number:09d}"
    if set(found) != listed:
        raise ValueError(f"{len(listed - set(found))} excluded records are not in {files['train_path']}")
    return set(found.values())


def prepare_train_for(excluded: set[str]) -> Callable[..., Any]:
    def prepare(rows: list[tuple[str, int, str]], config: NeuralTrainingConfig):
        augmented, facts = augment_rows(rows, excluded)
        return augmented, dataclasses.replace(config, negative_class_weight=facts["negative_class_weight"]), facts

    return prepare


# ---- plan -----------------------------------------------------------------------------------------


def prepare_plan(pilot: PilotQ, pilot_u: PilotQ, root: Path, output_dir: Path) -> dict[str, Any]:
    """Pin the contract, pilot U's datasets (locks and files), the exclusion lists, the two check jobs,
    and the V1 and V2 units in a new plan."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    plan_u = json.loads((root / pilot.config["inputs"]["pilot_u_plan"]).read_text(encoding="utf-8"))
    if plan_u["config_sha256"] != pilot_u.sha256:
        raise ValueError("the pinned pilot U plan belongs to another contract")
    summary = json.loads((root / EXCLUSION_SUMMARY).read_text(encoding="utf-8"))
    if summary["contract_sha256"] != pilot.sha256:
        raise ValueError("the exclusion lists were built for another contract")
    datasets = []
    for d in plan_u["datasets"]:
        if d["lock"] != dict(pilot.locks[d["dataset_id"]]):
            raise ValueError("pilot U's plan lock differs from its contract")
        entry = summary["datasets"][d["dataset_id"]]
        list_path = EXCLUSIONS / f"{d['dataset_id']}.txt"
        if sha256_file(root / list_path) != entry["list_sha256"] or entry["train_sha256"] != d["files"]["train_sha256"]:
            raise ValueError(f"exclusion list of {d['dataset_id']} differs from its summary")
        rows = len(excluded_row_ids(root, d["files"], list_path))
        datasets.append({**d, "exclusion": {"path": list_path.as_posix(), "sha256": entry["list_sha256"], "rows": rows}})
    first = datasets[0]["dataset_id"]
    checks = []
    for arm in ("U0", "U1"):
        source = next(u for u in plan_u["units"] if u["key"] == unit_key(first, arm, CHECK["seed"]))
        job = source["jobs"][f"fold{CHECK['fold']}"]
        checks.append({"key": f"check--{unit_key(first, arm, CHECK['seed'])}", "dataset_id": first, "arm": arm,
                       "seed": CHECK["seed"], "fold": CHECK["fold"], "status": "pending",
                       "expected": {"best_epoch": job["best_epoch"], "best_validation_mcc": job["best_validation_mcc"]}})  # fmt: skip
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in TRAINED for seed in pilot.config["design"]["seeds"]
    ]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "pilot_u_plan_sha256": pilot.config["inputs"]["pilot_u_plan_sha256"],
            "datasets": datasets, "checks": checks, "units": units}  # fmt: skip
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def fit_factory_for(pilot_u: PilotQ) -> Callable[..., ReconFit]:
    """Fits of pilot V: a check job is pilot U's fit of U0 or U1; V1 and V2 add the augmentation."""

    factor = pu.rate_factor(pilot_u.config)

    def make(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path, *,
             release_sha256: str | None = None, device: str | None = None) -> ReconFit:  # fmt: skip
        base = TRAINED.get(unit["arm"], unit["arm"])
        fit = make_fit(pilot_u, root, plan, unit, output_dir, release_sha256=release_sha256,
                       device=device or "cuda", adjust=pu.adjust_for(base, factor))  # fmt: skip
        tags = {**fit.tags, "capsprom.pilot_config_sha256": pilot.sha256}
        fit = dataclasses.replace(fit, tags=tags, experiment_name=str(pilot.config["contract"]["name"]))
        if unit["arm"] in TRAINED:
            dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
            excluded = excluded_row_ids(root, dataset["files"], Path(dataset["exclusion"]["path"]))
            fit = dataclasses.replace(fit, prepare_train=prepare_train_for(excluded))
        return fit

    return make


def run(pilot: PilotQ, pilot_u: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None = None,
        limit: int | None = None, device: str | None = None,
        fit_factory: Callable[..., Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """The equivalence checks first (the run stops on a mismatch), then the V1 and V2 units in plan order."""

    release_sha256 = pilot.gate(release_path)
    factory = fit_factory or fit_factory_for(pilot_u)
    plan_path = output_dir / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    for check in plan["checks"]:
        if check["status"] == "pending":
            dataset = next(d for d in plan["datasets"] if d["dataset_id"] == check["dataset_id"])
            fit = factory(pilot, root, plan, check, output_dir, release_sha256=release_sha256, device=device)
            config = fit_config(dataset["lock"], check["arm"], int(check["seed"]))
            fit(config, check["dataset_id"], int(check["fold"]))
            job_dir = fit.output_dir / "jobs" / config_key(config) / check["dataset_id"] / f"fold-{check['fold']}"
            result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
            expected = check["expected"]
            same = result["best_epoch"] == expected["best_epoch"] and abs(
                float(result["best_validation_mcc"]) - float(expected["best_validation_mcc"])) <= pu.TIE  # fmt: skip
            check.update(status="passed" if same else "failed",
                         observed={"best_epoch": result["best_epoch"], "best_validation_mcc": result["best_validation_mcc"]})  # fmt: skip
            write_json_atomic(plan_path, plan)
        if check["status"] != "passed":
            raise RuntimeError(f"equivalence check {check['key']} failed: V0 and V3 must be rerun under a new release")
    ran = run_queue(pilot, root, output_dir, release_path=release_path, limit=limit, fit_factory=factory, device=device)
    return {"checks": {c["key"]: c["status"] for c in plan["checks"]}, "ran": ran}


# ---- decision -------------------------------------------------------------------------------------


def _arm_units(plan: Mapping[str, Any], plan_u: Mapping[str, Any], seeds: Sequence[int]):
    """(V arm, unit, source plan, from pilot U) for every completed unit of the four arms."""

    for unit in plan["units"]:
        yield unit["arm"], unit, plan, False
    for arm, source in REUSED.items():
        for unit in plan_u["units"]:
            if unit["arm"] == source and unit["seed"] in seeds:
                yield arm, unit, plan_u, True


def decide(plan: Mapping[str, Any], plan_u: Mapping[str, Any], config: Mapping[str, Any],
           output_dir: Path | None = None, output_dir_u: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """The contract's rule on completed units, with collapses, late starts, and augmentation facts."""

    delta = float(config["decision"]["delta_mcc"])
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[str, int] = {}
    late: dict[str, int] = {}
    facts: dict[str, dict[str, list[float]]] = {}
    for arm, unit, source, reused in _arm_units(plan, plan_u, config["design"]["seeds"]):
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        cell = f"{arm}/{unit['dataset_id']}"
        means.setdefault((unit["dataset_id"], arm), {})[int(unit["seed"])] = statistics.fmean(
            float(j["best_validation_mcc"]) for j in jobs)  # fmt: skip
        collapses[cell] = collapses.get(cell, 0) + sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs)
        root = output_dir_u if reused else output_dir
        if root is None:
            continue
        for fold in FOLDS:
            job_dir = pu._job_dir(root, source, unit, fold)
            if (job_dir / "state.json").exists():
                history = json.loads((job_dir / "state.json").read_text(encoding="utf-8"))["history"]
                late[cell] = late.get(cell, 0) + int(curve_facts(history)["late_start"])
            if not reused and (job_dir / "result.json").exists():
                result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
                for name in ("rows_added", "rows_excluded", "training_positive_share", "negative_class_weight"):
                    facts.setdefault(cell, {}).setdefault(name, []).append(float(result[name]))

    def median_difference(a: str, b: str) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        for dataset in datasets:
            left, right = means.get((dataset, a), {}), means.get((dataset, b), {})
            seeds = sorted(set(left) & set(right))
            out[dataset] = statistics.median(left[s] - right[s] for s in seeds) if seeds else None
        return out

    differences = {f"{a}_vs_{b}": median_difference(a, b) for a, b in (("V1", "V0"), ("V2", "V3"), ("V2", "V1"))}

    def rule(new: str, old: str) -> dict[str, Any]:
        values = differences[f"{new}_vs_{old}"]
        if None in values.values():
            return {"candidate": None}
        guarded = {d: collapses.get(f"{new}/{d}", 0) <= collapses.get(f"{old}/{d}", 0) for d in datasets}
        up = [d for d, v in values.items() if v >= delta - pu.TIE and guarded[d]]
        down = [d for d, v in values.items() if v < -delta - pu.TIE]
        return {"datasets_up": up, "datasets_down": down, "collapse_guard_holds": guarded,
                "candidate": len(up) >= 2 and not down}  # fmt: skip

    return {
        "delta_mcc": delta,
        "checks": {c["key"]: {k: c.get(k) for k in ("status", "expected", "observed")} for c in plan["checks"]},
        "median_differences": differences,
        "v1_rule": rule("V1", "V0"),
        "v2_vs_v3_secondary": rule("V2", "V3"),
        "collapses": collapses,
        "late_starts": late if output_dir is not None else None,
        "augmentation": {cell: {k: statistics.fmean(v) for k, v in f.items()} for cell, f in facts.items()},
    }


# ---- diagnostics ----------------------------------------------------------------------------------


def diagnose(pilot: PilotQ, pilot_u: PilotQ, root: Path, output_dir: Path, output_dir_u: Path, *,
             device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit of the four arms, from each fold's best checkpoint on that fold's validation
    rows only: strand rejection (validation positives whose RC is classed negative) and the R-430
    score gap between a row and its RC, by class."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .models.capsprom import binary_capsule_predictions
    from .models.capsprom_rc import reverse_complement_one_hot
    from .neural_training import build_neural_model, encode_one_hot
    from .recon_global import model_contract

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    plan_u = json.loads((root / pilot.config["inputs"]["pilot_u_plan"]).read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256 or plan_u["config_sha256"] != pilot_u.sha256:
        raise ValueError("pilot plan and config hashes differ")
    factory = fit_factory_for(pilot_u)
    report: dict[str, Any] = {}
    for arm, unit, source, reused in _arm_units(plan, plan_u, pilot.config["design"]["seeds"]):
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in source["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = pu.read_rows(root, dataset["files"])
        base = output_dir_u if reused else output_dir
        fit = (pu.make_u_fit(pilot_u, root, source, unit, base, device=device) if reused
               else factory(pilot, root, source, unit, base, device=device))  # fmt: skip
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        gaps: dict[int, list[float]] = {0: [], 1: []}
        rejected: list[bool] = []
        for fold in FOLDS:
            job_dir = pu._job_dir(base, source, unit, fold)
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training),
                                                             fit.seed, job_dir))  # fmt: skip
            model = build_neural_model(settings)
            state = torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"]
            model.load_state_dict(state)
            model.eval()
            valid = [(x, y) for x, y, f in rows if f == fold]
            features = encode_one_hot([x for x, _ in valid], 81)
            with torch.no_grad():
                forward, _ = binary_capsule_predictions(model(features).scores)
                reverse, reverse_class = binary_capsule_predictions(model(reverse_complement_one_hot(features)).scores)
            for (_, y), f, r, c in zip(valid, forward.tolist(), reverse.tolist(), reverse_class.tolist()):
                gaps[y].append(f - r)
                if y == 1:
                    rejected.append(c == 0)
        report[f"{arm}--{unit['dataset_id']}--s{unit['seed']}"] = {
            "source_unit": unit["key"], "rows": len(gaps[0]) + len(gaps[1]),
            "strand_rejection": statistics.fmean(rejected),
            "mean_difference_negatives": statistics.fmean(gaps[0]),
            "mean_difference_positives": statistics.fmean(gaps[1]),
            "mean_absolute_gap_negatives": statistics.fmean(abs(g) for g in gaps[0]),
            "mean_absolute_gap_positives": statistics.fmean(abs(g) for g in gaps[1]),
        }  # fmt: skip
    return report
