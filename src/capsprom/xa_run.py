"""Stages of the explainability readings XA1, XA2 and XA3 on stored checkpoints (no retraining).

Contracts: configs/capsule_internals_xa1_v1.yaml (stage xa1), configs/corrected_attribution_xa2_v1.yaml
(stages xa2-calibration and xa2-test) and configs/class_capsule_representation_xa3_v1.yaml (stage
xa3-test, the per-record representation of the final models on test panels). Each model is read through the loader of its own authorized
test release, as capsprom.substitution_run does for E11, and every checkpoint is checked by hash.
A release must open its stage's gate alone. Resumable: one result directory per job, the plan
state rewritten atomically after each job. Arrays per sequence go under `host_only/` and are not
returned to the workstation.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from . import substitution as sub
from . import substitution_run as sr
from . import xa1_internals as x1
from . import xa2_attribution as x2
from .data.loading import sha256_file
from .recon_global import check_release
from .state import write_json_atomic

STAGES = {
    "xa1": (Path("configs/capsule_internals_xa1_v1.yaml"), "inner_reading_enabled"),
    "xa2-calibration": (Path("configs/corrected_attribution_xa2_v1.yaml"), "calibration_enabled"),
    "xa2-test": (Path("configs/corrected_attribution_xa2_v1.yaml"), "test_maps_enabled"),
    "xa3-test": (Path("configs/class_capsule_representation_xa3_v1.yaml"), "test_extraction_enabled"),
}
STEP_CANDIDATES = (32, 64, 128)
SANITY = {"seed": 13, "fold": 0, "promoters": 500}
BATCH = 256


def open_stage(root: Path, release: Path, stage_id: str, device: str, shard: tuple[int, int] = (0, 1)) -> sr.Run:
    contract_path, gate = STAGES[stage_id]
    contract_sha256 = sha256_file(root / contract_path)
    release_sha256 = check_release(release, "contract_sha256", contract_sha256, gate)
    scope = sr._load(release)["scope"]
    if scope["stage"] != stage_id:
        raise ValueError("the release names another stage")
    if not 0 <= shard[0] < shard[1]:
        raise ValueError("shard index out of range")
    return sr.Run(root, release_sha256, scope, sr._load(root / contract_path), sr.load_sources(root, scope, device),
                  root / scope["output"], shard, contract_sha256)  # fmt: skip


def plan_jobs(run: sr.Run) -> list[dict[str, Any]]:
    folds: list[Any] = ["final"] if run.scope["stage"].endswith("-test") else list(range(5))
    index, count = run.shard
    return [{"model": m, "dataset": d, "seed": int(s), "fold": f, "status": "pending", "attempts": 0, "error": None}
            for m in run.scope["models"] for d in run.scope["datasets"] for s in run.scope["seeds"] for f in folds
            ][index::count]  # fmt: skip


def load_or_create_plan(run: sr.Run) -> dict[str, Any]:
    if run.plan_path.exists():
        plan = json.loads(run.plan_path.read_text(encoding="utf-8"))
        if plan["release_sha256"] != run.release_sha256:
            raise ValueError("the plan state belongs to another release")
        return plan
    plan = {"schema_version": 1, "release_sha256": run.release_sha256, "stage": run.scope["stage"],
            "shard": list(run.shard), "test_partitions_read": False, "jobs": plan_jobs(run)}  # fmt: skip
    write_json_atomic(run.plan_path, plan)
    return plan


def entry_for(run: sr.Run, model: str, dataset: str) -> Mapping[str, Any]:
    """The scope entry of the source that owns this dataset (load_sources keeps the entry order and
    takes each entry's datasets from its own test stage when the scope lists none)."""

    source = sr.source_for(run.sources[model], dataset)
    index = next(i for i, s in enumerate(run.sources[model]) if s is source)
    return run.scope["models"][model][index]


def model_settings(run: sr.Run, model: str, dataset: str, seed: int, path: Path, device: str) -> Any:
    """The engine config each checkpoint was trained with, rebuilt as the E11 predictors rebuild it."""

    from . import g3_final, g3_test
    from .canonical_neural import _canonical_training_config
    from .recon_global import model_contract

    entry = entry_for(run, model, dataset)
    if entry["kind"] == "g3":
        stage = g3_final.load_final_stage(run.root / entry["contract"], run.root)
        lock = sr.source_for(run.sources[model], dataset).stage.locks[dataset]["config"]
        settings = _canonical_training_config(model_contract("capsprom", lock, g3_test.training_settings(stage, device)),
                                              seed, path.parent)  # fmt: skip
        adjust = g3_final.training_adjust(stage.contract)
        settings = adjust(settings) if adjust is not None else settings
    else:
        settings = _canonical_training_config(sr._load(run.root / entry["contract"]), seed, path.parent)
    return replace(settings, device=device)


def build(settings: Any) -> Any:
    from .neural_training import build_neural_model

    return build_neural_model(settings).eval()


def load_net(settings: Any, path: Path) -> Any:
    import torch

    net = build(settings)
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=False)["model_state"])
    return net.eval()


def split(run: sr.Run, dataset: str) -> tuple[list[str], list[int], list[str], dict[str, int]]:
    """Training-partition sequences, labels and row ids, and the inner fold of each row id."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset
    from .recon_global import materialized_files

    training = sr._load(run.root / run.contract["data"]["training_contract"])
    files = materialized_files(training, run.root, dataset)
    train_path = run.root / files["train_path"]
    config = DataConfig(train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
                        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
                        max_test_samples=None, random_seed=0)  # fmt: skip
    rows = read_dataset(train_path, config, max_samples=None)  # the reader the inner fits used, as E11
    return (list(rows.sequences), [int(y) for y in rows.labels], list(rows.row_ids),
            _read_fold_assignments(run.root / files["fold_manifest"]))  # fmt: skip


def _encode(sequences: Sequence[str]) -> Any:
    from .neural_training import encode_one_hot

    return encode_one_hot(list(sequences), x1.WIDTH)


def _check_fold(run: sr.Run, source: sr.Source, path: Path, dataset: str, seed: int, fold: int,
                validation: Sequence[str], labels: Sequence[int]) -> dict[str, float]:  # fmt: skip
    from sklearn.metrics import matthews_corrcoef

    mcc = float(matthews_corrcoef(labels, source.decisions(path, dataset, seed, validation)))
    difference = mcc - source.fold_mcc(dataset, seed, fold)
    if abs(difference) > float(run.scope["unperturbed_mcc_tolerance"]):
        raise ValueError(f"the unperturbed fold MCC {mcc} differs from the recorded one by {difference}")
    return {"fold_mcc_difference": difference}


def _job_dir(run: sr.Run, job: Mapping[str, Any], host_only: bool = False) -> Path:
    base = run.output_dir / ("host_only" if host_only else "jobs")
    out = base / job["model"] / job["dataset"] / f"seed-{job['seed']}-{job['fold']}"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _save(path: Path, **arrays: Any) -> str:
    np.savez_compressed(path, **arrays)
    return sha256_file(path)


def _maps(net: Any, sequences: Sequence[str], settings: Any) -> dict[str, tuple[np.ndarray, tuple[int, int, int]]]:
    parts: dict[str, list[np.ndarray]] = {}
    fields: dict[str, tuple[int, int, int]] = {}
    for start in range(0, len(sequences), BATCH):
        for pair, (array, rf) in x1.unit_maps(net, _encode(sequences[start:start + BATCH]), settings).items():
            parts.setdefault(pair, []).append(array)
            fields[pair] = rf
    return {pair: (np.concatenate(arrays), fields[pair]) for pair, arrays in parts.items()}


def _discovery_inputs(discovery: Sequence[tuple[str, str]], dataset: str, seed: int, fold: int) -> tuple[list[str], list[str]]:
    """The fold-training promoters and their C2 (dinucleotide-shuffled) copies."""

    shuffled = [x1.dinucleotide_shuffle(s, np.random.default_rng(x1.derived_seed((dataset, seed, fold, r, "xa1-c2"))))
                for s, r in discovery]  # fmt: skip
    return [s for s, _ in discovery], shuffled


def run_xa1(run: sr.Run, job: Mapping[str, Any], device: str) -> dict[str, Any]:
    """Pairs S and P of one fold checkpoint under the real, C1 and C2 conditions."""

    import torch

    model, dataset, seed, fold = job["model"], job["dataset"], job["seed"], int(job["fold"])
    source = sr.source_for(run.sources[model], dataset)
    path = sr._checkpoint(source, dataset, seed, fold)
    sequences, labels, row_ids, folds = split(run, dataset)
    validation = [(s, y) for s, r, y in zip(sequences, row_ids, labels) if folds[r] == fold]
    unperturbed = _check_fold(run, source, path, dataset, seed, fold, [s for s, _ in validation], [y for _, y in validation])
    discovery = [(s, r) for s, r, y in zip(sequences, row_ids, labels) if folds[r] != fold and y == 1]
    real, shuffled = _discovery_inputs(discovery, dataset, seed, fold)
    settings = model_settings(run, model, dataset, seed, path, device)
    trained = load_net(settings, path)
    torch.manual_seed(x1.derived_seed((dataset, model, seed, fold, "xa1-c1")))
    randomized = build(settings)  # units depend only on the stem and primary layers, all fresh here
    maps = {"real": _maps(trained, real, settings), "c2_input": _maps(trained, shuffled, settings),
            "c1_real": _maps(randomized, real, settings), "c1_c2_input": _maps(randomized, shuffled, settings)}  # fmt: skip
    discovery_cfg = run.contract["discovery"]
    cap, pseudocount = int(discovery_cfg["maximum_windows_per_unit"]), float(discovery_cfg["pseudocount"])
    out_dir, host_dir = _job_dir(run, job), _job_dir(run, job, host_only=True)
    hashes, windows = {}, {}
    for condition, (seq, response_key, threshold_key) in {
        "real": (real, "real", "c2_input"), "c1": (real, "c1_real", "c1_c2_input"), "c2": (shuffled, "c2_input", "c2_input"),
    }.items():  # fmt: skip
        arrays, candidates = {}, {}
        for pair in ("s", "p"):
            response, rf = maps[response_key][pair]
            best, starts = x1.max_windows(response, rf)
            threshold = x1.thresholds(x1.max_windows(*maps[threshold_key][pair])[0])
            for name, value in x1.unit_matrices(seq, best, starts, threshold, rf[0], cap=cap, pseudocount=pseudocount).items():
                arrays[f"{pair}_{name}"] = value
            arrays[f"{pair}_threshold"], arrays[f"{pair}_receptive_field"] = threshold, np.array(rf)
            candidates[f"{pair}_response"], candidates[f"{pair}_start"] = best, starts
            windows[f"{condition}_{pair}"] = int(arrays[f"{pair}_windows"].sum())
        hashes[condition] = _save(out_dir / f"{condition}.npz", **arrays)
        _save(host_dir / f"{condition}_candidates.npz", row_id=np.array([r for _, r in discovery]), **candidates)
    return {"discovery_promoters": len(real), "unperturbed": unperturbed, "checkpoint_sha256": sha256_file(path),
            "model_contract_sha256": source.stage.contract_sha256, "npz_sha256": hashes, "windows": windows}  # fmt: skip


def recompute_xa1(run: sr.Run, job: Mapping[str, Any]) -> dict[str, Any]:
    """The matrices of one fold checkpoint from the responses an earlier XA1 release stored, without
    running the model. Every unit with a positive threshold must keep its matrices."""

    source_dir = run.root / run.scope["recompute_from"]
    plans = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(source_dir.glob("plan_state*.json"))]
    if any(p["release_sha256"] != run.scope["recompute_release_sha256"] for p in plans):
        raise ValueError("the stored responses belong to another release")
    keys = ("model", "dataset", "seed", "fold")
    [source] = [j for j in _completed(plans) if all(j[k] == job[k] for k in keys)]
    tail = Path(job["model"]) / job["dataset"] / f"seed-{job['seed']}-{job['fold']}"
    sequences, labels, row_ids, folds = split(run, job["dataset"])
    discovery = [(s, r) for s, r, y in zip(sequences, row_ids, labels) if folds[r] != int(job["fold"]) and y == 1]
    real, shuffled = _discovery_inputs(discovery, job["dataset"], job["seed"], int(job["fold"]))
    cfg = run.contract["discovery"]
    cap, pseudocount = int(cfg["maximum_windows_per_unit"]), float(cfg["pseudocount"])
    hashes, windows = {}, {}
    for condition, seq in {"real": real, "c1": real, "c2": shuffled}.items():
        stored = source_dir / "jobs" / tail / f"{condition}.npz"
        if sha256_file(stored) != source["summary"]["npz_sha256"][condition]:
            raise ValueError(f"{stored} differs from its recorded hash")
        with np.load(stored) as z:
            old = dict(z)
        with np.load(source_dir / "host_only" / tail / f"{condition}_candidates.npz") as z:
            candidates = dict(z)
        if candidates["row_id"].tolist() != [r for _, r in discovery]:
            raise ValueError(f"{tail}: the stored responses cover other sequences")
        arrays = {}
        for pair in ("s", "p"):
            best, threshold, rf = candidates[f"{pair}_response"], old[f"{pair}_threshold"], old[f"{pair}_receptive_field"]
            new = x1.unit_matrices(seq, best, candidates[f"{pair}_start"], threshold, int(rf[0]), cap=cap, pseudocount=pseudocount)
            live = threshold > 0
            if any(not np.array_equal(v[live], old[f"{pair}_{k}"][live], equal_nan=True) for k, v in new.items()):
                raise ValueError(f"{tail} {condition} {pair}: an unaffected unit changed")
            arrays |= {f"{pair}_{k}": v for k, v in new.items()} | {f"{pair}_threshold": threshold, f"{pair}_receptive_field": rf}
            windows[f"{condition}_{pair}"] = int(new["windows"].sum())
        hashes[condition] = _save(_job_dir(run, job) / f"{condition}.npz", **arrays)
    kept = {k: source["summary"][k] for k in ("discovery_promoters", "unperturbed", "checkpoint_sha256", "model_contract_sha256")}
    return kept | {"npz_sha256": hashes, "windows": windows, "source_npz_sha256": source["summary"]["npz_sha256"]}


def _ig(net: Any, sequences: Sequence[str], baseline_row: Any, steps: int) -> tuple[np.ndarray, np.ndarray]:
    f = x2.score_function(net)
    attrs, errors = [], []
    for start in range(0, len(sequences), BATCH):
        x = _encode(sequences[start:start + BATCH])
        b = baseline_row.expand_as(x).clone()
        a, e = x2.integrated_gradients(f, x, b, steps)
        attrs.append(a)
        errors.append(e)
    return np.concatenate(attrs), np.concatenate(errors)


def _votes(net: Any, sequences: Sequence[str]) -> tuple[np.ndarray, np.ndarray]:
    rf = x2.primary_receptive_field(net)
    parts, biases = [], []
    for start in range(0, len(sequences), BATCH):
        per_capsule, bias = x2.vote_decomposition(net, _encode(sequences[start:start + BATCH]))
        parts.append(x2.per_base(per_capsule.sum(axis=1), rf))
        biases.append(bias)
    return np.concatenate(parts), np.concatenate(biases)


def _median_spearman(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.median([x2.spearman(u, v) for u, v in zip(a, b)]))


def run_xa2(run: sr.Run, job: Mapping[str, Any], plan: dict[str, Any], device: str) -> dict[str, Any]:
    import torch

    from . import g3_test
    from .models.capsprom import CapsProm

    model, dataset, seed, fold = job["model"], job["dataset"], job["seed"], job["fold"]
    source = sr.source_for(run.sources[model], dataset)
    path = sr._checkpoint(source, dataset, seed, fold)
    sequences, labels, row_ids, folds = split(run, dataset)
    composition = sub.composition(sequences)  # the whole training partition, as E11
    baseline = torch.as_tensor(np.asarray(composition, dtype=np.float32)).expand(1, x1.WIDTH, 4)
    settings = model_settings(run, model, dataset, seed, path, device)
    net = load_net(settings, path)
    out_dir, host_dir = _job_dir(run, job), _job_dir(run, job, host_only=True)
    summary: dict[str, Any] = {"checkpoint_sha256": sha256_file(path), "model_contract_sha256": source.stage.contract_sha256,
                               "training_composition": [float(p) for p in composition]}  # fmt: skip
    if fold == "final":
        panel = g3_test.read_panel(*source.stage.panels[dataset])
        plan["test_partitions_read"] = True
        stored = sr._stored_scores(source, dataset, seed)
        got = source.scorer(path, dataset, seed)(panel["sequence"])
        if np.max(np.abs(got - stored)) > float(run.scope["unperturbed_tolerance"]):
            raise ValueError(f"the unperturbed pass differs from the stored test scores by {np.max(np.abs(got - stored))}")
        summary["unperturbed"] = {"max_score_difference": float(np.max(np.abs(got - stored)))}
        promoters = [s for s, y in zip(panel["sequence"], panel["label"]) if y == 1]
        steps = int(run.scope["steps"])
        attr, error = _ig(net, promoters, baseline, steps)
        zero, zero_error = _ig(net, promoters, torch.zeros(1, x1.WIDTH, 4), steps)
        arrays = {"signed": attr.sum(axis=2).mean(axis=0), "absolute": np.abs(attr).sum(axis=2).mean(axis=0),
                  "zero_signed": zero.sum(axis=2).mean(axis=0), "zero_absolute": np.abs(zero).sum(axis=2).mean(axis=0)}  # fmt: skip
        host = {"attribution": attr, "zero_attribution": zero, "completeness": error, "zero_completeness": zero_error}
        if isinstance(net, CapsProm):
            votes, bias = _votes(net, promoters)
            arrays["votes"], arrays["vote_bias_mean"] = votes.mean(axis=0), np.array(bias.mean())
            host["votes"] = votes
        summary.update(promoters=len(promoters), steps=steps, median_completeness=float(np.median(error)),
                       median_zero_completeness=float(np.median(zero_error)))  # fmt: skip
    else:
        fold = int(fold)
        validation = [(s, y) for s, r, y in zip(sequences, row_ids, labels) if folds[r] == fold]
        summary["unperturbed"] = _check_fold(run, source, path, dataset, seed, fold, [s for s, _ in validation],
                                             [y for _, y in validation])  # fmt: skip
        promoters = [s for s, y in validation if y == 1]
        arrays, host = {}, {}
        for steps in STEP_CANDIDATES:
            _, arrays[f"completeness_{steps}"] = _ig(net, promoters, baseline, steps)
        summary["median_completeness"] = {s: float(np.median(arrays[f"completeness_{s}"])) for s in STEP_CANDIDATES}
        if (seed, fold) == (SANITY["seed"], SANITY["fold"]):
            arrays.update(_sanity(net, settings, promoters[:SANITY["promoters"]], baseline, (dataset, model)))
    summary["npz_sha256"] = _save(out_dir / "xa2.npz", **arrays)
    if host:
        _save(host_dir / "xa2_host.npz", **host)
    return summary


def representation(net: Any, one_hot: Any) -> np.ndarray:
    """The layer each model decides from, per record: the class capsules of G3 `[batch, 2, D]`
    (their lengths are the class scores), or the ReLU dense layer of a layered CNN `[batch, units]`."""

    import torch

    from .models.capsprom import CapsProm

    with torch.no_grad():
        if isinstance(net, CapsProm):
            return net(one_hot).capsules.cpu().numpy()
        features = net.features(one_hot.transpose(1, 2)).flatten(start_dim=1)
        return torch.relu(net.dense(features)).cpu().numpy()


def run_xa3(run: sr.Run, job: Mapping[str, Any], plan: dict[str, Any], device: str) -> dict[str, Any]:
    """The representation of every record of one test panel under one final model, after the
    unperturbed pass reproduced the stored test scores of the same records in the same order."""

    import csv

    from . import g3_test

    model, dataset, seed = job["model"], job["dataset"], job["seed"]
    source = sr.source_for(run.sources[model], dataset)
    path = sr._checkpoint(source, dataset, seed, "final")
    panel = g3_test.read_panel(*source.stage.panels[dataset])
    plan["test_partitions_read"] = True
    with (source.stage.output_dir / "predictions" / dataset / f"seed-{seed}-A.csv").open(encoding="utf-8", newline="") as handle:
        if [row["record_id"] for row in csv.DictReader(handle)] != panel["record_id"]:
            raise ValueError("the stored predictions list other records than the panel")
    stored = sr._stored_scores(source, dataset, seed)
    got = source.scorer(path, dataset, seed)(panel["sequence"])
    difference = float(np.max(np.abs(got - stored)))
    if difference > float(run.scope["unperturbed_tolerance"]):
        raise ValueError(f"the unperturbed pass differs from the stored test scores by {difference}")
    net = load_net(model_settings(run, model, dataset, seed, path, device), path)
    sequences = panel["sequence"]
    vectors = np.concatenate([representation(net, _encode(sequences[i:i + BATCH])) for i in range(0, len(sequences), BATCH)])
    digest = _save(_job_dir(run, job) / "representation.npz", record_id=np.array(panel["record_id"]),
                   label=np.array(panel["label"]), y_score=got, stored_score=stored, representation=vectors)  # fmt: skip
    return {"records": len(sequences), "layer": "class_capsules" if vectors.ndim == 3 else "dense_relu",
            "shape": list(vectors.shape[1:]), "unperturbed": {"max_score_difference": difference},
            "checkpoint_sha256": sha256_file(path), "model_contract_sha256": source.stage.contract_sha256,
            "npz_sha256": digest}  # fmt: skip


def _sanity(net: Any, settings: Any, promoters: Sequence[str], baseline: Any, key: tuple[str, str]) -> dict[str, np.ndarray]:
    """Cascade randomization: per step, the median per-sequence Spearman of IG maps (and G3 vote
    profiles) against the trained model's. The IG step count is the largest candidate, since the
    rule has not fixed one yet."""

    from .models.capsprom import CapsProm

    steps = max(STEP_CANDIDATES)
    layers = x2.cascade_layers(net)
    original, _ = _ig(net, promoters, baseline, steps)
    capsule = isinstance(net, CapsProm)
    votes = _votes(net, promoters)[0] if capsule else None
    ig_rho, vote_rho = [], []
    for randomized in x2.cascade(net, lambda: build(settings), layers, key):
        attr, _ = _ig(randomized, promoters, baseline, steps)
        ig_rho.append(_median_spearman(attr.reshape(len(promoters), -1), original.reshape(len(promoters), -1)))
        if capsule:
            vote_rho.append(_median_spearman(_votes(randomized, promoters)[0], votes))
    out = {"sanity_layers": np.array(layers), "sanity_ig_spearman": np.array(ig_rho)}
    if capsule:
        out["sanity_vote_spearman"] = np.array(vote_rho)
    return out


def run_stage(run: sr.Run, device: str, *, max_jobs: int | None = None) -> dict[str, Any]:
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
            if run.scope["stage"] == "xa3-test":
                job["summary"] = run_xa3(run, job, plan, device)
            elif run.scope["stage"] != "xa1":
                job["summary"] = run_xa2(run, job, plan, device)
            elif "recompute_from" in run.scope:
                job["summary"] = recompute_xa1(run, job)
            else:
                job["summary"] = run_xa1(run, job, device)
        except Exception as exc:
            job["error"] = f"{type(exc).__name__}: {exc}"
            write_json_atomic(run.plan_path, plan)
            raise
        job["run_id"] = _log_mlflow(run, job)
        job.update(status="completed", error=None)
        write_json_atomic(run.plan_path, plan)
        done += 1
    return plan


def _log_mlflow(run: sr.Run, job: Mapping[str, Any]) -> str | None:
    """One MLflow run per job in this shard's own store, as E11."""

    if not run.scope.get("tracking", True):
        return None
    from mlflow import MlflowClient

    from .canonical_neural import _get_or_create_experiment, _get_or_create_mlflow_run

    index, count = run.shard
    client = MlflowClient(f"sqlite:///{(run.output_dir / f'mlflow_shard-{index}-of-{count}.db').as_posix()}")
    experiment_id = _get_or_create_experiment(client, f"explainability-{run.scope['stage']}", None)
    key = f"{job['model']}/{job['dataset']}/seed-{job['seed']}/{job['fold']}"
    summary = job["summary"]
    run_id = _get_or_create_mlflow_run(
        client, experiment_id, run_name=key, identity_tag="capsprom.fit_key", identity_value=key,
        extra_tags={"capsprom.run_role": run.scope["stage"], "capsprom.release_sha256": run.release_sha256,
                    "capsprom.contract_sha256": run.contract_sha256,
                    "capsprom.model_contract_sha256": summary["model_contract_sha256"]},
    )  # fmt: skip
    logged = client.get_run(run_id).data.params
    params = {"model": job["model"], "dataset": job["dataset"], "seed": job["seed"], "fold": job["fold"],
              "checkpoint_sha256": summary["checkpoint_sha256"], "npz_sha256": json.dumps(summary["npz_sha256"])}  # fmt: skip
    for name, value in params.items():
        if name not in logged:
            client.log_param(run_id, name, value)
    client.set_terminated(run_id, status="FINISHED")
    return run_id


def _completed(plans: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    jobs = [job for plan in plans for job in plan["jobs"]]
    if any(job["status"] != "completed" for job in jobs):
        raise ValueError("the stage is not complete")
    return jobs


def xa1_readout(output_dir: Path, plans: Sequence[Mapping[str, Any]], clusters: Mapping[str, str]) -> dict[str, Any]:
    """Stability per dataset, model and pair against the C1 null, and the predeclared logo subset."""

    fits: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for job in _completed(plans):
        fits.setdefault((job["dataset"], job["model"]), []).append(job)
    out: dict[str, Any] = {"stability": {}, "logo_subset": {}}
    for pair in ("s", "p"):
        by_model: dict[str, dict[str, list[Mapping[str, Any]]]] = {}
        for (dataset, model), jobs in sorted(fits.items()):
            jobs = sorted(jobs, key=lambda j: (j["seed"], j["fold"]))
            real, null = [], []
            for job in jobs:
                folder = output_dir / "jobs" / model / dataset / f"seed-{job['seed']}-{job['fold']}"
                for target, condition in ((real, "real"), (null, "c1")):
                    with np.load(folder / f"{condition}.npz") as z:
                        target.append({k: z[f"{pair}_{k}"] for k in ("ppm", "ic", "windows", "median_start")})
            result = x1.stability(real, null)
            result["fit_keys"] = [[j["seed"], j["fold"]] for j in jobs]
            out["stability"].setdefault(pair, {}).setdefault(model, {})[dataset] = result
            by_model.setdefault(model, {})[dataset] = result["units"]
        out["logo_subset"][pair] = {m: x1.logo_subset(units, clusters) for m, units in by_model.items()}
    return out


def xa2_calibration_readout(output_dir: Path, plans: Sequence[Mapping[str, Any]], limit: float = 0.01) -> dict[str, Any]:
    """The step rule pooled over models, seeds and folds, and the sanity-check tables."""

    errors: dict[int, list[np.ndarray]] = {s: [] for s in STEP_CANDIDATES}
    sanity: dict[str, Any] = {}
    for job in _completed(plans):
        with np.load(output_dir / "jobs" / job["model"] / job["dataset"] / f"seed-{job['seed']}-{job['fold']}" / "xa2.npz") as z:
            for s in STEP_CANDIDATES:
                errors[s].append(z[f"completeness_{s}"])
            if "sanity_layers" in z:
                sanity.setdefault(job["model"], {})[job["dataset"]] = {
                    "layers": [str(x) for x in z["sanity_layers"]], "ig_spearman": z["sanity_ig_spearman"].tolist(),
                    "vote_spearman": z["sanity_vote_spearman"].tolist() if "sanity_vote_spearman" in z else None}  # fmt: skip
    return {"step_rule": x2.chosen_steps({s: np.concatenate(v) for s, v in errors.items()}, limit), "sanity": sanity}


def agreement_readout(xa2_dir: Path, e11_dir: Path, plans: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """4.D: per dataset, model and seed, IG against the E11 v2 stage 1b mutagenesis summaries (read only)."""

    rows = []
    for job in _completed(plans):
        tail = Path(job["model"]) / job["dataset"] / f"seed-{job['seed']}-final"
        with np.load(xa2_dir / "jobs" / tail / "xa2.npz") as a, np.load(e11_dir / "jobs" / tail / "profile.npz") as m:
            votes = a["votes"] if "votes" in a else None
            row = x2.agreement(a["signed"], a["absolute"], m["mutagenesis_mean"], m["mutagenesis_max"], votes)
        rows.append({"model": job["model"], "dataset": job["dataset"], "seed": job["seed"], **row})
    return rows
