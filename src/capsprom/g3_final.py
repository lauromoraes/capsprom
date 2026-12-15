"""Stage 3 of the local G3 study: per-seed epoch selection and final fits of the locks.

Contract: configs/capsprom_g3_local_final_v1.yaml (R-305, R-306). The 36 rule-B locks come
from its hashed lock record. For each dataset and run seed, five inner folds train the lock
with the training path of the search (`ReconFit`), then `lower_median_fold_best_epoch`
fixes the epoch count of one final fit on all training rows (strategy A, the weights of
the last epoch). The plan state is rewritten atomically after every fit, so a rerun skips
completed fits. The two stages open through their own gates (`epoch_selection_enabled`,
`final_fits_enabled`), each in the contract or in a release that opens it alone. No test
file is read here.

Contract v2 (configs/capsprom_g3_local_final_v2.yaml, R-539, R-544) refits the same locks
with F1 and twice each lock's learning rate; `training_adjust` reads that change from the
contract and applies it to every inner and final fit. Contract v3
(configs/capsprom_g3_local_final_v3.yaml, R-635) adds the learned per-class bias (SB2, R-593).
"""

from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import yaml

from .data.loading import sha256_file
from .g3_local import LocalStudy, check_materialized, load_local_study
from .recon_global import _gate, config_key, model_contract
from .state import write_json_atomic

PINS = ("study_contract", "lock_record", "frozen_space", "training_contract", "materialization_record")
RULE = "lower_median_fold_best_epoch"
InnerFit = Callable[[Mapping[str, Any], str, int, int], Mapping[str, Any]]  # config, dataset, seed, fold
FinalFit = Callable[[Mapping[str, Any], str, int, int, Mapping[str, Any]], Mapping[str, Any]]


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class FinalStage:
    path: Path
    sha256: str
    contract: Mapping[str, Any]
    study: LocalStudy
    locks: Mapping[str, Mapping[str, Any]]  # dataset -> lock entry of the lock record
    seeds: tuple[int, ...]
    output_root: Path

    def gate(self, gate: str, release_path: Path | None) -> str | None:
        return _gate(self.contract, gate, release_path, "final_contract_sha256", self.sha256)

    @property
    def plan_path(self) -> Path:
        return self.output_root / "plan_state.json"


def load_final_stage(contract_path: Path, root: Path, *, check_ledgers: bool = True) -> FinalStage:
    """Load the stage-3 contract, check its pins and the lock record against the study."""

    contract = _load(contract_path)
    inherits = contract["inherits"]
    extra = [k for k in inherits if k not in PINS and f"{k}_sha256" in inherits]  # the pilot pins of v2
    for key in (*PINS, *extra):
        if f"{key}_sha256" not in inherits:
            raise ValueError(f"the stage-3 contract does not pin {key}")
        if sha256_file(root / inherits[key]) != inherits[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the stage-3 contract: {inherits[key]}")
    study = load_local_study(root / inherits["study_contract"], root)
    if study.sha256 != inherits["study_contract_sha256"]:
        raise ValueError("the study contract differs from its pin")
    for key in ("frozen_space", "training_contract", "materialization_record"):
        if study.contract["inherits"][f"{key}_sha256"] != inherits[f"{key}_sha256"]:
            raise ValueError(f"{key} differs between the study and the stage-3 contract")
    record = json.loads((root / inherits["lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != study.sha256:
        raise ValueError("the lock record belongs to another study contract")
    if list(record["datasets"]) != list(study.datasets):
        raise ValueError("the lock record does not list the study datasets in contract order")
    if check_ledgers:
        for dataset, lock in record["datasets"].items():
            if sha256_file(study.ledger_path(dataset)) != lock["ledger_sha256"]:
                raise ValueError(f"the search ledger of {dataset} differs from the lock record")
    output_root = root / "outputs" / contract_path.stem
    if root / contract["execution"]["output_root"] != output_root:
        raise ValueError("execution.output_root must be outputs/<contract file stem>")
    seeds = tuple(int(seed) for seed in contract["epoch_selection"]["seeds"])
    if list(seeds) != list(study.contract["final_fits"]["seeds"]):
        raise ValueError("the run seeds differ from the study contract")
    if contract["epoch_selection"]["rule"].split()[0] != RULE:
        raise ValueError(f"the epoch rule must be {RULE}")
    return FinalStage(
        path=contract_path,
        sha256=sha256_file(contract_path),
        contract=contract,
        study=study,
        locks=record["datasets"],
        seeds=seeds,
        output_root=output_root,
    )


def training_adjust(contract: Mapping[str, Any]) -> Callable[[Any], Any] | None:
    """The engine-config change of `changes_from_v1` (v2, R-539): F1 and a learning-rate factor,
    plus the learned per-class bias when the block has `class_bias` (v3, R-635).

    None for a contract without that block (v1). The change is the F1-x2 arm of the F1
    learning-rate pilot (R-538), applied to every inner and final fit.
    """

    changes = contract.get("changes_from_v1")
    reference = contract.get("reference_arm")  # E5 reference arm (M-12, M-20d): one fixed config for every lock
    if reference is not None:
        if changes is not None:
            raise ValueError("the reference arm takes no lock change")
        return reference_adjust(reference)
    if changes is None:
        return None
    if str(changes["vote_scaling"]).split()[0] != "inverse_sqrt":
        raise ValueError("changes_from_v1.vote_scaling must be inverse_sqrt (F1)")
    match = re.match(r"(\d+(?:\.\d+)?) x the lock's learning rate", str(changes["learning_rate"]))
    if match is None:
        raise ValueError("changes_from_v1.learning_rate must read '<factor> x the lock's learning rate'")
    factor = float(match.group(1))
    bias = changes.get("class_bias")  # v3 (R-635): SB2 of the symmetry pilot (R-593); absent in v2
    if bias is not None and str(bias).split()[0] != "learned":
        raise ValueError("changes_from_v1.class_bias must be learned (SB2)")
    swap = contract.get("matched_cnn")  # G2a of E4 (R-730): the D3 matched CNN of the adjusted lock
    if swap is not None and str(swap).split()[0] != "d3_primary":
        raise ValueError("matched_cnn must be d3_primary")
    routing = contract.get("routing_ablation")  # E8 U arm: the adjusted lock with uniform routing
    if routing is not None and str(routing).split()[0] != "uniform":
        raise ValueError("routing_ablation must be uniform")
    token = contract.get("token_arm")  # E9 (R-867): the adjusted lock read through a token layer of pilot P
    if sum(x is not None for x in (swap, routing, token)) > 1:
        raise ValueError("a contract swaps the model or ablates its routing, not both")
    variant = token_variant(token) if token is not None else None

    from .f1_rate_pilot import arm_capsule

    def adjust(config: Any) -> Any:
        if config.model_name != "capsprom_basic":
            raise ValueError("the G3 refit starts from the locked CapsProm")
        capsule = arm_capsule(config.capsule)
        if bias is not None:
            capsule = replace(capsule, class_bias="learned")
        if routing is not None:
            capsule = replace(capsule, routing_mode="uniform")
        adjusted = replace(config, capsule=capsule, learning_rate=config.learning_rate * factor)
        if variant is not None:
            return replace(adjusted, model_name=token["model_name"], capsprom_variant=variant)
        if swap is None:
            return adjusted
        from .models.matched_cnn import matched_cnn

        # the lock's stem and primary convolution under a dense head matched to the lock's
        # parameter count, class bias included; the lock rate factor applies as for the lock (R-730)
        return replace(adjusted, model_name="cnnprom_layered", cnnprom_layered=matched_cnn(capsule).config)

    return adjust


REPO_ROOT = Path(__file__).resolve().parents[2]


def token_variant(token: Mapping[str, Any]) -> Any:
    """The pilot P token layer of one E9 arm (R-226): A1 or A2 by embedding size, A3 by the hashed table."""

    from .modeling_pilot import property_table
    from .models.capsprom_variants import LOCK_TOKEN_MODELS, CapsPromVariantConfig

    name = token["model_name"]
    if name not in LOCK_TOKEN_MODELS:
        raise ValueError(f"token_arm.model_name must be one of {LOCK_TOKEN_MODELS}")
    if name == "capsprom_physchem_dinuc":
        return CapsPromVariantConfig(property_table=property_table(
            REPO_ROOT / token["property_table"], token["property_table_sha256"]))
    return CapsPromVariantConfig(embedding_dim=int(token["embedding_dim"]))


REFERENCE_CAPSULE_KEYS = ("convolution_filters", "convolution_kernel", "primary_channels", "primary_dim",
                          "primary_kernel", "primary_stride", "routing_iterations", "routing_gradient_mode")


def reference_adjust(reference: Mapping[str, Any]) -> Callable[[Any], Any]:
    """Replace each lock by the reference configuration, as published (no F1, no SB2, its own rate)."""

    if str(reference.get("form", "")).split()[0] != "published":
        raise ValueError("reference_arm.form must be published")
    config_ref = reference["config"]
    if set(config_ref) != {*REFERENCE_CAPSULE_KEYS, "batch_size", "learning_rate"}:
        raise ValueError("reference_arm.config must give exactly the lock-config keys")

    def adjust(config: Any) -> Any:
        if config.model_name != "capsprom_basic":
            raise ValueError("the reference arm replaces a locked CapsProm")
        capsule = replace(config.capsule, **{k: config_ref[k] for k in REFERENCE_CAPSULE_KEYS})
        return replace(config, capsule=capsule, learning_rate=float(config_ref["learning_rate"]),
                       batch_size=int(config_ref["batch_size"]))

    return adjust


def load_or_create_plan(stage: FinalStage) -> dict[str, Any]:
    if stage.plan_path.exists():
        plan = json.loads(stage.plan_path.read_text(encoding="utf-8"))
        if plan["contract_sha256"] != stage.sha256:
            raise ValueError("the plan state belongs to another stage-3 contract")
        return plan
    jobs = []
    for dataset in stage.study.datasets:
        for seed in stage.seeds:
            for fold in range(5):
                jobs.append({"stage": "inner_fold", "dataset": dataset, "seed": seed, "fold": fold,
                             "status": "pending", "attempts": 0, "error": None})  # fmt: skip
            jobs.append({"stage": "final_fit", "dataset": dataset, "seed": seed,
                         "status": "blocked_pending_epoch_selection", "attempts": 0, "error": None})  # fmt: skip
    plan = {
        "schema_version": 1,
        "contract_sha256": stage.sha256,
        "lock_record_sha256": stage.contract["inherits"]["lock_record_sha256"],
        "test_partitions_read": False,
        "jobs": jobs,
    }
    write_json_atomic(stage.plan_path, plan)
    return plan


def _final_job(plan: Mapping[str, Any], dataset: str, seed: int) -> dict[str, Any]:
    return next(j for j in plan["jobs"] if j["stage"] == "final_fit" and (j["dataset"], j["seed"]) == (dataset, seed))


def _refresh_readiness(plan: dict[str, Any], dataset: str, seed: int) -> None:
    folds = [j for j in plan["jobs"] if j["stage"] == "inner_fold" and (j["dataset"], j["seed"]) == (dataset, seed)]
    final = _final_job(plan, dataset, seed)
    if final["status"] == "blocked_pending_epoch_selection" and all(j["status"] == "completed" for j in folds):
        best = [int(j["best_epoch"]) for j in sorted(folds, key=lambda j: j["fold"])]
        final.update(status="ready_for_final_fit", selection_rule=RULE, fold_best_epochs=best,
                     selected_epoch=statistics.median_low(best))  # fmt: skip


def run_epoch_selection(stage: FinalStage, fit: InnerFit, *, release_sha256: str | None = None,
                        max_fits: int | None = None, datasets: Sequence[str] | None = None) -> dict[str, Any]:  # fmt: skip
    """Run the pending inner folds in contract order; stop at the first failure.

    `datasets` limits the run to one shard of a run split by dataset across processes (R-853).
    """

    plan = load_or_create_plan(stage)
    done = 0
    for job in plan["jobs"]:
        if job["stage"] != "inner_fold" or job["status"] == "completed":
            continue
        if datasets is not None and job["dataset"] not in datasets:
            continue
        if max_fits is not None and done >= max_fits:
            break
        job["attempts"] += 1
        write_json_atomic(stage.plan_path, plan)
        try:
            result = fit(stage.locks[job["dataset"]]["config"], job["dataset"], job["seed"], job["fold"])
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(stage.plan_path, plan)
            raise
        job.update({**dict(result), "status": "completed", "error": None,
                    **({"release_sha256": release_sha256} if release_sha256 else {})})  # fmt: skip
        _refresh_readiness(plan, job["dataset"], job["seed"])
        write_json_atomic(stage.plan_path, plan)
        done += 1
    return plan


def run_final_fits(stage: FinalStage, fit: FinalFit, *, release_sha256: str | None = None,
                   max_fits: int | None = None, datasets: Sequence[str] | None = None) -> dict[str, Any]:  # fmt: skip
    """Train every ready final fit in contract order (of a shard when `datasets` is given)."""

    plan = load_or_create_plan(stage)
    done = 0
    for job in plan["jobs"]:
        if job["stage"] != "final_fit" or job["status"] != "ready_for_final_fit":
            continue
        if datasets is not None and job["dataset"] not in datasets:
            continue
        if max_fits is not None and done >= max_fits:
            break
        if job["selected_epoch"] != statistics.median_low(job["fold_best_epochs"]):
            raise ValueError("final-fit job has inconsistent epoch-selection provenance")
        job["attempts"] += 1
        write_json_atomic(stage.plan_path, plan)
        provenance = {"rule": RULE, "fold_best_epochs": job["fold_best_epochs"],
                      "lock_record_sha256": plan["lock_record_sha256"]}  # fmt: skip
        try:
            result = fit(stage.locks[job["dataset"]]["config"], job["dataset"], job["seed"],
                         int(job["selected_epoch"]), provenance)  # fmt: skip
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(stage.plan_path, plan)
            raise
        job.update({**dict(result), "status": "completed_final_fit_training", "error": None,
                    **({"release_sha256": release_sha256} if release_sha256 else {})})  # fmt: skip
        write_json_atomic(stage.plan_path, plan)
        done += 1
    return plan


def plan_report(plan: Mapping[str, Any]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        key = f"{job['stage']}:{job['status']}"
        counts[key] = counts.get(key, 0) + 1
    selected: dict[str, dict[str, int]] = {}
    for job in plan["jobs"]:
        if job["stage"] == "final_fit" and "selected_epoch" in job:
            selected.setdefault(job["dataset"], {})[str(job["seed"])] = job["selected_epoch"]
    return {"contract_sha256": plan["contract_sha256"], "counts": counts, "selected_epochs": selected,
            "test_partitions_read": plan["test_partitions_read"]}  # fmt: skip


def seed_42_comparison(stage: FinalStage, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Seed-42 inner folds against the locked trial's search fits; for the log only."""

    comparison = {}
    for dataset, lock in stage.locks.items():
        ledger = json.loads(stage.study.ledger_path(dataset).read_text(encoding="utf-8"))
        search_scores = ledger["trials"][lock["trial"]]["fold_scores"][dataset]
        rows = []
        for job in plan["jobs"]:
            if (job["stage"], job["dataset"], job["seed"]) != ("inner_fold", dataset, 42) or job["status"] != "completed":
                continue
            fold = job["fold"]
            result_path = (stage.study.output_root / "search" / "jobs" / config_key(lock["config"])
                           / dataset / f"fold-{fold}" / "result.json")  # fmt: skip
            search_epoch = json.loads(result_path.read_text())["best_epoch"] if result_path.exists() else None
            rows.append({"fold": fold, "mcc": job["best_validation_mcc"], "search_mcc": search_scores[str(fold)],
                         "best_epoch": job["best_epoch"], "search_best_epoch": search_epoch})  # fmt: skip
        comparison[dataset] = rows
    return comparison


def recon_inner_fit(stage: FinalStage, root: Path, *, device: str, release_sha256: str | None,
                    adjust: Callable[[Any], Any] | None = None, datasets: Sequence[str] | None = None) -> InnerFit:  # fmt: skip
    """Inner folds through `ReconFit`, the training path of the search, one run seed at a time.

    `adjust` changes the engine config after it is built (ablation E8, R-339).
    """

    base = stage.study.fit(root, device=device, release_sha256=release_sha256, datasets=datasets)
    name = stage.contract["contract"]["name"]

    def fit(config: Mapping[str, Any], dataset: str, seed: int, fold: int) -> dict[str, Any]:
        seeded = replace(
            base,
            output_dir=stage.output_root / "epochs" / f"seed-{seed}",
            seed=seed,
            tracking_uri=f"sqlite:///{(stage.output_root / 'mlflow.db').as_posix()}",
            experiment_name=f"{name}-epochs-seed-{seed}",
            tags={**base.tags, "capsprom.final_contract_sha256": stage.sha256},
            adjust=adjust,
        )
        seeded(config, dataset, fold)
        job_dir = seeded.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
        result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
        return {
            "best_validation_mcc": float(result["best_validation_mcc"]),
            "best_epoch": int(result["best_epoch"]),
            "epochs_completed": int(result["epochs_completed"]),
            "checkpoint_sha256": sha256_file(job_dir / "best.pt"),
            "run_id": result["mlflow_run_id"],
        }

    return fit


def recon_final_fit(stage: FinalStage, root: Path, *, device: str, release_sha256: str | None,
                    adjust: Callable[[Any], Any] | None = None, datasets: Sequence[str] | None = None) -> FinalFit:  # fmt: skip
    """Strategy A: the lock on all training rows for the selected epochs; no validation data."""

    import mlflow
    from mlflow import MlflowClient

    from .canonical_neural import _canonical_training_config, _get_or_create_experiment, _get_or_create_mlflow_run
    from .config import DataConfig
    from .data.loading import read_dataset
    from .neural_training import run_fixed_epoch_training
    from .recon_global import materialized_files
    from .tracking import log_history, log_run_environment

    base = stage.study.fit(root, device=device, release_sha256=release_sha256, datasets=datasets)
    name = stage.contract["contract"]["name"]

    def fit(config: Mapping[str, Any], dataset: str, seed: int, epochs: int,
            provenance: Mapping[str, Any]) -> dict[str, Any]:  # fmt: skip
        files = materialized_files(stage.study.training_contract, root, dataset)
        expected = base.datasets[dataset]
        if (files["train_sha256"], files["fold_manifest_sha256"]) != (expected["train_sha256"], expected["fold_manifest_sha256"]):
            raise ValueError(f"materialized files of {dataset} changed")
        train_path = root / files["train_path"]
        data_config = DataConfig(
            train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
            sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
            max_test_samples=None, random_seed=seed,
        )  # fmt: skip
        rows = read_dataset(train_path, data_config, max_samples=None)
        job_dir = stage.output_root / "final" / dataset / f"seed-{seed}"
        training_config = _canonical_training_config(model_contract("capsprom", config, base.training), seed, job_dir)
        if adjust is not None:
            training_config = adjust(training_config)
        key = f"{dataset}/seed-{seed}/final-fit"
        mlflow.set_tracking_uri(f"sqlite:///{(stage.output_root / 'mlflow.db').as_posix()}")
        client = MlflowClient()
        experiment_id = _get_or_create_experiment(client, f"{name}-final", None)
        run_id = _get_or_create_mlflow_run(
            client, experiment_id, run_name=key, identity_tag="capsprom.fit_key", identity_value=key,
            extra_tags={"capsprom.model": "capsprom", "capsprom.run_role": "final_fit_training",
                        **base.tags, "capsprom.final_contract_sha256": stage.sha256},
        )  # fmt: skip
        log_run_environment(client, run_id, device)
        checkpoint = run_fixed_epoch_training(
            rows.sequences, rows.labels, training_config, epochs=epochs,
            selection_provenance={**dict(provenance), "fold_manifest_sha256": files["fold_manifest_sha256"]},
        )  # fmt: skip
        result = {
            "checkpoint_sha256": sha256_file(checkpoint),
            "training_state_sha256": sha256_file(training_config.state_path),
            "training_rows": len(rows.labels),
            "run_id": run_id,
        }
        logged = client.get_run(run_id).data.params
        params = {"dataset": dataset, "seed": seed, "selected_epoch": epochs, "config": json.dumps(dict(config), sort_keys=True),
                  "train_sha256": files["train_sha256"], "checkpoint_sha256": result["checkpoint_sha256"]}  # fmt: skip
        for key_, value in params.items():
            if key_ not in logged:
                client.log_param(run_id, key_, value)
        log_history(client, run_id, training_config.state_path)
        client.set_terminated(run_id, status="FINISHED")
        return result

    return fit


def prepare(stage: FinalStage, root: Path, datasets: Sequence[str] | None = None) -> None:
    """Checks before the first fit of either stage: materialized training files only, of a shard
    when `datasets` is given."""

    if datasets is not None and not set(datasets) <= set(stage.study.datasets):
        raise ValueError("a shard lists a dataset outside the study")
    check_materialized(stage.study, root, datasets)


def merge_shards(stage: FinalStage, shards: Mapping[Path, Sequence[str]]) -> dict[str, Any]:
    """The plan of a run split by dataset (R-853): each job from the shard plan that owns its dataset.

    The shards must cover every study dataset once and belong to this contract. Their job folders
    are copied into the output root apart from this; each shard keeps its own MLflow store.
    """

    owners: dict[str, Path] = {}
    for path, datasets in shards.items():
        for dataset in datasets:
            if dataset in owners:
                raise ValueError(f"{dataset} is in two shards")
            owners[dataset] = path
    if set(owners) != set(stage.study.datasets):
        raise ValueError("the shards do not cover the study datasets")
    plans = {path: json.loads(path.read_text(encoding="utf-8")) for path in shards}
    if any(plan["contract_sha256"] != stage.sha256 for plan in plans.values()):
        raise ValueError("a shard plan belongs to another contract")
    merged = dict(next(iter(plans.values())))
    jobs = []
    for index, job in enumerate(merged["jobs"]):
        owned = plans[owners[job["dataset"]]]["jobs"][index]
        if [owned.get(k) for k in ("stage", "dataset", "seed", "fold")] != [job.get(k) for k in ("stage", "dataset", "seed", "fold")]:
            raise ValueError("the shard plans list their jobs in different orders")
        jobs.append(owned)
    merged["jobs"] = jobs
    merged["test_partitions_read"] = any(plan["test_partitions_read"] for plan in plans.values())
    write_json_atomic(stage.plan_path, merged)
    return merged
