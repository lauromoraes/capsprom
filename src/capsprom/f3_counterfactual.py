"""F3 counterfactual (configs/capsprom_f3_counterfactual_v1.yaml, R-749): the 16 collapsed fits
of the residual block pilot v2, resumed from their latest checkpoints with the F3 patience floor.

`run` checks the gate, then retrains the shortest fit from scratch with F3 (the equivalence
check). Only if its first epochs match the returned history does it copy each fit's state and
checkpoints to a new folder, rewrite the copy's contract for F3 with the stale counter at 0, and
resume it to epoch 50. `read` applies the contract's readout. The source run folder is only
read, and no test file is read.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml

from .data.loading import sha256_file
from .neural_training import NeuralTrainingConfig
from .residual_pilot_v2 import ARMS, FOLD, adjust_for, job_dir, load_pilot
from .state import write_json_atomic

FLOOR = 0.05  # patience_floor_mcc, and the collapse threshold of the readout
TOLERANCE = 1e-6
COMPARED = ("training_loss", "validation_loss", "validation_mcc")
SATURATED, DEAD = 4.36, 0.3  # class-capsule pre-squash norm (M-20f, R-652)
OUTPUT = Path("outputs/capsprom_f3_counterfactual_v1")
GATE = "training_enabled"
PINS = ("precedent", "training_contract", "materialization_record")


def load(path: Path, root: Path) -> dict[str, Any]:
    """The contract with its pins checked, the residual v2 contract, and the materialization record."""

    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = contract["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(
                f"pinned file hash differs from the counterfactual contract: {inputs[key]}"
            )
    contract["_sha256"] = sha256_file(path)
    contract["_pilot"] = load_pilot(root / inputs["precedent"], root)
    contract["_record"] = json.loads(
        (root / inputs["materialization_record"]).read_text(encoding="utf-8")
    )
    return contract


def name(fit: Mapping[str, Any]) -> str:
    return f"seed-{fit['seed']}/{fit['arm']}/{fit['base']}/{fit['dataset']}"


def identity(fit: Mapping[str, Any]) -> str:
    return f"cdbprom-prokaryotic-{fit['dataset']}.recon-genomic-v3"


def base(contract: Mapping[str, Any], fit: Mapping[str, Any]) -> dict[str, Any]:
    """The fit's base configuration without its id, as `run_recon_screening` passes it."""

    (config,) = [b for b in contract["_pilot"]["base_configurations"] if b["id"] == fit["base"]]
    return {k: v for k, v in config.items() if k != "id"}


def folder(contract: Mapping[str, Any], output_root: Path, fit: Mapping[str, Any]) -> Path:
    return job_dir(output_root, fit["seed"], fit["arm"], base(contract, fit), identity(fit))


def source_root_of(contract: Mapping[str, Any], source_root: Path) -> Path:
    return source_root / contract["_pilot"]["execution"]["output_root"]


def files(contract: Mapping[str, Any], source_root: Path, dataset_id: str) -> dict[str, str]:
    """The training file and fold manifest in the source run folder, checked against the record."""

    from .recon_global import materialized_files

    found = materialized_files(contract["_pilot"]["_training"], source_root, dataset_id)
    entry = contract["_record"]["datasets"][dataset_id]
    if (found["train_sha256"], found["fold_manifest_sha256"]) != (
        entry["train"]["sha256"], entry["fold_manifest"]["sha256"],
    ):  # fmt: skip
        raise ValueError(
            f"materialized files of {dataset_id} differ from the materialization record"
        )
    return found


def training(device: str) -> dict[str, Any]:
    from .recon_global import RUNNER_CONTRACT_VERSION

    return {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": device,
            "maximum_epochs": 50, "patience": 15}  # fmt: skip


def adjust(
    fit: Mapping[str, Any], floor: float | None
) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    residual = adjust_for(*ARMS[fit["arm"]])
    return lambda config: dataclasses.replace(residual(config), patience_floor_mcc=floor)


def settings(
    contract: Mapping[str, Any], fit: Mapping[str, Any], job: Path, device: str, floor: float | None
) -> NeuralTrainingConfig:
    """The engine config of one fit in `job`, as `ReconFit` builds it."""

    from .canonical_neural import _canonical_training_config
    from .recon_global import model_contract

    config = _canonical_training_config(
        model_contract("capsprom", base(contract, fit), training(device)), int(fit["seed"]), job
    )
    return adjust(fit, floor)(config)


def full_contract(config: NeuralTrainingConfig, state: Mapping[str, Any]) -> dict[str, Any]:
    """The contract `run_training_with_validation` hashes into the state."""

    from .neural_training import _serializable_contract

    contract = _serializable_contract(config)
    contract["selection_manifest_sha256"] = state["contract"]["selection_manifest_sha256"]
    contract["validation_fold"] = FOLD
    return contract


def _without_paths(contract: Mapping[str, Any]) -> dict[str, Any]:
    """The contract as its state stores it (JSON, so tuples are lists), without its two paths."""

    return {
        k: v
        for k, v in json.loads(json.dumps(contract)).items()
        if k not in ("checkpoint_path", "state_path")
    }


def prepare(contract: Mapping[str, Any], fit: Mapping[str, Any], source_root: Path, target: Path,
            device: str) -> Path:  # fmt: skip
    """Copy one fit's state and checkpoints to `target`, rewritten for F3; the source is only read."""

    from .neural_training import _latest_checkpoint_path

    source = folder(contract, source_root_of(contract, source_root), fit)
    destination = folder(contract, target, fit)
    if (destination / "state.json").exists():  # prepared earlier; the trainer owns it now
        return destination
    raw = (source / "state.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != fit["state_sha256"]:
        raise ValueError(f"the returned state of {name(fit)} differs from its pin")
    state = json.loads(raw)
    old = settings(contract, fit, source, device, None)
    if _without_paths(full_contract(old, state)) != _without_paths(state["contract"]):
        raise ValueError(
            f"the current code does not rebuild the residual v2 contract of {name(fit)}"
        )
    new = full_contract(settings(contract, fit, destination, device, FLOOR), state)
    destination.mkdir(parents=True, exist_ok=True)
    for checkpoint in (old.checkpoint_path, _latest_checkpoint_path(old.checkpoint_path)):
        shutil.copy2(checkpoint, destination / checkpoint.name)
    digest = hashlib.sha256(
        json.dumps(new, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    write_json_atomic(destination / "state.json",
                      {**state, "contract": new, "contract_sha256": digest, "stale_epochs": 0})  # fmt: skip
    return destination


def train(contract: Mapping[str, Any], fit: Mapping[str, Any], source_root: Path, output_root: Path,
          device: str, tags: Mapping[str, str]) -> None:  # fmt: skip
    """One F3 fit through `ReconFit`; it resumes from a state already in its job folder."""

    from .recon_global import ReconFit

    dataset_id = identity(fit)
    ReconFit(
        model="capsprom",
        root=source_root,
        output_dir=output_root / f"seed-{fit['seed']}" / fit["arm"],
        datasets={dataset_id: files(contract, source_root, dataset_id)},
        training=training(device),
        seed=int(fit["seed"]),
        tracking_uri=f"sqlite:///{(output_root.parent / 'mlflow.db').as_posix()}",
        experiment_name=contract["contract"]["name"],
        tags={**tags, "capsprom.arm": fit["arm"], "capsprom.f3_part": output_root.name},
        adjust=adjust(fit, FLOOR),
    )(base(contract, fit), dataset_id, FOLD)


def history(path: Path) -> list[dict[str, Any]]:
    return json.loads((path / "state.json").read_text(encoding="utf-8"))["history"]


def max_difference(one: list[dict[str, Any]], two: list[dict[str, Any]], epochs: int) -> float:
    if len(one) < epochs or len(two) < epochs:
        return float("inf")
    return max(abs(a[key] - b[key]) for a, b in zip(one[:epochs], two[:epochs]) for key in COMPARED)


def shortest(contract: Mapping[str, Any]) -> Mapping[str, Any]:
    fits = contract["design"]["fits"]
    least = min(f["epochs_run"] for f in fits)
    (fit,) = [f for f in fits if f["epochs_run"] == least]
    return fit


def run(
    contract: Mapping[str, Any],
    root: Path,
    *,
    source_root: Path,
    release_path: Path | None,
    device: str = "cuda",
    train: Callable[..., None] = train,
) -> dict[str, Any]:
    """The equivalence check, then the 16 resumed fits; a completed fit is never rerun."""

    from .recon_global import check_release

    gates = contract["execution_gates"]
    if gates.get("owner_design_approval") is not True:
        raise ValueError("the F3 counterfactual is not approved by the owner")
    if gates.get("test_evaluation_enabled"):
        raise ValueError("the F3 counterfactual never reads a test partition")
    tags = {"capsprom.contract_sha256": contract["_sha256"]}
    if gates.get(GATE) is not True:
        if release_path is None:
            raise ValueError(f"{GATE} is closed in the contract and no release was given")
        tags["capsprom.release_sha256"] = check_release(
            release_path, "contract_sha256", contract["_sha256"], GATE
        )
    output = root / OUTPUT
    progress_path = output / "progress.json"
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.exists() else {}
    )

    check = shortest(contract)
    if "equivalence" not in progress:
        train(contract, check, source_root, output / "equivalence", device, tags)
        returned = history(folder(contract, source_root_of(contract, source_root), check))
        difference = max_difference(history(folder(contract, output / "equivalence", check)), returned,
                                    check["epochs_run"])  # fmt: skip
        progress["equivalence"] = {"fit": name(check), "epochs": check["epochs_run"],
                                   "max_abs_difference": difference, "passes": difference <= TOLERANCE}  # fmt: skip
        write_json_atomic(progress_path, progress)
    if not progress["equivalence"]["passes"]:
        return {"stage": "equivalence", "equivalence": progress["equivalence"], "resumed": 0}

    for fit in contract["design"]["fits"]:
        if name(fit) in progress.get("fits", {}):
            continue
        try:
            prepare(contract, fit, source_root, output / "resumed", device)
            train(contract, fit, source_root, output / "resumed", device, tags)
            outcome = {"status": "completed"}
        except Exception as exc:  # recorded, so a deterministic failure does not block the rest
            outcome = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
        progress.setdefault("fits", {})[name(fit)] = outcome
        write_json_atomic(progress_path, progress)
    done = progress.get("fits", {})
    return {"stage": "resumed", "equivalence": progress["equivalence"],
            "completed": sum(v["status"] == "completed" for v in done.values()),
            "failed": sorted(k for k, v in done.items() if v["status"] == "failed")}  # fmt: skip


def collapse_type(norms: list[float]) -> str:
    """M-20f: saturated if a class capsule's median pre-squash norm is above 4.36, dead if every
    one is below 0.3, otherwise neither. A collapsed fit has two class medians, and the spec
    names one norm, so the largest decides."""

    largest = max(norms)
    return "saturated" if largest > SATURATED else "dead" if largest < DEAD else "neither"


def decision(escapes: int, completed: int, fits: int) -> str:
    if completed < fits:
        return "incomplete"
    if escapes >= fits / 4:  # a quarter: 4 of the 16
        return "adoption_test_met"
    return "drop_test_met" if escapes == 0 else "neither_test_met"


def read(
    contract: Mapping[str, Any],
    root: Path,
    *,
    source_root: Path,
    diagnose: Callable[[NeuralTrainingConfig, list[str]], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """The readout fixed in the contract; trains nothing, reads no test file, runs on CPU."""

    from .residual_pilot_v2 import diagnose_checkpoint, validation_rows

    diagnose = diagnose or diagnose_checkpoint
    output = root / OUTPUT
    progress = json.loads((output / "progress.json").read_text(encoding="utf-8"))
    rows: dict[str, list[str]] = {}
    report: dict[str, Any] = {}
    for fit in contract["design"]["fits"]:
        if progress.get("fits", {}).get(name(fit), {}).get("status") != "completed":
            report[name(fit)] = {
                "status": progress.get("fits", {}).get(name(fit), {}).get("status", "not_run")
            }
            continue
        dataset_id = identity(fit)
        if dataset_id not in rows:
            rows[dataset_id] = validation_rows(
                source_root, files(contract, source_root, dataset_id)
            )
        resumed = folder(contract, output / "resumed", fit)
        state = json.loads((resumed / "state.json").read_text(encoding="utf-8"))
        first = next((h["epoch"] for h in state["history"] if h["validation_mcc"] >= FLOOR), None)
        original = settings(
            contract, fit, folder(contract, source_root_of(contract, source_root), fit), "cpu", None
        )
        norms = list(diagnose(original, rows[dataset_id])["class_presquash_norm_median"])
        entry = {
            "status": "completed",
            "escaped": state["best_validation_mcc"] >= FLOOR,
            "first_epoch_at_floor": first,
            "best_validation_mcc": state["best_validation_mcc"],
            "best_epoch": state["best_epoch"],
            "epochs_run": state["epochs_completed"],
            "original_class_presquash_norm_median": norms,
            "original_type": collapse_type(norms),
        }
        if entry["escaped"]:
            norms = list(diagnose(settings(contract, fit, resumed, "cpu", FLOOR), rows[dataset_id])
                         ["class_presquash_norm_median"])  # fmt: skip
            entry |= {"new_class_presquash_norm_median": norms, "new_type": collapse_type(norms)}
        report[name(fit)] = entry
    escapes = sum(bool(v.get("escaped")) for v in report.values())
    completed = sum(v["status"] == "completed" for v in report.values())
    check = shortest(contract)
    resumed_check = folder(contract, output / "resumed", check)
    agreement = None  # descriptive: the resumed shortest fit against its own scratch retraining
    if (resumed_check / "state.json").exists():
        scratch, resumed = (
            history(folder(contract, output / "equivalence", check)),
            history(resumed_check),
        )
        agreement = max_difference(scratch, resumed, min(len(scratch), len(resumed)))
    return {
        "contract_sha256": contract["_sha256"],
        "equivalence": progress["equivalence"],
        "resume_against_scratch_max_abs_difference": agreement,
        "fits": report,
        "completed": completed,
        "escapes": escapes,
        "decision": decision(escapes, completed, len(contract["design"]["fits"])),
        "types": {
            t: sum(v.get("original_type") == t for v in report.values())
            for t in ("saturated", "dead", "neither")
        },  # fmt: skip
    }
