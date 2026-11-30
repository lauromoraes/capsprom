"""G0 grid of `configs/g0_local_grid_v1.yaml` and `v2` (M-6, R-345; runner R-349; v2 R-367).

Stages, each behind its own gate and a release that opens it alone:

- **grid** (`prokaryotic_grid_enabled`): every configuration of the grid on inner folds 0 to 4
  of every dataset, seed 42. The ledger is rewritten atomically after each fold fit, so a run
  resumes at the next fold.
- **locks**: computed from a complete ledger. Within each family the configurations within
  0.005 of the family's best mean inner MCC tie; the cheapest wins, then the grid order. The
  best member is the family lock with the higher criterion, logistic regression within 0.005.
  A contract may set a family's `lock_tolerance` (v2: 0 for logistic regression, so the
  highest criterion wins and only an exact tie goes to the smaller C) and may take a family's
  trials from a pinned reference ledger instead of fitting them (v2: XGBoost from v1). Trials
  that this grid shares with the reference must reproduce its fold MCCs exactly.
- **final** (`final_fits_enabled`): both family locks of every dataset refitted on all
  training rows; logistic regression once with seed 42, XGBoost with the ten run seeds.

Only training files and fold manifests of training contract v2 are read, each checked by
hash against the materialization record. Test panels are never opened. Cost is recorded per
fit: wall and CPU time, threads, and host; the number of fits is the primary measure.
"""

from __future__ import annotations

import itertools
import json
import platform
import time
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import yaml

from .data.loading import sha256_file
from .state import write_json_atomic

PINS = ("training_contract", "materialization_record", "evaluation_protocol")
FAMILIES = ("logistic_regression", "xgboost")
TOLERANCE = 0.005
SELECTION_SEED = 42
LIBRARIES = ("numpy", "scikit-learn", "xgboost")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class GridConfig:
    family: str
    params: Mapping[str, Any]
    index: int  # position in the grid order

    @property
    def key(self) -> str:
        return f"{self.index:02d}-{self.family}-" + "-".join(f"{k}={v}" for k, v in sorted(self.params.items()))

    def cost(self) -> tuple:
        if self.family == "logistic_regression":
            return (self.params["C"],)
        return (self.params["n_estimators"] * self.params["max_depth"], -self.params["learning_rate"])


def grid_configurations(models: Mapping[str, Any]) -> list[GridConfig]:
    """The grid in its declared order: logistic regression by C, then XGBoost by depth, trees, rate."""

    rows: list[tuple[str, dict[str, Any]]] = []
    if "grid" in models.get("logistic_regression", {}):
        rows += [("logistic_regression", {"C": c}) for c in sorted(models["logistic_regression"]["grid"]["C"])]
    if "grid" in models.get("xgboost", {}):
        xgb = models["xgboost"]["grid"]
        rows += [("xgboost", {"max_depth": d, "n_estimators": n, "learning_rate": r})
                 for d, n, r in itertools.product(sorted(xgb["max_depth"]), sorted(xgb["n_estimators"]),
                                                  sorted(xgb["learning_rate"]))]  # fmt: skip
    return [GridConfig(f, p, i) for i, (f, p) in enumerate(rows)]


@dataclass(frozen=True)
class G0Grid:
    contract_sha256: str
    datasets: Mapping[str, Mapping[str, str]]  # identity -> train_path, train_sha256, fold_manifest, fold_manifest_sha256
    scopes: Mapping[str, str]
    configs: tuple[GridConfig, ...]
    fixed: Mapping[str, Mapping[str, Any]]
    features: Mapping[str, Any]
    run_seeds: tuple[int, ...]
    output_root: Path
    root: Path
    sequence_length: int = 81
    tracking_uri: str | None = None
    experiment_name: str = "g0-local-grid-v1"
    lock_tolerance: Mapping[str, float] = field(default_factory=lambda: dict.fromkeys(FAMILIES, TOLERANCE))
    reference_ledger: Path | None = None  # trials of the families this grid does not fit
    reference_ledger_sha256: str | None = None
    reference_contract_sha256: str | None = None
    _cache: dict = field(default_factory=dict, compare=False, repr=False)

    @property
    def ledger_path(self) -> Path:
        return self.output_root / "grid" / "ledger.json"

    @property
    def final_path(self) -> Path:
        return self.output_root / "final" / "plan.json"


def load_g0_grid(contract_path: Path, root: Path, *, output_root: Path | None = None,
                 tracking_uri: str | None = None) -> G0Grid:  # fmt: skip
    """Load the contract, check every pin, and check every training file against the record."""

    from .data.common_training import materialized_dataset_id
    from .recon_global import materialized_files

    contract = _load(contract_path)
    inherits = contract["inherits"]
    for key in PINS:
        if sha256_file(root / inherits[key]) != inherits[f"{key}_sha256"]:
            raise ValueError(f"inherited file hash differs from the G0 contract: {inherits[key]}")
    training = _load(root / inherits["training_contract"])
    record = json.loads((root / inherits["materialization_record"]).read_text(encoding="utf-8"))
    if record["training_contract_sha256"] != inherits["training_contract_sha256"]:
        raise ValueError("the materialization record belongs to another training contract")
    entries = training["data"]["established"]["datasets"]
    identities = [materialized_dataset_id(training, entry) for entry in entries]
    if set(identities) != set(record["datasets"]):
        raise ValueError("the materialization record does not cover the training contract")
    datasets = {}
    for identity in identities:
        files = materialized_files(training, root, identity)
        expected = record["datasets"][identity]
        if files["train_sha256"] != expected["train"]["sha256"]:
            raise ValueError(f"training file of {identity} differs from the materialization record")
        if files["fold_manifest_sha256"] != expected["fold_manifest"]["sha256"]:
            raise ValueError(f"fold manifest of {identity} differs from the materialization record")
        datasets[identity] = files
    models = contract["models"]
    execution = contract["execution"]
    reference = inherits.get("g0_reference")
    if reference is not None and sha256_file(root / reference["contract"]) != reference["contract_sha256"]:
        raise ValueError("the reference G0 contract differs from its pinned hash")
    return G0Grid(
        contract_sha256=sha256_file(contract_path),
        datasets=datasets,
        scopes={i: e["analysis_scope"] for i, e in zip(identities, entries)},
        configs=tuple(grid_configurations(models)),
        fixed={family: dict(models[family]["fixed"]) for family in FAMILIES},
        features=contract["features"],
        run_seeds=tuple(training["seeds"]["established"]["run_seeds"]),
        output_root=output_root or Path(execution["output_root"]),
        root=root,
        tracking_uri=tracking_uri or execution["tracking_uri"],
        experiment_name=contract["study"]["name"],
        lock_tolerance={f: float(models[f].get("lock_tolerance", TOLERANCE)) for f in FAMILIES},
        reference_ledger=None if reference is None else Path(execution["reference_ledger"]),
        reference_ledger_sha256=None if reference is None else reference["ledger_sha256"],
        reference_contract_sha256=None if reference is None else reference["contract_sha256"],
    )


def gate(contract_path: Path, name: str, release_path: Path | None) -> str | None:
    """None if the contract opens `name`; else the hash of a release that opens it alone."""

    from .recon_global import _gate

    return _gate(_load(contract_path), name, release_path, "g0_contract_sha256", sha256_file(contract_path))


def make_estimator(family: str, params: Mapping[str, Any], fixed: Mapping[str, Any], seed: int) -> Any:
    if family == "logistic_regression":
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        options = {**fixed, **params, "random_state": seed}
        return make_pipeline(StandardScaler(), LogisticRegression(**options))
    if family == "xgboost":
        from xgboost import XGBClassifier

        options = {"objective": "binary:logistic", "eval_metric": "logloss", **fixed, **params, "random_state": seed}
        return XGBClassifier(**options)
    raise ValueError(f"unknown G0 family {family!r}")


def decide(scores: np.ndarray) -> np.ndarray:
    """Positive above 0.5; an exact tie goes to class 0."""

    return (np.asarray(scores) > 0.5).astype(int)


def _threads(family: str, fixed: Mapping[str, Any]) -> int:
    return int(fixed.get("n_jobs", 1)) if family == "xgboost" else 1


def _data(grid: G0Grid, identity: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Features, labels, and fold of every training row; files checked by hash first."""

    if identity in grid._cache:
        return grid._cache[identity]
    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset
    from .features import build_feature_set, feature_spec_from_mapping
    from .runner import encode_sequences_batched

    files = grid.datasets[identity]
    train, manifest = grid.root / files["train_path"], grid.root / files["fold_manifest"]
    if sha256_file(train) != files["train_sha256"]:
        raise ValueError(f"training file of {identity} differs from its pinned hash")
    if sha256_file(manifest) != files["fold_manifest_sha256"]:
        raise ValueError(f"fold manifest of {identity} differs from its pinned hash")
    config = DataConfig(train_csv=train, test_csv=train, sequence_column="sequence", label_column="label",
                        sequence_length=grid.sequence_length, alphabet=("A", "C", "G", "T"),
                        max_train_samples=None, max_test_samples=None, random_seed=SELECTION_SEED)  # fmt: skip
    split = read_dataset(train, config, max_samples=None)
    assignments = _read_fold_assignments(manifest)
    folds = np.asarray([assignments[row_id] for row_id in split.row_ids])
    features = encode_sequences_batched(split.sequences, build_feature_set(feature_spec_from_mapping(grid.features)))
    grid._cache[identity] = (np.asarray(features), np.asarray(split.labels), folds)
    return grid._cache[identity]


def _timed_fit(estimator: Any, x: np.ndarray, y: np.ndarray) -> dict[str, float]:
    wall, cpu = time.perf_counter(), time.process_time()
    estimator.fit(x, y)
    return {"wall_seconds": time.perf_counter() - wall, "cpu_seconds": time.process_time() - cpu}


def _environment() -> dict[str, Any]:
    return {"host": platform.node(), "python": platform.python_version(),
            **{name: metadata.version(name) for name in LIBRARIES}}  # fmt: skip


def _new_ledger(grid: G0Grid, release_sha256: str | None) -> dict[str, Any]:
    trials = [{"dataset": d, "config": c.key, "family": c.family, "params": dict(c.params), "index": c.index,
               "folds": {}, "status": "pending"} for d in grid.datasets for c in grid.configs]  # fmt: skip
    return {
        "contract_sha256": grid.contract_sha256,
        "release_sha256": release_sha256,
        "selection_seed": SELECTION_SEED,
        "datasets": {d: dict(files) for d, files in grid.datasets.items()},
        "test_partitions_read": False,
        "fits_completed": 0,
        "trials": trials,
    }


def _open_ledger(path: Path, grid: G0Grid, create: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    if not path.exists():
        ledger = create()
        write_json_atomic(path, ledger)
        return ledger
    ledger = json.loads(path.read_text(encoding="utf-8"))
    if ledger["contract_sha256"] != grid.contract_sha256:
        raise ValueError(f"{path} belongs to another G0 contract")
    if ledger["datasets"] != {d: dict(files) for d, files in grid.datasets.items()}:
        raise ValueError(f"{path} was written for other training files")
    return ledger


def run_grid(grid: G0Grid, *, release_sha256: str | None = None, max_fits: int | None = None,
             datasets: list[str] | None = None) -> dict[str, Any]:  # fmt: skip
    """Run the pending fold fits in ledger order; stop after `max_fits` fits or on a failure."""

    from sklearn.metrics import matthews_corrcoef

    ledger = _open_ledger(grid.ledger_path, grid, lambda: _new_ledger(grid, release_sha256))
    by_key = {c.key: c for c in grid.configs}
    done = 0
    for trial in ledger["trials"]:
        if trial["status"] == "completed" or (datasets and trial["dataset"] not in datasets):
            continue
        x, y, folds = _data(grid, trial["dataset"])
        config = by_key[trial["config"]]
        for fold in range(5):
            if str(fold) in trial["folds"]:
                continue
            if max_fits is not None and done >= max_fits:
                return ledger
            held = folds == fold
            estimator = make_estimator(config.family, config.params, grid.fixed[config.family], SELECTION_SEED)
            try:
                cost = _timed_fit(estimator, x[~held], y[~held])
                scores = estimator.predict_proba(x[held])[:, 1]
            except Exception as error:
                trial["status"], trial["error"] = "failed", repr(error)
                write_json_atomic(grid.ledger_path, ledger)
                raise
            trial["folds"][str(fold)] = {
                "mcc": float(matthews_corrcoef(y[held], decide(scores))),
                "threads": _threads(config.family, grid.fixed[config.family]), **cost,
            }
            ledger["fits_completed"] += 1
            done += 1
            if len(trial["folds"]) == 5:
                trial["status"] = "completed"
                trial["criterion"] = float(np.mean([f["mcc"] for f in trial["folds"].values()]))
                trial["environment"] = _environment()
                trial["run_id"] = _log_trial(grid, trial, release_sha256)
            write_json_atomic(grid.ledger_path, ledger)
    return ledger


def family_lock(trials: list[Mapping[str, Any]], tolerance: float = TOLERANCE) -> dict[str, Any]:
    """Among the trials within `tolerance` of the best criterion, the cheapest, then grid order."""

    best = max(t["criterion"] for t in trials)
    tied = [t for t in trials if t["criterion"] >= best - tolerance]
    chosen = min(tied, key=lambda t: (GridConfig(t["family"], t["params"], t["index"]).cost(), t["index"]))
    return {"config": chosen["config"], "params": chosen["params"], "criterion": chosen["criterion"],
            "best_criterion": best, "tied": len(tied), "tolerance": tolerance}  # fmt: skip


def reference_ledger(grid: G0Grid) -> dict[str, Any] | None:
    """The pinned ledger of the reference grid, or None when the contract names none."""

    if grid.reference_ledger is None:
        return None
    if sha256_file(grid.reference_ledger) != grid.reference_ledger_sha256:
        raise ValueError("the reference G0 ledger differs from its pinned hash")
    reference = json.loads(grid.reference_ledger.read_text(encoding="utf-8"))
    if reference["contract_sha256"] != grid.reference_contract_sha256:
        raise ValueError("the reference G0 ledger belongs to another contract")
    if reference["datasets"] != {d: dict(files) for d, files in grid.datasets.items()}:
        raise ValueError("the reference G0 ledger was written for other training files")
    return reference


def check_reference(ledger: Mapping[str, Any], reference: Mapping[str, Any]) -> int:
    """Trials shared with the reference must reproduce its fold MCCs exactly; returns their count."""

    def key(t: Mapping[str, Any]) -> tuple:
        return t["dataset"], t["family"], json.dumps(t["params"], sort_keys=True)

    known = {key(t): t for t in reference["trials"]}
    shared = 0
    for trial in ledger["trials"]:
        match = known.get(key(trial))
        if match is None or trial["status"] != "completed":
            continue
        if {k: v["mcc"] for k, v in trial["folds"].items()} != {k: v["mcc"] for k, v in match["folds"].items()}:
            raise ValueError(f"{trial['dataset']} {trial['config']} does not reproduce the reference fold MCCs")
        shared += 1
    return shared


def locks(grid: G0Grid, ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Family locks and the best member per dataset; needs every trial of the dataset complete."""

    reference = reference_ledger(grid)
    if reference is not None:
        check_reference(ledger, reference)
    fitted = {c.family for c in grid.configs}
    result = {}
    for dataset in grid.datasets:
        trials = [t for t in ledger["trials"] if t["dataset"] == dataset]
        if any(t["status"] != "completed" for t in trials):
            raise ValueError(f"the grid of {dataset} is not complete")
        family = {}
        for f in FAMILIES:
            source = ledger if f in fitted else reference
            if source is None:
                raise ValueError(f"{f} is neither fitted by this grid nor taken from a reference ledger")
            pool = [t for t in source["trials"] if t["dataset"] == dataset and t["family"] == f]
            family[f] = {**family_lock(pool, grid.lock_tolerance[f]),
                         "source": "this grid" if f in fitted else "reference ledger"}  # fmt: skip
        lr, xgb = family["logistic_regression"]["criterion"], family["xgboost"]["criterion"]
        result[dataset] = {
            "analysis_scope": grid.scopes[dataset],
            "families": family,
            "best_member": "xgboost" if xgb > lr + TOLERANCE else "logistic_regression",
            "fits": 5 * len(trials),
        }
    return result


def run_final_fits(grid: G0Grid, *, release_sha256: str | None = None, max_fits: int | None = None) -> dict[str, Any]:
    """Refit both family locks of every dataset on all training rows and save each model."""

    import joblib

    ledger = json.loads(grid.ledger_path.read_text(encoding="utf-8"))
    if ledger["contract_sha256"] != grid.contract_sha256:
        raise ValueError("the grid ledger belongs to another G0 contract")
    lock = locks(grid, ledger)

    def create() -> dict[str, Any]:
        jobs = [{"dataset": d, "family": f, "seed": s, "params": lock[d]["families"][f]["params"], "status": "pending"}
                for d in grid.datasets for f in FAMILIES
                for s in ((SELECTION_SEED,) if f == "logistic_regression" else grid.run_seeds)]  # fmt: skip
        return {"contract_sha256": grid.contract_sha256, "release_sha256": release_sha256,
                "datasets": {d: dict(files) for d, files in grid.datasets.items()},
                "grid_ledger_sha256": sha256_file(grid.ledger_path), "locks": lock,
                "reference_ledger_sha256": grid.reference_ledger_sha256,
                "test_partitions_read": False, "jobs": jobs}  # fmt: skip

    plan = _open_ledger(grid.final_path, grid, create)
    if plan["grid_ledger_sha256"] != sha256_file(grid.ledger_path):
        raise ValueError("the grid ledger changed after the final plan was written")
    done = 0
    for job in plan["jobs"]:
        if job["status"] == "completed":
            continue
        if max_fits is not None and done >= max_fits:
            break
        x, y, _ = _data(grid, job["dataset"])
        estimator = make_estimator(job["family"], job["params"], grid.fixed[job["family"]], job["seed"])
        cost = _timed_fit(estimator, x, y)
        path = grid.output_root / "final" / job["dataset"] / job["family"] / f"seed-{job['seed']}.joblib"
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(estimator, path)
        job.update(status="completed", model_sha256=sha256_file(path), environment=_environment(),
                   threads=_threads(job["family"], grid.fixed[job["family"]]), **cost)  # fmt: skip
        job["run_id"] = _log_final(grid, job, release_sha256)
        done += 1
        write_json_atomic(grid.final_path, plan)
    return plan


def report(grid: G0Grid) -> dict[str, Any]:
    """Counts and, for a complete grid, the locks; trains nothing."""

    if not grid.ledger_path.exists():
        return {"grid": "not started"}
    ledger = json.loads(grid.ledger_path.read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    for trial in ledger["trials"]:
        counts[trial["status"]] = counts.get(trial["status"], 0) + 1
    result: dict[str, Any] = {"trials": counts, "fits_completed": ledger["fits_completed"]}
    if counts.get("completed") == len(ledger["trials"]):
        result["locks"] = locks(grid, ledger)
    if grid.final_path.exists():
        jobs = json.loads(grid.final_path.read_text(encoding="utf-8"))["jobs"]
        result["final_fits"] = {s: sum(j["status"] == s for j in jobs) for s in ("completed", "pending")}
    return result


def _client(grid: G0Grid) -> tuple[Any, str] | None:
    if grid.tracking_uri is None:
        return None
    from mlflow import MlflowClient

    from .canonical_neural import _get_or_create_experiment

    client = MlflowClient(tracking_uri=grid.tracking_uri)
    return client, _get_or_create_experiment(client, grid.experiment_name, None)


def _log(grid: G0Grid, key: str, role: str, params: Mapping[str, Any], metrics: Mapping[str, float]) -> str | None:
    tracked = _client(grid)
    if tracked is None:
        return None
    from .canonical_neural import _get_or_create_mlflow_run

    client, experiment = tracked
    run_id = _get_or_create_mlflow_run(client, experiment, run_name=key, identity_tag="capsprom.job_key",
                                       identity_value=key, extra_tags={"capsprom.run_role": role})  # fmt: skip
    for name, value in params.items():
        client.log_param(run_id, name, value)
    for name, value in metrics.items():
        client.log_metric(run_id, name, value)
    client.set_terminated(run_id, status="FINISHED")
    return run_id


def _log_trial(grid: G0Grid, trial: Mapping[str, Any], release_sha256: str | None) -> str | None:
    folds = trial["folds"].values()
    metrics = {"inner_mcc_mean": trial["criterion"], "wall_seconds": sum(f["wall_seconds"] for f in folds),
               "cpu_seconds": sum(f["cpu_seconds"] for f in folds)}  # fmt: skip
    metrics.update({f"inner_mcc_fold_{k}": v["mcc"] for k, v in trial["folds"].items()})
    params = {"dataset": trial["dataset"], "family": trial["family"], **trial["params"], "seed": SELECTION_SEED,
              "contract_sha256": grid.contract_sha256, "release_sha256": release_sha256,
              "train_sha256": grid.datasets[trial["dataset"]]["train_sha256"], **trial["environment"]}  # fmt: skip
    return _log(grid, f"{trial['dataset']}--{trial['config']}", "grid_trial", params, metrics)


def _log_final(grid: G0Grid, job: Mapping[str, Any], release_sha256: str | None) -> str | None:
    params = {"dataset": job["dataset"], "family": job["family"], **job["params"], "seed": job["seed"],
              "contract_sha256": grid.contract_sha256, "release_sha256": release_sha256,
              "model_sha256": job["model_sha256"], **job["environment"]}  # fmt: skip
    metrics = {"wall_seconds": job["wall_seconds"], "cpu_seconds": job["cpu_seconds"]}
    return _log(grid, f"{job['dataset']}--{job['family']}--seed-{job['seed']}--final", "final_fit", params, metrics)
