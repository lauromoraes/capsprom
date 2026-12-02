"""Readout of the local Efficient CapsProm study (configs/efficient_capsprom_readout_v1.yaml; R-453).

The rule-B Efficient lock of each dataset is refit with seeds 42 to 44 on the five inner folds.
Each fold job is the search's own fit (`EfficientStudy.fit`) with the unit's seed. The plan,
the unit runner, and the queue are those of `capsprom.modeling_pilot_q`, with the single arm E.
`with_anchor` adds the Q0 units of the pinned pilot Q v2 plan, and `readout` applies the rule of
`capsprom.modeling_pilot.decide` (E against Q0), its seed 43 to 44 sensitivity, the parsimony
reading, and the seed-42 reproduction check against the lock trial's ledger scores.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.loading import sha256_file
from .efficient_local import EfficientStudy, load_efficient_study
from .final_fit_pilot import FOLDS, check_pilot_release
from .g3_local import check_materialized
from .modeling_pilot import decide
from .modeling_pilot_q import LOCK_KEYS
from .recon_global import ReconFit, materialized_files

PINS = ("study_contract", "lock_record", "search_release")
ARM = "E"


@dataclass(frozen=True)
class Readout:
    """Duck-types the `PilotQ` fields read by `modeling_pilot_q.prepare_plan` and `run_unit`."""

    path: Path
    sha256: str
    config: Mapping[str, Any]
    study: EfficientStudy
    locks: Mapping[str, Mapping[str, Any]]  # dataset -> Efficient lock configuration
    record: Mapping[str, Any]
    output_root: Path
    arms: tuple[str, ...] = (ARM,)

    def gate(self, release_path: Path | None) -> str | None:
        if self.config["execution_gates"].get("training_enabled") is True:
            return None
        if release_path is None:
            raise ValueError("readout training is blocked by the contract and no release was given")
        return check_pilot_release(release_path, self.sha256)


def load_readout(config_path: Path, root: Path) -> Readout:
    """Load the readout contract; check its pins, the locks, and the parameter counts."""

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    inputs = config["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the readout contract: {inputs[key]}")
    study = load_efficient_study(root / inputs["study_contract"], root)
    record = json.loads((root / inputs["lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != study.sha256 or record["model"] != study.model_name:
        raise ValueError("the lock record belongs to another study or model")
    entries = config["design"]["datasets"]
    if [entry["dataset_id"] for entry in entries] != list(study.datasets):
        raise ValueError("the readout datasets must be the study's, in its order")
    space, locks = study.space(), {}
    for entry in entries:
        dataset = entry["dataset_id"]
        lock = record["datasets"][dataset]
        if lock["trial"] != entry["lock_trial"]:
            raise ValueError(f"lock trial of {dataset} differs from the lock record")
        if space.parameter_count(lock["config"]) != lock["parameters"]:
            raise ValueError(f"parameter count of the {dataset} lock differs from the lock record")
        if lock["parameters"] != config["parameter_counts"][dataset]["E"]:
            raise ValueError(f"parameter count of the {dataset} lock differs from the readout contract")
        locks[dataset] = {key: lock["config"][key] for key in LOCK_KEYS}
    return Readout(config_path, sha256_file(config_path), config, study, locks, record,
                   root / "outputs" / config_path.stem)


def materialized_inputs(readout: Readout, root: Path) -> dict[str, dict[str, str]]:
    """The search's training files, checked against the study's materialization record."""

    check_materialized(readout.study, root)
    return {d: materialized_files(readout.study.training_contract, root, d) for d in readout.locks}


def make_fit(readout: Readout, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path, *,
             release_sha256: str | None = None, device: str | None = None) -> ReconFit:
    """The search's fit with the unit's seed, its own job folder, and the readout's MLflow store."""

    dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    fit = readout.study.fit(root, device=device or str(readout.config["design"]["host"]["device"]),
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


def with_anchor(plan: Mapping[str, Any], readout: Readout, root: Path) -> dict[str, Any]:
    """The plan with the Q0 units of the pinned pilot Q v2 plan, on the same training files."""

    anchor = readout.config["anchor"]
    path = root / anchor["plan_state"]
    if sha256_file(path) != anchor["plan_state_sha256"]:
        raise ValueError("anchor plan hash differs from the readout contract")
    source = json.loads(path.read_text(encoding="utf-8"))
    if [(d["dataset_id"], d["files"]) for d in source["datasets"]] != [
        (d["dataset_id"], d["files"]) for d in plan["datasets"]
    ]:
        raise ValueError("anchor plan datasets or training files differ from the readout plan")
    seeds = set(readout.config["design"]["seeds"])
    units = [u for u in source["units"] if u["arm"] == anchor["arm"] and u["seed"] in seeds]
    if len(units) != len(plan["datasets"]) * len(seeds) or any(
        set(u["jobs"]) != {f"fold{k}" for k in FOLDS} or any(j["status"] != "completed" for j in u["jobs"].values())
        for u in units
    ):
        raise ValueError("anchor plan lacks a completed unit for some dataset and seed")
    return {**plan, "units": [*units, *plan["units"]]}


def readout(plan: Mapping[str, Any], contract: Readout) -> dict[str, Any]:
    """The primary rule, the seed 43 to 44 sensitivity, the parsimony reading, and the reproduction check."""

    rule = contract.config["promotion"]
    primary = decide(plan, contract.config)
    late = {**plan, "units": [u for u in plan["units"] if int(u["seed"]) != 42]}
    sensitivity = decide(late, contract.config)
    delta, counts = float(rule["delta_mcc"]), contract.config["parameter_counts"]
    differences = primary["readings"][ARM][0]["median_difference"]
    parsimony = {d: counts[d]["E"] / counts[d]["Q0"] for d, v in differences.items()
                 if v is not None and v >= -delta - 1e-12}
    reproduction = {}
    for unit in plan["units"]:
        if unit["arm"] == ARM and int(unit["seed"]) == 42 and all(
            j["status"] == "completed" for j in unit["jobs"].values()
        ):
            ledger = contract.record["datasets"][unit["dataset_id"]]["lock_fold_scores"]
            reproduction[unit["dataset_id"]] = max(
                abs(float(unit["jobs"][f"fold{k}"]["best_validation_mcc"]) - float(ledger[str(k)])) for k in FOLDS
            )
    return {
        "primary": primary,
        "sensitivity_seeds_43_44": {"readings": sensitivity["readings"], "promoted": sensitivity["promoted"]},
        "parsimony_parameter_ratio": parsimony,
        "seed_42_reproduction_max_abs_difference": reproduction,
        "parameter_counts": counts,
    }
