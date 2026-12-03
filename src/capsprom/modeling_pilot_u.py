"""Modeling pilot U: the oriented RC capsule head at the G3 locks (configs/modeling_pilot_u_v1.yaml;
R-535, R-545, R-553).

Four arms (U0 to U3) on the pilot R trio, seeds 42 to 46, and the five inner folds of training
contract v2. A fold job is a G3 trial fit through the pilot Q machinery (`ReconFit` over the
contract-v2 materialized training file, which never opens a test file). Every arm's `adjust`
applies the contract's training changes (F1 and twice the lock's learning rate) and swaps the
model: U1 is pilot R's R2, U2 the signed tied head with the oriented bias, U3 the same head with
the bias fixed at 0. The plan and queue are those of pilot Q (`modeling_pilot_q.run_unit`).

`decide` applies the contract's rule (U2 - U1 >= -delta and U2 - U3 >= +delta on every dataset,
R-551) and adds collapses and late starts per arm. `diagnose` trains nothing: it rescores the
validation rows of each completed fold from its best checkpoint (RC gap and class changes for
every arm; for U2 the norm of beta, the oriented share, position maps, and the -10 symmetry
diagnostic against a PWM built in `prepare` from the four training folds only).
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .data.loading import sha256_file
from .dropout_pilot import curve_facts
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, lock_capsule, make_fit, unit_key
from .models.capsprom import CapsProm
from .models.capsprom_rc import CapsPromRC, CapsPromRCConfig
from .neural_training import SIGNED_MINUS_DIMS, NeuralTrainingConfig
from .recon_global import ReconFit, config_key
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

ARMS = ("U0", "U1", "U2", "U3")
ENGINE_MODELS = {"U0": "capsprom_basic", "U1": "capsprom_rc", "U2": "capsprom_rc_signed",
                 "U3": "capsprom_rc_signed_unbiased"}  # fmt: skip
CONTRACT_ARMS = {  # the model fields the contract must state for each arm
    "U0": {"model_name": "capsprom_basic"},
    "U1": {"model_name": "capsprom_rc", "head": "oriented"},
    "U2": {
        "model_name": "capsprom_rc",
        "head": "signed",
        "rc_minus_dims": SIGNED_MINUS_DIMS,
        "oriented_bias": True,
    },
    "U3": {
        "model_name": "capsprom_rc",
        "head": "signed",
        "rc_minus_dims": SIGNED_MINUS_DIMS,
        "oriented_bias": False,
    },
}
TIE = 1e-12  # a difference equal to a bound within this reaches it

# -10 PWM (spec section 5): 81-nt windows with the TSS at index 60 (offset 0).
TSS_INDEX = 60
MINUS10_CONSENSUS = "TATAAT"
MINUS10_STARTS = range(TSS_INDEX - 16, TSS_INDEX - 7)  # hexamer starts at offsets -16 to -8
DIVERGENT_SHIFT = (
    1  # an opposite-strand TSS 18 bp upstream puts its -10 at offsets -11..-6, one past -12..-7
)
DIVERGENT_SLACK = (
    2  # the opposite-strand hexamer may start within +/-2 of that place (7 to 25 bp offsets)
)
PSEUDOCOUNT = 0.5
BASES = "ACGT"
COMPLEMENT = str.maketrans("ACGT", "TGCA")


def _count(module) -> int:
    return sum(p.numel() for p in module.parameters() if p.requires_grad)


def rate_factor(config: Mapping[str, Any]) -> float:
    """The learning-rate factor of `design.training_changes` ('<factor> x the lock's learning rate')."""

    changes = config["design"]["training_changes"]
    if str(changes["vote_scaling"]).split()[0] != "inverse_sqrt":
        raise ValueError("training_changes.vote_scaling must be inverse_sqrt (F1)")
    match = re.match(r"(\d+(?:\.\d+)?) x the lock's learning rate", str(changes["learning_rate"]))
    if match is None:
        raise ValueError(
            "training_changes.learning_rate must read '<factor> x the lock's learning rate'"
        )
    return float(match.group(1))


def arm_capsule(capsule, arm: str):
    """The capsule config of an arm from the lock's: F1 everywhere, even primary channels for the RC arms."""

    capsule = dataclasses.replace(capsule, stem_normalization="none", vote_scaling="inverse_sqrt")
    if arm == "U0":
        return capsule
    return dataclasses.replace(
        capsule, primary_channels=capsule.primary_channels + capsule.primary_channels % 2
    )


def arm_parameter_counts(lock: Mapping[str, Any]) -> dict[str, int]:
    capsule = lock_capsule(lock)
    counts = {"U0": _count(CapsProm(arm_capsule(capsule, "U0")))}
    for arm in ARMS[1:]:
        fields = {k: v for k, v in CONTRACT_ARMS[arm].items() if k != "model_name"}
        counts[arm] = _count(
            CapsPromRC(CapsPromRCConfig(**dataclasses.asdict(arm_capsule(capsule, arm)), **fields))
        )
    return counts


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the pilot U contract; check its pins, arms, training changes, rates, and arm sizes."""

    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if config["design"]["arms"] != list(ARMS):
        raise ValueError(f"pilot U arms must be {ARMS}")
    for arm, fields in CONTRACT_ARMS.items():
        if {k: config["arms"][arm].get(k) for k in fields} != fields:
            raise ValueError(f"arm {arm} must state {fields}")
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
        if config.model_name != ENGINE_MODELS["U0"]:
            raise ValueError("every pilot U arm starts from the locked CapsProm")
        return dataclasses.replace(config, model_name=ENGINE_MODELS[arm], capsule=arm_capsule(config.capsule, arm),
                                   learning_rate=config.learning_rate * factor)  # fmt: skip

    return adjust


def make_u_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
               **options: Any) -> ReconFit:  # fmt: skip
    """The pilot Q fit of a unit with the adjust of its pilot U arm."""

    return make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"], rate_factor(pilot.config)),
                    **options)  # fmt: skip


# ---- rows and the -10 PWM ----------------------------------------------------------------------


def read_rows(root: Path, files: Mapping[str, str]) -> list[tuple[str, int, int]]:
    """(sequence, label, inner fold) of every row of a materialized training file, as `ReconFit` reads them."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset

    train_path, manifest_path = root / files["train_path"], root / files["fold_manifest"]
    if (
        sha256_file(train_path) != files["train_sha256"]
        or sha256_file(manifest_path) != files["fold_manifest_sha256"]
    ):
        raise ValueError(f"materialized files changed: {files['train_path']}")
    data_config = DataConfig(
        train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
        max_test_samples=None, random_seed=0,
    )  # fmt: skip
    split = read_dataset(train_path, data_config, max_samples=None)
    folds = _read_fold_assignments(manifest_path)
    return [
        (x, int(y), int(folds[row]))
        for x, y, row in zip(split.sequences, split.labels, split.row_ids)
    ]


def reverse_complement(sequence: str) -> str:
    return sequence.translate(COMPLEMENT)[::-1]


def pwm_score(pwm: Sequence[Sequence[float]], hexamer: str) -> float:
    return sum(row[BASES.index(base)] for row, base in zip(pwm, hexamer, strict=True))


def build_pwm(positives: Iterable[str], background: Iterable[str]) -> list[list[float]]:
    """A sigma70 -10 PWM (log2 odds): in each positive, the hexamer in MINUS10_STARTS closest to TATAAT
    (ties to the start nearest offset -12), counted with a pseudocount against the base frequencies
    of the background rows."""

    totals = dict.fromkeys(BASES, 1.0)
    for sequence in background:
        for base in sequence:
            totals[base] += 1
    norm = sum(totals.values())
    frequency = {base: totals[base] / norm for base in BASES}
    counts = [dict.fromkeys(BASES, PSEUDOCOUNT) for _ in MINUS10_CONSENSUS]
    used = 0
    for sequence in positives:
        start = min(MINUS10_STARTS, key=lambda s: (sum(a != b for a, b in zip(sequence[s:s + 6], MINUS10_CONSENSUS)),
                                                   abs(s - (TSS_INDEX - 12))))  # fmt: skip
        for row, base in zip(counts, sequence[start : start + 6]):
            row[base] += 1
        used += 1
    if not used:
        raise ValueError("a -10 PWM needs at least one positive")
    return [[math.log2(row[b] / sum(row.values()) / frequency[b]) for b in BASES] for row in counts]


def minus10_symmetry(pwm: Sequence[Sequence[float]], sequence: str) -> dict[str, float]:
    """The best -10 match of the window (forward) and the opposite-strand match at the divergent
    place (reverse): the hexamer of the RC strand starting within DIVERGENT_SLACK of the forward
    start plus DIVERGENT_SHIFT (Warman et al. 2021)."""

    forward_start = max(
        MINUS10_STARTS,
        key=lambda s: (pwm_score(pwm, sequence[s : s + 6]), -abs(s - (TSS_INDEX - 12))),
    )
    rc = reverse_complement(sequence)
    length = len(sequence)
    places = range(
        forward_start + DIVERGENT_SHIFT - DIVERGENT_SLACK,
        forward_start + DIVERGENT_SHIFT + DIVERGENT_SLACK + 1,
    )
    # forward indices [a, a+5] read on the RC strand are rc[length-6-a : length-a]
    reverse = max(
        pwm_score(pwm, rc[length - 6 - a : length - a]) for a in places if 0 <= a <= length - 6
    )
    return {"forward": pwm_score(pwm, sequence[forward_start:forward_start + 6]), "reverse": reverse,
            "forward_start": forward_start}  # fmt: skip


def minus10_pwms(
    rows: Mapping[str, Sequence[tuple[str, int, int]]],
) -> dict[str, dict[str, list[list[float]]]]:
    """Per dataset and inner fold, the PWM of the four training folds (no row of the fold enters it)."""

    return {
        dataset: {f"fold{k}": build_pwm((x for x, y, f in items if y == 1 and f != k), (x for x, _, f in items if f != k))
                  for k in FOLDS}
        for dataset, items in rows.items()
    }  # fmt: skip


# ---- plan ---------------------------------------------------------------------------------------


def prepare_plan(pilot: PilotQ, files: Mapping[str, Mapping[str, str]], pwms: Mapping[str, Any],
                 output_dir: Path) -> dict[str, Any]:  # fmt: skip
    """Pin the contract, the locks, each dataset's materialized files, and the -10 PWMs in a new plan."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    if set(pwms) != set(pilot.locks) or any(
        set(p) != {f"fold{k}" for k in FOLDS} for p in pwms.values()
    ):
        raise ValueError("a -10 PWM is needed for every dataset and fold")
    output_dir.mkdir(parents=True, exist_ok=True)
    pwm_path = output_dir / "minus10_pwm.json"
    write_json_atomic(pwm_path, dict(pwms))
    datasets = [
        {"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])}
        for d in pilot.locks
    ]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in ARMS for seed in pilot.config["design"]["seeds"]
    ]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "datasets": datasets, "units": units,
            "minus10_pwm": {"path": pwm_path.name, "sha256": sha256_file(pwm_path)}}  # fmt: skip
    write_json_atomic(plan_path, plan)
    return plan


def _job_dir(output_dir: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], fold: int) -> Path:
    lock = next(d["lock"] for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    config = fit_config(lock, unit["arm"], int(unit["seed"]))
    return (
        output_dir
        / "units"
        / unit["key"]
        / "jobs"
        / config_key(config)
        / unit["dataset_id"]
        / f"fold-{fold}"
    )


# ---- decision -------------------------------------------------------------------------------------


def decide(
    plan: Mapping[str, Any], config: Mapping[str, Any], output_dir: Path | None = None
) -> dict[str, Any]:
    """The contract's rule on completed units, with collapses (and late starts when the job states are present)."""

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

    def median_difference(a: str, b: str) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        for dataset in datasets:
            left, right = means.get((dataset, a), {}), means.get((dataset, b), {})
            seeds = sorted(set(left) & set(right))
            out[dataset] = statistics.median(left[s] - right[s] for s in seeds) if seeds else None
        return out

    differences = {f"{a}_vs_{b}": median_difference(a, b) for a, b in
                   (("U2", "U1"), ("U2", "U3"), ("U3", "U1"), ("U1", "U0"))}  # fmt: skip

    def holds(name: str, bound: float) -> bool | None:
        values = differences[name].values()
        return None if None in values else all(v >= bound - TIE for v in values)

    matches, beta_helps = holds("U2_vs_U1", -delta), holds("U2_vs_U3", delta)
    return {
        "delta_mcc": delta,
        "median_differences": differences,
        "u2_matches_u1": matches,
        "u2_beats_u3": beta_helps,
        "u2_kept": None if None in (matches, beta_helps) else bool(matches and beta_helps),
        "head_needs_no_orientation": holds("U3_vs_U1", -delta),
        "collapses": collapses,
        "late_starts": late if output_dir is not None else None,
        "parameter_counts": config["parameter_matching"]["counts"],
    }


# ---- diagnostics ----------------------------------------------------------------------------------


def head_terms(model, features) -> dict[str, Any]:
    """For the signed head with beta: <s_j-, beta_j>, ||s_j + beta_j||^2 (both [B, J]), and the position
    map of the oriented term summed over strands and capsule types ([B, J, positions])."""

    routing = model.digit_capsules
    routing.record_routing = True
    try:
        model(features)
        _, _, summed = routing.last_routing
    finally:
        routing.record_routing, routing.last_routing = False, None
    b = routing.minus_dims
    inner = (summed[..., -b:] * routing.beta).sum(-1)
    total = (summed + routing.readout_bias).square().sum(-1)
    maps = model.oriented_contributions(features).sum(dim=(2, 3))
    return {"inner": inner, "total": total, "maps": maps}


def position_centers(lock: Mapping[str, Any], positions: int) -> list[float]:
    """Offset from the TSS of the centre of each primary capsule position's receptive field."""

    span = int(lock["convolution_kernel"]) + int(lock["primary_kernel"]) - 2
    return [t * int(lock["primary_stride"]) + span / 2 - TSS_INDEX for t in range(positions)]


def _spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    if len(x) < 3:
        return None
    import pandas as pd

    value = pd.Series(list(x)).corr(pd.Series(list(y)), method="spearman")
    return None if value != value else float(value)  # NaN for a constant series


def diagnose(pilot: PilotQ, root: Path, output_dir: Path, *, fit_factory: Callable[..., Any] = make_u_fit,
             device: str = "cpu") -> dict[str, Any]:  # fmt: skip
    """Per completed unit, from each fold's best checkpoint on that fold's validation rows only."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .models.capsprom import binary_capsule_predictions
    from .models.capsprom_rc import reverse_complement_one_hot
    from .neural_training import build_neural_model, encode_one_hot
    from .recon_global import model_contract

    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    pwm_path = output_dir / plan["minus10_pwm"]["path"]
    if sha256_file(pwm_path) != plan["minus10_pwm"]["sha256"]:
        raise ValueError("the -10 PWM file differs from the plan")
    pwms = json.loads(pwm_path.read_text(encoding="utf-8"))
    report: dict[str, Any] = {}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        gaps, by_class, flips = [], {0: [], 1: []}, []
        betas, shares, maps, symmetry = (
            [],
            {0: [], 1: []},
            {},
            {"reverse": [], "forward": [], "oriented": []},
        )
        for fold in FOLDS:
            job_dir = _job_dir(output_dir, plan, unit, fold)
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training),
                                                             fit.seed, job_dir))  # fmt: skip
            model = build_neural_model(settings)
            state = torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)[
                "model_state"
            ]
            model.load_state_dict(state)
            model.eval()
            valid = [(x, y) for x, y, f in rows if f == fold]
            features = encode_one_hot([x for x, _ in valid], 81)
            labels = [y for _, y in valid]
            with torch.no_grad():
                forward, forward_class = binary_capsule_predictions(model(features).scores)
                reverse, reverse_class = binary_capsule_predictions(
                    model(reverse_complement_one_hot(features)).scores
                )
                terms = head_terms(model, features) if unit["arm"] == "U2" else None
            for f, r, y in zip(forward.tolist(), reverse.tolist(), labels):
                gaps.append(abs(f - r))
                by_class[y].append(f - r)
            flips.extend((forward_class != reverse_class).tolist())
            if terms is None:
                continue
            betas.append(torch.linalg.vector_norm(model.digit_capsules.beta, dim=-1).tolist())
            share = (2 * terms["inner"] / terms["total"]).tolist()  # [B, J]
            for j in (0, 1):
                shares[j].extend(row[j] for row in share)
            for y in (0, 1):
                chosen = [i for i, label in enumerate(labels) if label == y]
                if chosen:
                    maps.setdefault(y, []).append(
                        (len(chosen), terms["maps"][chosen].mean(0).tolist())
                    )
            oriented = terms["inner"].abs().sum(-1).tolist()
            for (x, y), magnitude in zip(valid, oriented):
                if y == 1:
                    scores = minus10_symmetry(pwms[unit["dataset_id"]][f"fold{fold}"], x)
                    symmetry["reverse"].append(scores["reverse"])
                    symmetry["forward"].append(scores["forward"])
                    symmetry["oriented"].append(magnitude)
        entry: dict[str, Any] = {
            "rows": len(gaps), "mean_absolute_gap": statistics.fmean(gaps),
            "mean_difference_negatives": statistics.fmean(by_class[0]) if by_class[0] else None,
            "mean_difference_positives": statistics.fmean(by_class[1]) if by_class[1] else None,
            "class_change_share": statistics.fmean(flips),
        }  # fmt: skip
        if unit["arm"] == "U2":
            positions = len(next(iter(maps.values()))[0][1][0])  # first label, first fold, class 0
            entry["position_center_offsets"] = position_centers(dataset["lock"], positions)
            entry["beta_norm_by_class"] = [statistics.fmean(b[j] for b in betas) for j in (0, 1)]
            entry["oriented_share_by_class"] = [statistics.fmean(shares[j]) for j in (0, 1)]
            entry["position_map_by_label"] = {  # class j -> positions, weighted by validation rows per fold
                f"label{y}": [[sum(n * m[j][t] for n, m in parts) / sum(n for n, _ in parts)
                               for t in range(len(parts[0][1][j]))] for j in (0, 1)]
                for y, parts in maps.items()
            }  # fmt: skip
            entry["minus10"] = {
                "positives": len(symmetry["oriented"]),
                "spearman_reverse_vs_oriented": _spearman(
                    symmetry["reverse"], symmetry["oriented"]
                ),
                "median_forward": statistics.median(symmetry["forward"])
                if symmetry["forward"]
                else None,
                "median_reverse": statistics.median(symmetry["reverse"])
                if symmetry["reverse"]
                else None,
            }
        report[unit["key"]] = entry
    return report
