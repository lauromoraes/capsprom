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

    @property
    def plan_path(self) -> Path:
        return self.output_dir / "plan_state.json"


def open_stage(root: Path, release: Path, stage_id: str, device: str) -> Run:
    contract_path = root / CONTRACT
    contract = _load(contract_path)
    release_sha256 = check_release(release, "contract_sha256", sha256_file(contract_path), GATES[stage_id])
    scope = _load(release)["scope"]
    if scope["stage"] != stage_id:
        raise ValueError("the release names another stage")
    return Run(root, release_sha256, scope, contract, load_sources(root, scope, device),
               root / scope["output"])  # fmt: skip


def plan_jobs(run: Run) -> list[dict[str, Any]]:
    seeds = [int(s) for s in run.scope["seeds"]]
    datasets = list(run.scope["datasets"])
    folds = list(range(5)) if run.scope["stage"] == "1a" else ["final"]
    return [{"model": m, "dataset": d, "seed": s, "fold": f, "status": "pending", "attempts": 0, "error": None}
            for m in run.scope["models"] for d in datasets for s in seeds for f in folds]  # fmt: skip


def load_or_create_plan(run: Run) -> dict[str, Any]:
    if run.plan_path.exists():
        plan = json.loads(run.plan_path.read_text(encoding="utf-8"))
        if plan["release_sha256"] != run.release_sha256:
            raise ValueError("the plan state belongs to another release")
        return plan
    plan = {"schema_version": 1, "release_sha256": run.release_sha256, "stage": run.scope["stage"],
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
    else:
        sequences, labels, _ = fold_rows(run.root, training_contract, dataset, int(fold))
        mcc = float(matthews_corrcoef(labels, source.decisions(path, dataset, seed, sequences)))
        if abs(mcc - source.fold_mcc(dataset, seed, int(fold))) > float(run.scope["unperturbed_mcc_tolerance"]):
            raise ValueError(f"the unperturbed fold MCC {mcc} differs from the recorded one")
    promoters = [s for s, y in zip(sequences, labels) if y == 1]
    length = int(run.scope["window_length"])
    profile = sub.window_profile(promoters, score, length=length, repetitions=int(run.scope["repetitions"]),
                                 probabilities=probabilities, key=(dataset, model, seed, fold))  # fmt: skip
    out_dir = run.output_dir / "jobs" / model / dataset / f"seed-{seed}-{fold}"
    out_dir.mkdir(parents=True, exist_ok=True)
    arrays = {**profile, "probabilities": probabilities}
    drop = sub.relative_drop(profile).mean(axis=1)
    summary = {"promoters": len(promoters), "max_monte_carlo_se": float(sub.monte_carlo_se(profile).max()),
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
        job.update(status="completed", error=None)
        write_json_atomic(run.plan_path, plan)
        done += 1
    return plan


def repetition_readout(plan: Mapping[str, Any], repetitions: int, limit: float) -> dict[str, Any]:
    """Stage 1a readout: the largest Monte Carlo SE over every job; R holds if it is within the limit."""

    worst = max(job["summary"]["max_monte_carlo_se"] for job in plan["jobs"])
    return {"repetitions": repetitions, "max_monte_carlo_se": worst, "limit": limit, "passes": worst <= limit}
