"""Ablation E8: uniform routing at the local G3 lock (configs/capsprom_g3_routing_ablation_v1.yaml, R-339).

Arm U is each dataset's lock with `routing_mode: uniform`: one pass with zero routing
logits, so every coupling coefficient is 1/2 and the parameter count equals the lock's.
U runs stage 3 again through its own plan state, with the stage-3 machinery of
`capsprom.g3_final` and `ReconFit.adjust`: the inner folds of the ten run seeds, U's own
`lower_median_fold_best_epoch`, and strategy-A final fits. Arm D (the lock, dynamic routing)
is the stage-3 plan state pinned in the contract, reused after the equivalence check: three
D fits rerun here and compared with it. No test file is read here.
"""

from __future__ import annotations

import dataclasses
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.loading import sha256_file
from .g3_final import FinalStage, InnerFit, load_final_stage
from .recon_global import _gate
from .state import write_json_atomic

PINS = ("g3_study_contract", "g3_lock_record", "g3_final_contract", "g3_final_plan_state", "training_contract")
GATE = "training_enabled"
CHECK_SEED, CHECK_FOLD = 13, 0
CHECK_DATASETS = (
    "cdbprom-chlamydophila-pneumoniae.orig-common-v1",
    "cnnprom-ecoli-sigma70.orig-common-v1",
    "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1",
)


def uniform_routing(config: Any) -> Any:
    """The `ReconFit.adjust` of arm U: the lock's engine config with uniform routing."""

    if config.model_name != "capsprom_basic":
        raise ValueError("arm U must start from the locked CapsProm")
    return dataclasses.replace(config, capsule=dataclasses.replace(config.capsule, routing_mode="uniform"))


@dataclass(frozen=True)
class Ablation:
    path: Path
    sha256: str
    contract: Mapping[str, Any]
    stage: FinalStage  # stage 3 with this contract's hash, name, and output root
    reference_plan: Mapping[str, Any]  # the pinned stage-3 plan state (arm D)
    scopes: Mapping[str, str]  # dataset -> primary or sensitivity

    def gate(self, release_path: Path | None) -> str | None:
        return _gate(self.contract, GATE, release_path, "ablation_contract_sha256", self.sha256)

    @property
    def check_path(self) -> Path:
        return self.stage.output_root / "equivalence_check.json"


def load_ablation(contract_path: Path, root: Path, *, check_ledgers: bool = True) -> Ablation:
    """Load the E8 contract, check its pins, and build its stage-3 view."""

    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    inputs = contract["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the ablation contract: {inputs[key]}")
    final = load_final_stage(root / inputs["g3_final_contract"], root, check_ledgers=check_ledgers)
    if final.contract["inherits"]["lock_record_sha256"] != inputs["g3_lock_record_sha256"]:
        raise ValueError("the stage-3 contract pins another lock record")
    if [int(s) for s in contract["design"]["seeds"]] != list(final.seeds):
        raise ValueError("the ablation seeds differ from the stage-3 seeds")
    output_root = root / "outputs" / contract_path.stem
    if root / contract["design"]["output_root"] != output_root:
        raise ValueError("design.output_root must be outputs/<contract file stem>")
    reference = json.loads((root / inputs["g3_final_plan_state"]).read_text(encoding="utf-8"))
    if reference["contract_sha256"] != final.sha256:
        raise ValueError("the pinned plan state belongs to another stage-3 contract")
    sha = sha256_file(contract_path)
    stage = dataclasses.replace(
        final, path=contract_path, sha256=sha, output_root=output_root,
        contract={**final.contract, "contract": contract["contract"]},
    )  # fmt: skip
    from .data.common_training import materialized_dataset_id

    training = final.study.training_contract
    scopes = {materialized_dataset_id(training, e): e["analysis_scope"] for e in training["data"]["established"]["datasets"]}
    return Ablation(path=contract_path, sha256=sha, contract=contract, stage=stage,
                    reference_plan=reference, scopes=scopes)  # fmt: skip


def _reference_fold(plan: Mapping[str, Any], dataset: str, seed: int, fold: int) -> Mapping[str, Any]:
    return next(j for j in plan["jobs"]
                if (j["stage"], j["dataset"], j["seed"], j.get("fold")) == ("inner_fold", dataset, seed, fold))  # fmt: skip


def run_equivalence_check(ablation: Ablation, fit_d: InnerFit, *, release_sha256: str | None = None) -> dict[str, Any]:
    """Rerun arm D on fold 0, seed 13 of the three pilot datasets and compare with stage 3.

    A difference is reported, not a failure (GPU nondeterminism, as for seed 42 in stage 3).
    The record is rewritten after each fit, so an interrupted check resumes.
    """

    path = ablation.check_path
    record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "contract_sha256": ablation.sha256, "seed": CHECK_SEED, "fold": CHECK_FOLD, "rows": {}}  # fmt: skip
    if record["contract_sha256"] != ablation.sha256:
        raise ValueError("the equivalence check belongs to another ablation contract")
    for dataset in CHECK_DATASETS:
        if dataset in record["rows"]:
            continue
        result = fit_d(ablation.stage.locks[dataset]["config"], dataset, CHECK_SEED, CHECK_FOLD)
        reference = _reference_fold(ablation.reference_plan, dataset, CHECK_SEED, CHECK_FOLD)
        record["rows"][dataset] = {
            "mcc": result["best_validation_mcc"], "reference_mcc": reference["best_validation_mcc"],
            "best_epoch": result["best_epoch"], "reference_best_epoch": reference["best_epoch"],
            "mcc_difference": result["best_validation_mcc"] - reference["best_validation_mcc"],
            "run_id": result.get("run_id"), **({"release_sha256": release_sha256} if release_sha256 else {}),
        }  # fmt: skip
        write_json_atomic(path, record)
    record["complete"] = True
    record["identical"] = all(r["mcc_difference"] == 0 and r["best_epoch"] == r["reference_best_epoch"]
                              for r in record["rows"].values())  # fmt: skip
    write_json_atomic(path, record)
    return record


def require_check(ablation: Ablation) -> None:
    path = ablation.check_path
    if not path.exists() or not json.loads(path.read_text(encoding="utf-8")).get("complete"):
        raise ValueError("arm U waits for the equivalence check of arm D")


def _seed_scores(plan: Mapping[str, Any]) -> dict[tuple[str, int], float]:
    """(dataset, seed) -> mean over five completed folds of the best validation MCC."""

    folds: dict[tuple[str, int], list[float]] = {}
    for job in plan["jobs"]:
        if job["stage"] == "inner_fold" and job["status"] == "completed":
            folds.setdefault((job["dataset"], job["seed"]), []).append(float(job["best_validation_mcc"]))
    return {key: statistics.fmean(values) for key, values in folds.items() if len(values) == 5}


def inner_readout(ablation: Ablation, plan: Mapping[str, Any]) -> dict[str, Any]:
    """The descriptive inner reading fixed in the contract; complete (dataset, seed) pairs only."""

    rule = ablation.contract["readout"]["inner_reading"]
    delta = float(rule["delta_mcc"])
    d, u = _seed_scores(ablation.reference_plan), _seed_scores(plan)
    per_dataset: dict[str, dict[str, Any]] = {}
    for dataset in ablation.stage.study.datasets:
        pairs = [d[(dataset, s)] - u[(dataset, s)] for s in ablation.stage.seeds if (dataset, s) in d and (dataset, s) in u]
        if pairs:
            per_dataset[dataset] = {"scope": ablation.scopes[dataset], "seeds": len(pairs),
                                    "median_difference_d_minus_u": statistics.median(pairs)}  # fmt: skip
    complete = [x for x in per_dataset.values() if x["seeds"] == len(ablation.stage.seeds)]
    primary = [x["median_difference_d_minus_u"] for x in complete if x["scope"] == "primary"]
    sensitivity = [x["median_difference_d_minus_u"] for x in complete if x["scope"] == "sensitivity"]
    result: dict[str, Any] = {"delta": delta, "datasets": per_dataset, "complete_primary": len(primary),
                              "complete_sensitivity": len(sensitivity), "label": None}  # fmt: skip
    if len(primary) == sum(scope == "primary" for scope in ablation.scopes.values()):
        median = statistics.median(primary)
        result["median_primary"] = median
        result["positive_primary"] = sum(x > 0 for x in primary)
        result["label"] = "routing_helps" if median > delta else "routing_hurts" if median < -delta else "equivalent"
    if sensitivity:
        result["median_sensitivity"] = statistics.median(sensitivity)
    return result
