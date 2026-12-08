"""Test scoring of the local G0 final models (logistic regression and XGBoost, configs/g0_local_grid_v2.yaml).

Stage `test` of the G0 v2 contract, opened only by a release that opens its `test_evaluation_enabled`
alone. It trains nothing. Each of the 396 final models of the final-fit plan (R-385; one logistic
regression per dataset, seed 42, and XGBoost with the ten run seeds) is checked against its hash
in that plan and scores every row of its dataset's test panel once, on the features of the
contract. G0 has strategy A only. The library versions must equal those the final fits recorded,
so a model is never read by another scikit-learn or XGBoost. The plan state is rewritten
atomically after every job; when all are done, a report gives the MCC of every model and, for
XGBoost, the seed median, with the homology-group bootstrap of protocol v6 and the rule (ii)
sensitivity. Prediction files, panel checks and protocol pins are those of capsprom.g3_test.
Nothing here may feed back into a lock, a threshold, or any other choice.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import yaml

from . import g3_test
from .data.loading import sha256_file
from .recon_global import check_release
from .state import write_json_atomic
from .statistical_comparison import group_bootstrap_mcc_intervals

GATE = "test_evaluation_enabled"
CONTRACT_KEY = "g0_contract_sha256"
FAMILIES = ("logistic_regression", "xgboost")
LIBRARIES = ("numpy", "scikit-learn", "xgboost")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class G0TestStage:
    contract_sha256: str
    release_sha256: str
    datasets: tuple[str, ...]
    scopes: Mapping[str, str]
    final_plan: Mapping[str, Any]
    g0_root: Path  # output root of the G0 contract: final/plan.json and final/<dataset>/<family>/seed-<s>.joblib
    panels: Mapping[str, tuple[Path, str]]
    features: Mapping[str, Any]
    uncertainty: Mapping[str, Any]
    rule_ii_removed: frozenset[str] = frozenset()
    rule_ii_expected: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    test_dir: str = "test"  # "test_recon" when capsprom.recon_test retargets the panels

    @property
    def output_dir(self) -> Path:
        return self.g0_root / self.test_dir

    @property
    def plan_path(self) -> Path:
        return self.output_dir / "plan_state.json"

    def model(self, job: Mapping[str, Any]) -> tuple[Path, str]:
        final = next(j for j in self.final_plan["jobs"]
                     if (j["dataset"], j["family"], j["seed"]) == (job["dataset"], job["family"], job["seed"]))  # fmt: skip
        if final["status"] != "completed":
            raise ValueError(f"no final model for {job['dataset']} {job['family']} seed {job['seed']}")
        path = self.g0_root / "final" / job["dataset"] / job["family"] / f"seed-{job['seed']}.joblib"
        return path, final["model_sha256"]


def check_libraries(final_plan: Mapping[str, Any]) -> dict[str, str]:
    """The installed numpy, scikit-learn and XGBoost must equal those of every final fit."""

    installed = {name: metadata.version(name) for name in LIBRARIES}
    for job in final_plan["jobs"]:
        recorded = {name: job["environment"][name] for name in LIBRARIES}
        if recorded != installed:
            raise ValueError(f"library versions {installed} differ from the final fits' {recorded}")
    return installed


def load_g0_test_stage(contract_path: Path, root: Path, release_path: Path | None, g0_root: Path) -> G0TestStage:
    """Check the release and every pin it names; the contract alone never opens this stage."""

    if release_path is None:
        raise ValueError("the G0 test stage needs its release, which pins the protocol execution successor")
    contract_sha256 = sha256_file(contract_path)
    release_sha256 = check_release(release_path, CONTRACT_KEY, contract_sha256, GATE)
    contract, scope = _load(contract_path), _load(release_path)["scope"]
    inherits = contract["inherits"]
    if scope["materialization_record_sha256"] != inherits["materialization_record_sha256"]:
        raise ValueError("the release pins another materialization record")
    plan_path = g0_root / "final" / "plan.json"
    if not plan_path.exists() or sha256_file(plan_path) != scope["final_fit_plan_sha256"]:
        raise ValueError("the G0 final-fit plan differs from the one the release pins")
    final_plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if final_plan["contract_sha256"] != contract_sha256:
        raise ValueError("the G0 final-fit plan belongs to another contract")
    check_libraries(final_plan)
    uncertainty = g3_test.open_protocol(root, scope)
    record_path = root / inherits["materialization_record"]
    if sha256_file(record_path) != inherits["materialization_record_sha256"]:
        raise ValueError("the materialization record differs from the G0 contract")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    from .data.common_training import materialized_dataset_id

    training = _load(root / inherits["training_contract"])
    entries = training["data"]["established"]["datasets"]
    datasets = tuple(materialized_dataset_id(training, e) for e in entries)
    if list(scope["datasets"]) != list(datasets):
        raise ValueError("the release datasets differ from the training contract order")
    folder = root / training["data"]["proposed"]["materialized_root"]
    panels = {d: (folder / d / record["datasets"][d]["test"]["file"], record["datasets"][d]["test"]["sha256"])
              for d in datasets}  # fmt: skip
    removed, expected = g3_test.load_rule_ii(root, scope, {e["dataset_id"]: d for e, d in zip(entries, datasets)})
    return G0TestStage(
        contract_sha256=contract_sha256,
        release_sha256=release_sha256,
        datasets=datasets,
        scopes={d: e["analysis_scope"] for e, d in zip(entries, datasets)},
        final_plan=final_plan,
        g0_root=g0_root,
        panels=panels,
        features=contract["features"],
        uncertainty=uncertainty,
        rule_ii_removed=removed,
        rule_ii_expected=expected,
    )


def _features(stage: G0TestStage, sequences: list[str]) -> np.ndarray:
    from .features import build_feature_set, feature_spec_from_mapping
    from .runner import encode_sequences_batched

    return np.asarray(encode_sequences_batched(sequences, build_feature_set(feature_spec_from_mapping(stage.features))))


def load_or_create_plan(stage: G0TestStage) -> dict[str, Any]:
    final_digest = sha256_file(stage.g0_root / "final" / "plan.json")
    if stage.plan_path.exists():
        plan = json.loads(stage.plan_path.read_text(encoding="utf-8"))
        if (plan["contract_sha256"], plan["final_plan_sha256"]) != (stage.contract_sha256, final_digest):
            raise ValueError("the test plan state belongs to another G0 contract or final-fit plan")
        return plan
    plan = {
        "schema_version": 1,
        "contract_sha256": stage.contract_sha256,
        "final_plan_sha256": final_digest,
        "test_partitions_read": False,
        "jobs": [{"dataset": j["dataset"], "family": j["family"], "seed": j["seed"], "status": "pending",
                  "attempts": 0, "error": None}
                 for d in stage.datasets for j in stage.final_plan["jobs"] if j["dataset"] == d],  # fmt: skip
    }
    write_json_atomic(stage.plan_path, plan)
    return plan


def run_g0_test_scoring(stage: G0TestStage, *, max_jobs: int | None = None) -> dict[str, Any]:
    """Score the pending jobs in plan order; stop at the first failure; report when all are done."""

    import joblib
    from sklearn.metrics import matthews_corrcoef

    plan = load_or_create_plan(stage)
    cache: dict[str, tuple[dict[str, list], np.ndarray]] = {}
    done = 0
    for job in plan["jobs"]:
        if job["status"] == "completed":
            continue
        if max_jobs is not None and done >= max_jobs:
            break
        job["attempts"] += 1
        write_json_atomic(stage.plan_path, plan)
        dataset = job["dataset"]
        try:
            path, expected = stage.model(job)
            if sha256_file(path) != expected:
                raise ValueError(f"model differs from the final-fit plan: {path}")
            if dataset not in cache:
                panel = g3_test.read_panel(*stage.panels[dataset])
                cache = {dataset: (panel, _features(stage, panel["sequence"]))}
                plan["test_partitions_read"] = True
            panel, x = cache[dataset]
            scores = np.asarray(joblib.load(path).predict_proba(x)[:, 1], dtype=float)
            if scores.shape != (len(panel["label"]),) or not np.all(np.isfinite(scores)):
                raise ValueError("the model returned scores of the wrong shape or non-finite values")
            decisions = g3_test.decide(scores)
            out = stage.output_dir / "predictions" / dataset / f"{job['family']}-seed-{job['seed']}.csv"
            predictions_sha256 = g3_test._write_predictions(out, panel, scores, decisions)
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(stage.plan_path, plan)
            raise
        job.update(status="completed", error=None, rows=len(panel["label"]),
                   mcc=float(matthews_corrcoef(panel["label"], decisions)), predictions_sha256=predictions_sha256,
                   release_sha256=stage.release_sha256, model_sha256=expected)  # fmt: skip
        write_json_atomic(stage.plan_path, plan)
        done += 1
    if all(job["status"] == "completed" for job in plan["jobs"]):
        write_json_atomic(stage.output_dir / "test_report.json", test_report(stage, plan))
    return plan


def _intervals(stage: G0TestStage, labels: list, groups: list, vectors: Mapping[str, list]) -> dict[str, Any]:
    xgboost = sorted(k for k in vectors if k.startswith("xgboost:"))
    return group_bootstrap_mcc_intervals(
        labels, groups, vectors, resamples=stage.uncertainty["bootstrap_resamples"],
        random_seed=stage.uncertainty["resampling_seed"], confidence_level=stage.uncertainty["confidence_level"],
        summaries={"xgboost:seed_median": xgboost} if len(xgboost) > 1 else None,
    )  # fmt: skip


def _families(intervals: Mapping[str, Any], vectors: Mapping[str, list]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for family in FAMILIES:
        seeds = sorted(int(k.split(":")[1]) for k in vectors if k.startswith(f"{family}:"))
        entry: dict[str, Any] = {"seeds": {str(s): intervals[f"{family}:{s}"] for s in seeds}}
        if f"{family}:seed_median" in intervals:
            entry["seed_median"] = intervals[f"{family}:seed_median"]
        result[family] = entry
    return result


def test_report(stage: G0TestStage, plan: Mapping[str, Any]) -> dict[str, Any]:
    """MCC per model, the XGBoost seed median, homology-group bootstrap intervals, and the rule (ii) sensitivity."""

    datasets, matched = {}, 0
    for dataset in stage.datasets:
        vectors, reference = {}, None
        for job in (j for j in plan["jobs"] if j["dataset"] == dataset):
            path = stage.output_dir / "predictions" / dataset / f"{job['family']}-seed-{job['seed']}.csv"
            if sha256_file(path) != job["predictions_sha256"]:
                raise ValueError(f"prediction file differs from the plan state: {path}")
            rows = g3_test._read_predictions(path)
            if reference is None:
                reference = rows
            elif (rows["record_id"], rows["label"]) != (reference["record_id"], reference["label"]):
                raise ValueError(f"prediction files of {dataset} do not share their rows")
            vectors[f"{job['family']}:{job['seed']}"] = rows["y_pred"]
        assert reference is not None
        keep = [r not in stage.rule_ii_removed for r in reference["record_id"]]
        removed = [y for y, k in zip(reference["label"], keep) if not k]
        counts = (sum(removed), len(removed) - sum(removed))
        if stage.rule_ii_removed and counts != stage.rule_ii_expected.get(dataset, (0, 0)):
            raise ValueError(f"rule (ii) removes {counts} (positives, negatives) of {dataset}, "
                             f"the audit says {stage.rule_ii_expected.get(dataset, (0, 0))}")  # fmt: skip
        matched += len(removed)
        rule_ii: dict[str, Any] = {"removed_rows": len(removed), "removed_positives": counts[0],
                                   "removed_negatives": counts[1]}  # fmt: skip
        if removed:
            subset = lambda values: [v for v, k in zip(values, keep) if k]  # noqa: E731
            sub = {k: subset(v) for k, v in vectors.items()}
            rule_ii["families"] = _families(_intervals(stage, subset(reference["label"]), subset(reference["group"]), sub), sub)
        else:
            rule_ii["unchanged"] = True
        datasets[dataset] = {
            "analysis_scope": stage.scopes.get(dataset),
            "rows": len(reference["label"]),
            "positives": sum(reference["label"]),
            "groups": len(set(reference["group"])),
            "families": _families(_intervals(stage, reference["label"], reference["group"], vectors), vectors),
            "rule_ii": rule_ii,
        }
    if stage.rule_ii_removed and matched != len(stage.rule_ii_removed):
        raise ValueError(f"rule (ii) matched {matched} test rows, the list holds {len(stage.rule_ii_removed)}")
    return {
        "contract_sha256": stage.contract_sha256,
        "release_sha256": stage.release_sha256,
        "final_plan_sha256": plan["final_plan_sha256"],
        "uncertainty": dict(stage.uncertainty, bootstrap_unit="homology_group"),
        "strategy": "A only (the G0 contract)",
        "selection_use": "forbidden; nothing here changes a lock or a threshold",
        "datasets": datasets,
    }
