"""Test scoring of the local G3 final models (release configs/capsprom_g3_local_final_v1_test_release_v1.yaml).

Stage `test` of configs/capsprom_g3_local_final_v1.yaml (R-324, R-328). It trains nothing.
For each dataset and run seed it scores the test panel of the materialization record with
strategy A (the final model) and sensitivity C (the mean positive score of the five
inner-fold best checkpoints, R-189). Each checkpoint must match its hash in the final-fit
plan, and each panel its hash in the materialization record, before it is read.

The stage needs its release, never the contract alone: the release pins the final-fit plan
and the execution successor of protocol v6, whose `test_evaluation_enabled` must be true.
The plan state is rewritten atomically after every scored job. When every job is done, a
report gives the MCC of every model and the seed median, each with the homology-group
bootstrap interval of protocol v6. Nothing here may feed back into a lock, an epoch, a
threshold, or any other choice.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np
import yaml

from .data.loading import sha256_file
from .g3_final import FinalStage
from .recon_global import RUNNER_CONTRACT_VERSION, check_release, config_key, model_contract
from .state import write_json_atomic
from .statistical_comparison import group_bootstrap_mcc_intervals

GATE = "test_evaluation_enabled"
STRATEGIES = ("A", "C")
COLUMNS = ("record_id", "sequence", "label", "group", "negative_family")
PREDICTION_COLUMNS = ["record_id", "group", "negative_family", "label", "y_score", "y_pred"]
# checkpoint path, lock config, seed, sequences -> positive scores (relative capsule score),
# or (positive scores, decisions)
Predict = Callable[[Path, Mapping[str, Any], int, Sequence[str]], Any]


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class TestStage:
    contract_sha256: str
    release_sha256: str
    datasets: tuple[str, ...]
    scopes: Mapping[str, str]  # dataset -> primary or sensitivity
    seeds: tuple[int, ...]
    locks: Mapping[str, Mapping[str, Any]]  # dataset -> lock entry with its config
    final_plan: Mapping[str, Any]
    final_root: Path  # output root of the stage-3 contract
    panels: Mapping[str, tuple[Path, str]]  # dataset -> test panel path and SHA-256
    uncertainty: Mapping[str, Any]  # confidence_level, bootstrap_resamples, resampling_seed
    # rule (ii) sensitivity (R-182, F-209): removed test record ids for the whole identity and
    # the expected removed (positives, negatives) per dataset from test_removal.csv
    rule_ii_removed: frozenset[str] = frozenset()
    rule_ii_expected: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    tracking_uri: str | None = None  # one MLflow run per scored job when set
    experiment: str = "capsprom-g3-local-final-v1-test"  # the MLflow experiment, <contract name>-test
    model: str = "capsprom"  # the capsprom.model tag of the MLflow runs
    test_dir: str = "test"  # "test_recon" when capsprom.recon_test retargets the panels

    @property
    def output_dir(self) -> Path:
        return self.final_root / self.test_dir

    @property
    def plan_path(self) -> Path:
        return self.output_dir / "plan_state.json"

    def checkpoints(self, dataset: str, seed: int, strategy: str) -> list[tuple[Path, str]]:
        """Checkpoint paths of one score job with the hashes recorded in the final-fit plan."""

        jobs = [j for j in self.final_plan["jobs"] if (j["dataset"], j["seed"]) == (dataset, seed)]
        if strategy == "A":
            job = next(j for j in jobs if j["stage"] == "final_fit")
            if job["status"] != "completed_final_fit_training":
                raise ValueError(f"no final model for {dataset} seed {seed}")
            return [(self.final_root / "final" / dataset / f"seed-{seed}" / "best.pt", job["checkpoint_sha256"])]
        folds = sorted((j for j in jobs if j["stage"] == "inner_fold"), key=lambda j: j["fold"])
        if [j["fold"] for j in folds] != list(range(5)) or any(j["status"] != "completed" for j in folds):
            raise ValueError(f"the five fold checkpoints of {dataset} seed {seed} are not all completed")
        key = config_key(self.locks[dataset]["config"])
        root = self.final_root / "epochs" / f"seed-{seed}" / "jobs" / key / dataset
        return [(root / f"fold-{j['fold']}" / "best.pt", j["checkpoint_sha256"]) for j in folds]


def load_test_stage(stage: FinalStage, root: Path, release_path: Path | None) -> TestStage:
    """Check the release and every pin it names; the contract alone never opens this stage."""

    if release_path is None:
        raise ValueError("the test stage needs its release, which pins the protocol execution successor")
    release_sha256 = check_release(release_path, "final_contract_sha256", stage.sha256, GATE)
    scope = _load(release_path)["scope"]
    inherits = stage.contract["inherits"]
    for key in ("lock_record", "materialization_record"):
        if scope[f"{key}_sha256"] != inherits[f"{key}_sha256"]:
            raise ValueError(f"the release pins another {key}")
    uncertainty = open_protocol(root, scope)
    if not stage.plan_path.exists() or sha256_file(stage.plan_path) != scope["final_fit_plan_sha256"]:
        raise ValueError("the final-fit plan state differs from the one the release pins")
    if [int(seed) for seed in scope["seeds"]] != list(stage.seeds):
        raise ValueError("the release seeds differ from the stage-3 contract")
    study = stage.study
    record = json.loads((root / inherits["materialization_record"]).read_text(encoding="utf-8"))
    folder = root / study.training_contract["data"]["proposed"]["materialized_root"]
    panels = {d: (folder / d / record["datasets"][d]["test"]["file"], record["datasets"][d]["test"]["sha256"])
              for d in study.datasets}  # fmt: skip
    from .data.common_training import materialized_dataset_id

    entries = study.training_contract["data"]["established"]["datasets"]
    scopes = {materialized_dataset_id(study.training_contract, e): e["analysis_scope"] for e in entries}
    removed, expected = load_rule_ii(root, scope, {e["dataset_id"]: materialized_dataset_id(study.training_contract, e)
                                                   for e in entries})  # fmt: skip
    tracking = stage.contract.get("execution", {}).get("tracking_uri")
    return TestStage(
        contract_sha256=stage.sha256,
        release_sha256=release_sha256,
        datasets=study.datasets,
        scopes=scopes,
        seeds=stage.seeds,
        locks=stage.locks,
        final_plan=json.loads(stage.plan_path.read_text(encoding="utf-8")),
        final_root=stage.output_root,
        panels=panels,
        uncertainty=uncertainty,
        rule_ii_removed=removed,
        rule_ii_expected=expected,
        tracking_uri=None if tracking is None else tracking.replace(
            "sqlite:///outputs/", f"sqlite:///{(root / 'outputs').as_posix()}/"),
        experiment=f"{stage.contract['contract']['name']}-test",
    )


def open_protocol(root: Path, scope: Mapping[str, Any]) -> dict[str, Any]:
    """The bootstrap settings of protocol v6, once its pinned execution successor opens the test gate."""

    successor_path = root / scope["evaluation_protocol_execution"]
    if sha256_file(successor_path) != scope["evaluation_protocol_execution_sha256"]:
        raise ValueError("the protocol execution successor differs from the release pin")
    successor = _load(successor_path)
    if successor["execution_gates"].get(GATE) is not True:
        raise ValueError(f"{GATE} of the protocol execution successor is closed")
    protocol_path = root / successor["protocol"]["executes"]
    if sha256_file(protocol_path) != successor["protocol"]["executes_sha256"]:
        raise ValueError("protocol v6 differs from the hash its execution successor pins")
    rules = _load(protocol_path)["uncertainty"]
    if rules["bootstrap_unit"] != "homology_group":
        raise ValueError("the protocol bootstrap unit is not the homology group")
    return {
        "confidence_level": float(rules["confidence_level"]),
        "bootstrap_resamples": int(rules["bootstrap_resamples"]),
        "resampling_seed": int(rules["resampling_seed"]),
    }


def load_rule_ii(root: Path, scope: Mapping[str, Any], dataset_ids: Mapping[str, str]
                 ) -> tuple[frozenset[str], dict[str, tuple[int, int]]]:  # fmt: skip
    """The rule (ii) removal list of the orig-common-v1 identity, checked against the residual audit state.

    The release names the committed audit state (pinned by hash), the committed
    test_removal.csv, and the removal list staged on the host; the list must hash to the
    audit state's `removed["orig-common-v1"]` digest and test_removal.csv to its report digest.
    """

    state_path = root / scope["rule_ii_audit_state"]
    if sha256_file(state_path) != scope["rule_ii_audit_state_sha256"]:
        raise ValueError("the residual audit state differs from the release pin")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    removal_path = state_path.parent / "test_removal.csv"
    if sha256_file(removal_path) != state["reports"]["test_removal.csv"]["sha256"]:
        raise ValueError("test_removal.csv differs from the residual audit state")
    listed = state["removed"]["orig-common-v1"]
    list_path = root / scope["rule_ii_removed_list"]
    if sha256_file(list_path) != listed["sha256"]:
        raise ValueError("the rule (ii) removal list differs from the residual audit state")
    # each line is "<audit dataset>.orig-common-v1:<record_id>"; the panels hold the bare record_id
    lines = [line for line in list_path.read_text(encoding="utf-8").splitlines() if line]
    if not all(line.split(":", 1)[0].endswith(".orig-common-v1") for line in lines):
        raise ValueError("a rule (ii) removal line lacks the orig-common-v1 dataset prefix")
    removed = frozenset(line.split(":", 1)[1] for line in lines)
    if len(removed) != int(listed["records"]):
        raise ValueError("the rule (ii) removal list does not hold the audited record count")
    expected = {}
    with removal_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["identity"] == "orig-common-v1":
                expected[dataset_ids[row["dataset"]]] = (int(row["removed_positives"]), int(row["removed_negatives"]))
    return removed, expected


def load_or_create_plan(stage: TestStage) -> dict[str, Any]:
    if stage.plan_path.exists():
        plan = json.loads(stage.plan_path.read_text(encoding="utf-8"))
        if plan["contract_sha256"] != stage.contract_sha256:
            raise ValueError("the test plan state belongs to another stage-3 contract")
        if plan["final_plan_sha256"] != _plan_digest(stage.final_plan):
            raise ValueError("the test plan state belongs to another final-fit plan")
        return plan
    plan = {
        "schema_version": 1,
        "contract_sha256": stage.contract_sha256,
        "final_plan_sha256": _plan_digest(stage.final_plan),
        "test_partitions_read": False,
        "jobs": [{"dataset": d, "seed": s, "strategy": k, "status": "pending", "attempts": 0, "error": None}
                 for d in stage.datasets for s in stage.seeds for k in STRATEGIES],  # fmt: skip
    }
    write_json_atomic(stage.plan_path, plan)
    return plan


def _plan_digest(plan: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def read_panel(path: Path, sha256: str) -> dict[str, list]:
    """Read one test panel after its hash check."""

    if sha256_file(path) != sha256:
        raise ValueError(f"test panel differs from the materialization record: {path.name}")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"unexpected test panel columns in {path.name}")
        rows = list(reader)
    labels = [int(row["label"]) for row in rows]
    if not rows or set(labels) != {0, 1}:
        raise ValueError(f"test panel {path.name} must hold both classes")
    return {
        "record_id": [row["record_id"] for row in rows],
        "sequence": [row["sequence"] for row in rows],
        "label": labels,
        "group": [row["group"] for row in rows],
        "negative_family": [row["negative_family"] for row in rows],
    }


def _write_predictions(path: Path, panel: Mapping[str, list], scores: np.ndarray, decisions: np.ndarray) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(PREDICTION_COLUMNS)
        for i, record_id in enumerate(panel["record_id"]):
            writer.writerow([record_id, panel["group"][i], panel["negative_family"][i], panel["label"][i],
                             repr(float(scores[i])), int(decisions[i])])  # fmt: skip
    temporary.replace(path)
    return sha256_file(path)


def decide(scores: np.ndarray) -> np.ndarray:
    """Positive only above 0.5: the capsule argmax with exact ties to class 0."""

    return (np.asarray(scores, dtype=float) > 0.5).astype(int)


def run_test_scoring(stage: TestStage, predict: Predict, *, max_jobs: int | None = None) -> dict[str, Any]:
    """Score the pending jobs in plan order; stop at the first failure; report when all are done."""

    plan = load_or_create_plan(stage)
    panels: dict[str, dict[str, list]] = {}
    done = 0
    for job in plan["jobs"]:
        if job["status"] == "completed":
            continue
        if max_jobs is not None and done >= max_jobs:
            break
        dataset, seed, strategy = job["dataset"], job["seed"], job["strategy"]
        job["attempts"] += 1
        write_json_atomic(stage.plan_path, plan)
        try:
            checkpoints = stage.checkpoints(dataset, seed, strategy)
            for path, expected in checkpoints:
                if sha256_file(path) != expected:
                    raise ValueError(f"checkpoint differs from the final-fit plan: {path}")
            if dataset not in panels:
                panels = {dataset: read_panel(*stage.panels[dataset])}
                if not plan["test_partitions_read"]:
                    plan["test_partitions_read"] = True
            panel = panels[dataset]
            config = stage.locks[dataset]["config"]
            outputs = [predict(path, config, seed, panel["sequence"]) for path, _ in checkpoints]
            # a predictor may return (scores, decisions) when its decision is not the score above 0.5
            # exactly (the CNNProm argmax, G1); the mean of several checkpoints is always decided on the score
            given = outputs[0][1] if len(outputs) == 1 and isinstance(outputs[0], tuple) else None
            scores = np.mean([np.asarray(o[0] if isinstance(o, tuple) else o, dtype=float) for o in outputs], axis=0)
            if scores.shape != (len(panel["label"]),) or not np.all(np.isfinite(scores)):
                raise ValueError("predict returned scores of the wrong shape or non-finite values")
            decisions = decide(scores) if given is None else np.asarray(given, dtype=int)
            if decisions.shape != scores.shape:
                raise ValueError("predict returned decisions of the wrong shape")
            out = stage.output_dir / "predictions" / dataset / f"seed-{seed}-{strategy}.csv"
            predictions_sha256 = _write_predictions(out, panel, scores, decisions)
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(stage.plan_path, plan)
            raise
        from sklearn.metrics import matthews_corrcoef

        job.update(status="completed", error=None, rows=len(panel["label"]),
                   mcc=float(matthews_corrcoef(panel["label"], decisions)),
                   predictions_sha256=predictions_sha256, release_sha256=stage.release_sha256,
                   checkpoint_sha256=[sha for _, sha in checkpoints])  # fmt: skip
        run_id = _log_mlflow(stage, job)
        if run_id is not None:
            job["run_id"] = run_id
        write_json_atomic(stage.plan_path, plan)
        done += 1
    if all(job["status"] == "completed" for job in plan["jobs"]):
        write_json_atomic(stage.output_dir / "test_report.json", test_report(stage, plan))
    return plan


def _read_predictions(path: Path) -> dict[str, list]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {"label": [int(r["label"]) for r in rows], "group": [r["group"] for r in rows],
            "record_id": [r["record_id"] for r in rows], "y_pred": [int(r["y_pred"]) for r in rows]}  # fmt: skip


def _rule_ii(stage: TestStage, dataset: str, reference: Mapping[str, list], vectors: Mapping[str, list],
             summaries: Mapping[str, list]) -> dict[str, Any]:  # fmt: skip
    """The rule (ii) sensitivity: the same models without the removed test rows (R-182, F-209)."""

    keep = [record not in stage.rule_ii_removed for record in reference["record_id"]]
    removed_labels = [y for y, k in zip(reference["label"], keep) if not k]
    counts = (sum(removed_labels), len(removed_labels) - sum(removed_labels))
    expected = stage.rule_ii_expected.get(dataset, (0, 0))
    if stage.rule_ii_removed and counts != expected:
        raise ValueError(f"rule (ii) removes {counts} (positives, negatives) of {dataset}, the audit says {expected}")
    entry: dict[str, Any] = {"removed_rows": len(removed_labels), "removed_positives": counts[0],
                             "removed_negatives": counts[1]}  # fmt: skip
    if not removed_labels:
        entry["unchanged"] = True
        return entry
    subset = lambda values: [v for v, k in zip(values, keep) if k]  # noqa: E731
    intervals = group_bootstrap_mcc_intervals(
        subset(reference["label"]), subset(reference["group"]), {key: subset(v) for key, v in vectors.items()},
        resamples=stage.uncertainty["bootstrap_resamples"], random_seed=stage.uncertainty["resampling_seed"],
        confidence_level=stage.uncertainty["confidence_level"], summaries=summaries,
    )  # fmt: skip
    entry["strategies"] = {k: {"seed_median": intervals[f"{k}:seed_median"],
                               "seeds": {str(s): intervals[f"{k}:{s}"] for s in stage.seeds}}
                           for k in STRATEGIES}  # fmt: skip
    return entry


def _log_mlflow(stage: TestStage, job: Mapping[str, Any]) -> str | None:
    """One MLflow run per scored job, reused on resume through its identity tag."""

    if stage.tracking_uri is None:
        return None
    import mlflow
    from mlflow import MlflowClient

    from .canonical_neural import _get_or_create_experiment, _get_or_create_mlflow_run

    mlflow.set_tracking_uri(stage.tracking_uri)
    client = MlflowClient()
    experiment_id = _get_or_create_experiment(client, stage.experiment, None)
    key = f"{job['dataset']}/seed-{job['seed']}/{job['strategy']}/test"
    run_id = _get_or_create_mlflow_run(
        client, experiment_id, run_name=key, identity_tag="capsprom.fit_key", identity_value=key,
        extra_tags={"capsprom.model": stage.model, "capsprom.run_role": "test_scoring",
                    "capsprom.final_contract_sha256": stage.contract_sha256,
                    "capsprom.release_sha256": stage.release_sha256},
    )  # fmt: skip
    logged = client.get_run(run_id).data.params
    params = {"dataset": job["dataset"], "seed": job["seed"], "strategy": job["strategy"],
              "test_sha256": stage.panels[job["dataset"]][1], "predictions_sha256": job["predictions_sha256"]}  # fmt: skip
    for name, value in params.items():
        if name not in logged:
            client.log_param(run_id, name, value)
    client.log_metric(run_id, "test_mcc", float(job["mcc"]))
    client.set_terminated(run_id, status="FINISHED")
    return run_id


def test_report(stage: TestStage, plan: Mapping[str, Any]) -> dict[str, Any]:
    """MCC per model and the seed median per strategy, with homology-group bootstrap intervals."""

    datasets = {}
    for dataset in stage.datasets:
        jobs = [j for j in plan["jobs"] if j["dataset"] == dataset]
        vectors, reference = {}, None
        for job in jobs:
            path = stage.output_dir / "predictions" / dataset / f"seed-{job['seed']}-{job['strategy']}.csv"
            if sha256_file(path) != job["predictions_sha256"]:
                raise ValueError(f"prediction file differs from the plan state: {path}")
            rows = _read_predictions(path)
            if reference is None:
                reference = rows
            elif (rows["record_id"], rows["label"]) != (reference["record_id"], reference["label"]):
                raise ValueError(f"prediction files of {dataset} do not share their rows")
            vectors[f"{job['strategy']}:{job['seed']}"] = rows["y_pred"]
        assert reference is not None
        summaries = {f"{k}:seed_median": [f"{k}:{s}" for s in stage.seeds] for k in STRATEGIES}
        intervals = group_bootstrap_mcc_intervals(
            reference["label"], reference["group"], vectors,
            resamples=stage.uncertainty["bootstrap_resamples"],
            random_seed=stage.uncertainty["resampling_seed"],
            confidence_level=stage.uncertainty["confidence_level"], summaries=summaries,
        )  # fmt: skip
        datasets[dataset] = {
            "analysis_scope": stage.scopes.get(dataset),
            "rows": len(reference["label"]),
            "positives": sum(reference["label"]),
            "groups": len(set(reference["group"])),
            "strategies": {k: {"seed_median": intervals[f"{k}:seed_median"],
                               "seeds": {str(s): intervals[f"{k}:{s}"] for s in stage.seeds}}
                           for k in STRATEGIES},  # fmt: skip
            "rule_ii": _rule_ii(stage, dataset, reference, vectors, summaries),
        }
    matched = sum(entry["rule_ii"]["removed_rows"] for entry in datasets.values())
    if stage.rule_ii_removed and matched != len(stage.rule_ii_removed):
        raise ValueError(f"rule (ii) matched {matched} test rows, the list holds {len(stage.rule_ii_removed)}")
    return {
        "contract_sha256": stage.contract_sha256,
        "release_sha256": stage.release_sha256,
        "final_plan_sha256": plan["final_plan_sha256"],
        "uncertainty": dict(stage.uncertainty, bootstrap_unit="homology_group"),
        "primary": "A",
        "sensitivity": "C (mean positive score of the five fold checkpoints, R-189); no confirmatory reading",
        "selection_use": "forbidden; nothing here changes a lock, an epoch, or a threshold",
        "datasets": datasets,
    }


def checkpoint_predictor(training: Mapping[str, Any], *, device: str, batch_size: int = 512,
                         adjust: Callable[[Any], Any] | None = None) -> Predict:
    """Positive relative capsule score of a CapsProm checkpoint, in batches, model loaded once per call.

    `adjust` is the training change of the stage-3 contract (g3_final.training_adjust), applied to
    the rebuilt engine config as in the fits, so the model has the layers its checkpoint holds.
    """

    import torch

    from .canonical_neural import _canonical_training_config
    from .models.capsprom import binary_capsule_predictions
    from .neural_training import _resolve_device, build_neural_model, encode_one_hot

    def predict(path: Path, config: Mapping[str, Any], seed: int, sequences: Sequence[str]) -> np.ndarray:
        settings = _canonical_training_config(model_contract("capsprom", config, training), seed, path.parent)
        if adjust is not None:
            settings = adjust(settings)
        if settings.model_name == "cnnprom_layered":  # G2a (E4): CNN score and argmax, as for G1
            from dataclasses import replace

            from .neural_training import predict_cnnprom_checkpoint

            return predict_cnnprom_checkpoint(list(sequences), replace(settings, checkpoint_path=path, device=device))
        target = _resolve_device(device)
        model = build_neural_model(settings).to(target)
        state = torch.load(path, map_location=target, weights_only=False)
        model.load_state_dict(state["model_state"])
        model.eval()
        scores = []
        with torch.no_grad():
            for start in range(0, len(sequences), batch_size):
                features = encode_one_hot(sequences[start:start + batch_size], settings.capsule.sequence_length)
                positive, _ = binary_capsule_predictions(model(features.to(target)).scores)
                scores.append(positive.detach().cpu().numpy())
        return np.concatenate(scores)

    return predict


def training_settings(stage: FinalStage, device: str) -> dict[str, Any]:
    training = stage.study.contract["training"]
    return {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": device,
            "maximum_epochs": int(training["maximum_epochs"]), "patience": int(training["patience"])}  # fmt: skip
