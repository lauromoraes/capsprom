"""Stages of the substitution sensitivity (E11, configs/substitution_sensitivity_v2.yaml) on stored checkpoints.

Each model is read through the stage of its own approved test release, which pins its contract,
final-fit plan, checkpoints and test panels; nothing is retrained. Stage 1a scores the inner
validation folds and fixes the repetition count; stage 1b scores the test promoters of the final
models. Resumable: one result file per job, the plan state rewritten atomically after each job.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from . import substitution as sub
from .data.loading import sha256_file
from .recon_global import check_release
from .state import write_json_atomic

CONTRACT = Path("configs/substitution_sensitivity_v2.yaml")
GATES = {"1a": "stage_1a_enabled", "1b": "stage_1b_enabled"}
WIDTH = 81


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass
class Source:
    """One model on one set of datasets: its test stage (pins and checkpoints) and its predictor."""

    stage: Any  # g3_test.TestStage or g1_test.G1TestStage
    predict: Any  # g3_test.Predict
    datasets: tuple[str, ...]

    def scorer(self, path: Path, dataset: str, seed: int) -> sub.Scorer:
        config = self.stage.locks[dataset]["config"] if self.stage.locks else {}

        def score(sequences: Sequence[str]) -> np.ndarray:
            # shortcut: the predictor reloads the checkpoint on every call; cache it if CPU time is short
            out = self.predict(path, config, seed, list(sequences))
            return np.asarray(out[0] if isinstance(out, tuple) else out, dtype=float)

        return score

    def decisions(self, path: Path, dataset: str, seed: int, sequences: Sequence[str]) -> np.ndarray:
        config = self.stage.locks[dataset]["config"] if self.stage.locks else {}
        out = self.predict(path, config, seed, list(sequences))
        return np.asarray(out[1], dtype=int) if isinstance(out, tuple) else (np.asarray(out) > 0.5).astype(int)

    def fold_mcc(self, dataset: str, seed: int, fold: int) -> float:
        for job in self.stage.final_plan["jobs"]:
            if (job.get("dataset", job.get("dataset_id")), job["seed"], job.get("fold")) == (dataset, seed, fold) \
                    and job["stage"] == "inner_fold":
                return float(job["best_validation_mcc"])
        raise ValueError(f"no inner-fold record for {dataset} seed {seed} fold {fold}")


def load_sources(root: Path, scope: Mapping[str, Any], device: str) -> dict[str, list[Source]]:
    """model -> sources, from the test releases the E11 release pins (each checked by its own loader)."""

    from . import g1_test, g3_final, g3_test

    out: dict[str, list[Source]] = {}
    for model, entries in scope["models"].items():
        for entry in entries:
            release = root / entry["test_release"]
            if sha256_file(release) != entry["test_release_sha256"]:
                raise ValueError(f"the {model} test release differs from the pin: {release}")
            contract = root / entry["contract"]
            if entry["kind"] == "g3":
                stage = g3_final.load_final_stage(contract, root)
                test = g3_test.load_test_stage(stage, root, release)
                predict = g3_test.checkpoint_predictor(g3_test.training_settings(stage, device), device=device,
                                                       adjust=g3_final.training_adjust(stage.contract))  # fmt: skip
            elif entry["kind"] == "g1":
                test = g1_test.load_g1_test_stage(contract, root, release, root / entry["output_dir"])
                predict = g1_test.cnnprom_predictor(_load(contract), device=device)
            else:
                raise ValueError(f"unknown model kind {entry['kind']}")
            datasets = tuple(entry.get("datasets") or test.datasets)
            out.setdefault(model, []).append(Source(test, predict, datasets))
    return out


def source_for(sources: Sequence[Source], dataset: str) -> Source:
    owners = [s for s in sources if dataset in s.datasets]
    if len(owners) != 1:
        raise ValueError(f"{dataset} must belong to exactly one source")
    return owners[0]


def fold_rows(root: Path, training_contract: Mapping[str, Any], dataset: str, fold: int
              ) -> tuple[list[str], list[int], list[str]]:
    """Validation sequences and labels of one inner fold, and the whole training partition."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset
    from .recon_global import materialized_files

    files = materialized_files(training_contract, root, dataset)
    train_path = root / files["train_path"]
    assignments = _read_fold_assignments(root / files["fold_manifest"])
    config = DataConfig(train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
                        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
                        max_test_samples=None, random_seed=0)  # fmt: skip
    split = read_dataset(train_path, config, max_samples=None)  # the reader the inner fits used (ReconFit)
    valid = [assignments[r] == fold for r in split.row_ids]
    return ([x for x, v in zip(split.sequences, valid) if v], [int(y) for y, v in zip(split.labels, valid) if v],
            list(split.sequences))


@dataclass
class Run:
    root: Path
    release_sha256: str
    scope: Mapping[str, Any]
    contract: Mapping[str, Any]
    sources: Mapping[str, list[Source]]
    output_dir: Path
    shard: tuple[int, int] = (0, 1)  # (index, count): this process runs every count-th job from index
    contract_sha256: str = ""

    @property
    def plan_path(self) -> Path:
        index, count = self.shard
        return self.output_dir / ("plan_state.json" if count == 1 else f"plan_state_shard-{index}-of-{count}.json")


def open_stage(root: Path, release: Path, stage_id: str, device: str, shard: tuple[int, int] = (0, 1)) -> Run:
    contract_path = root / CONTRACT
    contract = _load(contract_path)
    contract_sha256 = sha256_file(contract_path)
    release_sha256 = check_release(release, "contract_sha256", contract_sha256, GATES[stage_id])
    scope = _load(release)["scope"]
    if scope["stage"] != stage_id:
        raise ValueError("the release names another stage")
    if not 0 <= shard[0] < shard[1]:
        raise ValueError("shard index out of range")
    return Run(root, release_sha256, scope, contract, load_sources(root, scope, device),
               root / scope["output"], shard, contract_sha256)  # fmt: skip


def plan_jobs(run: Run) -> list[dict[str, Any]]:
    seeds = [int(s) for s in run.scope["seeds"]]
    datasets = list(run.scope["datasets"])
    folds = list(range(5)) if run.scope["stage"] == "1a" else ["final"]
    index, count = run.shard
    return [{"model": m, "dataset": d, "seed": s, "fold": f, "status": "pending", "attempts": 0, "error": None}
            for m in run.scope["models"] for d in datasets for s in seeds for f in folds][index::count]  # fmt: skip


def load_or_create_plan(run: Run) -> dict[str, Any]:
    if run.plan_path.exists():
        plan = json.loads(run.plan_path.read_text(encoding="utf-8"))
        if plan["release_sha256"] != run.release_sha256:
            raise ValueError("the plan state belongs to another release")
        return plan
    plan = {"schema_version": 1, "release_sha256": run.release_sha256, "stage": run.scope["stage"], "shard": list(run.shard),
            "test_partitions_read": False, "jobs": plan_jobs(run)}  # fmt: skip
    write_json_atomic(run.plan_path, plan)
    return plan


def _checkpoint(source: Source, dataset: str, seed: int, fold: Any) -> Path:
    paths = source.stage.checkpoints(dataset, seed, "A" if fold == "final" else "C")
    path, expected = paths[0] if fold == "final" else paths[int(fold)]
    if sha256_file(path) != expected:
        raise ValueError(f"checkpoint differs from its pinned hash: {path}")
    return path


def run_job(run: Run, job: Mapping[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    """Score one job; return its summary. The unperturbed pass is checked before any perturbation."""

    from . import g3_test
    from sklearn.metrics import matthews_corrcoef

    model, dataset, seed, fold = job["model"], job["dataset"], job["seed"], job["fold"]
    source = source_for(run.sources[model], dataset)
    path = _checkpoint(source, dataset, seed, fold)
    score = source.scorer(path, dataset, seed)
    training_contract = _load(run.root / run.contract["data"]["training_contract"])
    _, _, training = fold_rows(run.root, training_contract, dataset, 0)
    probabilities = sub.composition(training)
    if fold == "final":
        panel = g3_test.read_panel(*source.stage.panels[dataset])
        plan["test_partitions_read"] = True
        sequences, labels = panel["sequence"], panel["label"]
        stored = _stored_scores(source, dataset, seed)
        got = score(sequences)
        if np.max(np.abs(got - stored)) > float(run.scope["unperturbed_tolerance"]):
            raise ValueError(f"the unperturbed pass differs from the stored test scores by {np.max(np.abs(got - stored))}")
        unperturbed = {"max_score_difference": float(np.max(np.abs(got - stored)))}
    else:
        sequences, labels, _ = fold_rows(run.root, training_contract, dataset, int(fold))
        mcc = float(matthews_corrcoef(labels, source.decisions(path, dataset, seed, sequences)))
        difference = mcc - source.fold_mcc(dataset, seed, int(fold))
        if abs(difference) > float(run.scope["unperturbed_mcc_tolerance"]):
            raise ValueError(f"the unperturbed fold MCC {mcc} differs from the recorded one by {difference}")
        unperturbed = {"fold_mcc_difference": difference}
    promoters = [s for s, y in zip(sequences, labels) if y == 1]
    length = int(run.scope["window_length"])
    profile = sub.window_profile(promoters, score, length=length, repetitions=int(run.scope["repetitions"]),
                                 probabilities=probabilities, key=(dataset, model, seed, fold))  # fmt: skip
    out_dir = run.output_dir / "jobs" / model / dataset / f"seed-{seed}-{fold}"
    out_dir.mkdir(parents=True, exist_ok=True)
    arrays = {**profile, "probabilities": probabilities}
    drop = sub.relative_drop(profile).mean(axis=1)
    from .recon_global import config_key

    config = source.stage.locks[dataset]["config"] if source.stage.locks else None
    summary = {"promoters": len(promoters), "unperturbed": unperturbed,
               "model_contract_sha256": source.stage.contract_sha256, "checkpoint_sha256": sha256_file(path),
               "config_key": None if config is None else config_key(config),
               "training_composition": [float(p) for p in probabilities], "max_monte_carlo_se": float(sub.monte_carlo_se(profile).max()),
               "regional": sub.regional_summary(drop, run.contract["perturbation"]["arrangement"]["elements"], length=length,
                                                width=WIDTH, tss_index=int(run.contract["data"]["tss_index"])),
               "flags": sub.flags(drop, length=length)}  # fmt: skip
    if run.scope.get("mutagenesis"):
        effects = sub.mutagenesis(promoters, score)
        arrays["mutagenesis_mean"], arrays["mutagenesis_max"] = sub.mutagenesis_summary(effects).values()
    np.savez_compressed(out_dir / "profile.npz", **arrays)
    summary["profile_sha256"] = sha256_file(out_dir / "profile.npz")
    return summary


def _stored_scores(source: Source, dataset: str, seed: int) -> np.ndarray:
    path = source.stage.output_dir / "predictions" / dataset / f"seed-{seed}-A.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return np.array([float(row["y_score"]) for row in csv.DictReader(handle)])


def _log_mlflow(run: Run, job: Mapping[str, Any]) -> str | None:
    """One MLflow run per job in this shard's own store (no SQLite shared between processes)."""

    if not run.scope.get("tracking", True):
        return None
    from mlflow import MlflowClient

    from .canonical_neural import _get_or_create_experiment, _get_or_create_mlflow_run

    index, count = run.shard
    client = MlflowClient(f"sqlite:///{(run.output_dir / f'mlflow_shard-{index}-of-{count}.db').as_posix()}")
    experiment_id = _get_or_create_experiment(client, f"substitution-sensitivity-v2-{run.scope['stage']}", None)
    key = f"{job['model']}/{job['dataset']}/seed-{job['seed']}/{job['fold']}"
    summary = job["summary"]
    run_id = _get_or_create_mlflow_run(
        client, experiment_id, run_name=key, identity_tag="capsprom.fit_key", identity_value=key,
        extra_tags={"capsprom.run_role": "substitution_sensitivity", "capsprom.release_sha256": run.release_sha256,
                    "capsprom.e11_contract_sha256": run.contract_sha256,
                    "capsprom.model_contract_sha256": summary["model_contract_sha256"]},
    )  # fmt: skip
    logged = client.get_run(run_id).data.params
    params = {"model": job["model"], "dataset": job["dataset"], "seed": job["seed"], "fold": job["fold"],
              "checkpoint_sha256": summary["checkpoint_sha256"], "profile_sha256": summary["profile_sha256"],
              "repetitions": run.scope["repetitions"], "window_length": run.scope["window_length"]}  # fmt: skip
    for name, value in params.items():
        if name not in logged:
            client.log_param(run_id, name, value)
    for name, value in summary["regional"].items():
        client.log_metric(run_id, f"relative_drop_{name}", value)
    client.log_metric(run_id, "max_monte_carlo_se", summary["max_monte_carlo_se"])
    client.set_terminated(run_id, status="FINISHED")
    return run_id


def run_stage(run: Run, *, max_jobs: int | None = None) -> dict[str, Any]:
    plan = load_or_create_plan(run)
    done = 0
    for job in plan["jobs"]:
        if job["status"] == "completed":
            continue
        if max_jobs is not None and done >= max_jobs:
            break
        job["attempts"] += 1
        write_json_atomic(run.plan_path, plan)
        try:
            job["summary"] = run_job(run, job, plan)
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(run.plan_path, plan)
            raise
        job["run_id"] = _log_mlflow(run, job)
        job.update(status="completed", error=None)
        write_json_atomic(run.plan_path, plan)
        done += 1
    return plan


def repetition_readout(output_dir: Path, plans: Sequence[Mapping[str, Any]], candidates: Sequence[int],
                       limit: float) -> dict[str, Any]:
    """Stage 1a readout from the first R repetitions of each job (the seed key makes them the R-repetition run).

    Pooled (the rule): per dataset and seed, the relative drop averaged over its inner folds and the
    three models at each start and repetition, then its Monte Carlo SE; the largest over starts,
    datasets and seeds must be within the limit. Per job (diagnostic only): the same per job.
    """

    groups: dict[tuple[str, int], list[np.ndarray]] = {}
    jobs = [job for plan in plans for job in plan["jobs"]]
    if any(job["status"] != "completed" for job in jobs):
        raise ValueError("stage 1a is not complete")
    for job in jobs:
        arrays = np.load(output_dir / "jobs" / job["model"] / job["dataset"] / f"seed-{job['seed']}-{job['fold']}" / "profile.npz")
        groups.setdefault((job["dataset"], job["seed"]), []).append(sub.relative_drop(arrays))
    out = {"limit": limit, "candidates": {}}
    for r in sorted(candidates):
        se = lambda drops: drops[:, :r].std(axis=1, ddof=1) / np.sqrt(r)  # noqa: E731
        pooled = max(float(se(np.mean(g, axis=0)).max()) for g in groups.values())
        per_job = max(float(se(d).max()) for g in groups.values() for d in g)
        out["candidates"][r] = {"pooled_max_se": pooled, "per_job_max_se": per_job}
    out["chosen"] = next((r for r in sorted(candidates) if out["candidates"][r]["pooled_max_se"] <= limit), None)
    return out


def descriptive_readout(output_dir: Path, plans: Sequence[Mapping[str, Any]], clusters: Mapping[str, str],
                        primary: Sequence[str], comparisons: Sequence[str], uncertainty: Mapping[str, Any], *,
                        length: int, regions: Mapping[str, Sequence[int]], tss_index: int) -> dict[str, Any]:  # fmt: skip
    """Stage 1b reading of the contract (`reading`): descriptive, no p-value.

    Regional summaries: per primary dataset the median over seeds, then the median over the datasets
    of each dependency cluster, with a percentile bootstrap over clusters; each model alone and each
    `a - b` comparison, whose dataset value is the median of the per-seed differences (the pairing
    of configs/confirmatory_contrasts_v2.yaml, whose seed and resample count this uses). Sensitivity
    datasets are reported apart, per dataset. Profiles: per model and dataset the seed median and
    range at each window start, the peak and the regions its window overlaps.
    """

    from .statistical_comparison import (PairedSeedMcc, aggregate_dependency_clusters, aggregate_paired_seed_mcc,
                                         cluster_median_bootstrap_interval)  # fmt: skip

    jobs = [job for plan in plans for job in plan["jobs"]]
    if any(job["status"] != "completed" for job in jobs):
        raise ValueError("stage 1b is not complete")
    regional: dict[str, dict[str, dict[int, Mapping[str, float]]]] = {}
    drops: dict[str, dict[str, dict[int, np.ndarray]]] = {}
    for job in jobs:
        model, dataset, seed = job["model"], job["dataset"], int(job["seed"])
        regional.setdefault(model, {}).setdefault(dataset, {})[seed] = job["summary"]["regional"]
        arrays = np.load(output_dir / "jobs" / model / dataset / f"seed-{seed}-{job['fold']}" / "profile.npz")
        drops.setdefault(model, {}).setdefault(dataset, {})[seed] = sub.relative_drop(arrays).mean(axis=1)
    names = [*regions, "all_regions"]

    def over_clusters(a: str, b: str | None) -> dict[str, Any]:
        out = {}
        for name in names:
            effects = []
            for dataset in sorted(regional[a]):
                seeds = sorted(regional[a][dataset])
                if b is not None and sorted(regional[b][dataset]) != seeds:
                    raise ValueError(f"{a} and {b} differ in seeds on {dataset}")
                effects += aggregate_paired_seed_mcc(
                    [PairedSeedMcc(dataset, clusters[dataset], s, regional[a][dataset][s][name],
                                   0.0 if b is None else regional[b][dataset][s][name]) for s in seeds], seeds)  # fmt: skip
            missing = sorted(set(primary) - {e.dataset_id for e in effects})
            if missing:
                raise ValueError(f"{a} lacks primary datasets: {missing}")
            cluster_effects = aggregate_dependency_clusters([e for e in effects if e.dataset_id in primary])
            values = [c.median_effect for c in cluster_effects]
            out[name] = {
                **cluster_median_bootstrap_interval(cluster_effects, confidence=float(uncertainty["confidence"]),
                                                    resamples=int(uncertainty["resamples"]), seed=int(uncertainty["seed"])),
                "positive": sum(v > 0 for v in values), "ties": sum(v == 0 for v in values),
                "negative": sum(v < 0 for v in values),
                "clusters": {c.dependency_cluster_id: c.median_effect for c in cluster_effects},
                "primary_datasets": {e.dataset_id: e.median_effect for e in effects if e.dataset_id in primary},
                "sensitivity_datasets": {e.dataset_id: e.median_effect for e in effects if e.dataset_id not in primary},
            }  # fmt: skip
        return out

    starts = {name: sub.region_starts(region, length=length, width=WIDTH, tss_index=tss_index)
              for name, region in regions.items()}  # fmt: skip
    profiles: dict[str, Any] = {}
    for model, datasets in drops.items():
        for dataset, by_seed in datasets.items():
            stack = np.stack([by_seed[s] for s in sorted(by_seed)])
            median = np.median(stack, axis=0)
            peak = int(np.argmax(median))
            profiles.setdefault(model, {})[dataset] = {
                "median": median.tolist(), "min": stack.min(axis=0).tolist(), "max": stack.max(axis=0).tolist(),
                # window of the peak in the TSS-relative coordinates of the contract's elements
                "peak": {"start": peak, "window": [peak - tss_index, peak + length - 1 - tss_index],
                         "height": float(median[peak]), "regions": [n for n, s in starts.items() if peak in s],
                         "start_by_seed": {s: int(np.argmax(by_seed[s])) for s in sorted(by_seed)}},
            }  # fmt: skip
    return {
        "inference": "descriptive (M-16); no p-value, no Holm family", "selection_use": "none",
        "metric": "relative_mean_score_drop_on_promoters", "window_length": length,
        "models": {model: over_clusters(model, None) for model in regional},
        "comparisons": {c: over_clusters(*c.split(" - ")) for c in comparisons},
        "profiles": profiles,
        "flagged_jobs": [{"model": j["model"], "dataset": j["dataset"], "seed": j["seed"],
                          "flags": [k for k, v in j["summary"]["flags"].items() if v]}
                         for j in jobs if any(j["summary"]["flags"].values())],
    }  # fmt: skip
