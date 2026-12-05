"""Seed-ensemble readout of the G3 refit inner folds (configs/g3_seed_ensemble_readout_v1.yaml, R-659).

For each dataset and inner fold, the ten run seeds' best fold checkpoints score the fold's
validation rows; their mean positive score is the ensemble. Inference only: no training, no
test row. Each checkpoint must match its hash in the pinned final-fit plan before it is read.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from sklearn.metrics import matthews_corrcoef

from .data.loading import sha256_file
from .g3_final import FinalStage, load_final_stage, training_adjust
from .recon_global import config_key, model_contract
from .state import write_json_atomic

GATE = "scoring_enabled"
SUBSETS = {2: 2, 3: 3, 5: 5, 10: 10}  # k -> subset size; subsets are consecutive blocks in seed order
# checkpoint path, lock config, seed, sequences -> positive scores
Predict = Callable[[Path, Mapping[str, Any], int, Sequence[str]], np.ndarray]


@dataclass(frozen=True)
class EnsembleReadout:
    sha256: str
    contract: Mapping[str, Any]
    stage: FinalStage
    plan: Mapping[str, Any]
    seeds: tuple[int, ...]
    output_root: Path

    @property
    def state_path(self) -> Path:
        return self.output_root / "state.json"


def load_readout(path: Path, root: Path, *, check_plan: bool = True) -> EnsembleReadout:
    """Check the pins: the final-fit contract, its plan state, and the seeds."""

    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = contract["inputs"]
    if sha256_file(root / inputs["final_contract"]) != inputs["final_contract_sha256"]:
        raise ValueError("the final-fit contract differs from its pin")
    stage = load_final_stage(root / inputs["final_contract"], root, check_ledgers=False)
    plan_path = root / inputs["final_plan"]
    if check_plan and sha256_file(plan_path) != inputs["final_plan_sha256"]:
        raise ValueError("the final-fit plan state differs from its pin")
    seeds = tuple(int(s) for s in contract["design"]["seeds"])
    if seeds != stage.seeds:
        raise ValueError("the readout seeds differ from the final-fit contract")
    return EnsembleReadout(
        sha256=sha256_file(path),
        contract=contract,
        stage=stage,
        plan=json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {"jobs": []},
        seeds=seeds,
        output_root=root / contract["execution"]["output_root"],
    )


def check_gate(readout: EnsembleReadout, release_path: Path | None) -> str | None:
    from .recon_global import _gate

    return _gate(readout.contract, GATE, release_path, "readout_contract_sha256", readout.sha256)


def fold_jobs(readout: EnsembleReadout, dataset: str) -> dict[tuple[int, int], Mapping[str, Any]]:
    """(seed, fold) -> completed inner-fold job of the plan."""

    jobs = {(j["seed"], j["fold"]): j for j in readout.plan["jobs"]
            if j["stage"] == "inner_fold" and j["dataset"] == dataset}  # fmt: skip
    missing = [(s, f) for s in readout.seeds for f in range(5)
               if (s, f) not in jobs or jobs[(s, f)]["status"] != "completed"]  # fmt: skip
    if missing:
        raise ValueError(f"{dataset}: inner-fold jobs not completed: {missing}")
    return jobs


def checkpoint_path(readout: EnsembleReadout, dataset: str, seed: int, fold: int) -> Path:
    key = config_key(readout.stage.locks[dataset]["config"])
    return readout.stage.output_root / "epochs" / f"seed-{seed}" / "jobs" / key / dataset / f"fold-{fold}" / "best.pt"


def fold_rows(readout: EnsembleReadout, root: Path, dataset: str) -> tuple[list[str], np.ndarray, np.ndarray]:
    """Sequences, labels and fold of every training row, with the hash checks of `ReconFit`."""

    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset

    files = readout.stage.study.fit(root, device="cpu").datasets[dataset]
    train_path, manifest_path = root / files["train_path"], root / files["fold_manifest"]
    if sha256_file(train_path) != files["train_sha256"] or sha256_file(manifest_path) != files["fold_manifest_sha256"]:
        raise ValueError(f"materialized files of {dataset} changed")
    data_config = DataConfig(
        train_csv=train_path, test_csv=train_path, sequence_column="sequence", label_column="label",
        sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
        max_test_samples=None, random_seed=0,
    )  # fmt: skip
    split = read_dataset(train_path, data_config, max_samples=None)
    assignments = _read_fold_assignments(manifest_path)
    folds = np.array([assignments[row_id] for row_id in split.row_ids])
    return list(split.sequences), np.asarray(split.labels, dtype=int), folds


def mcc(labels: np.ndarray, scores: np.ndarray) -> float:
    """MCC of the decision positive only above 0.5 (ties to class 0)."""

    return float(matthews_corrcoef(labels, (np.asarray(scores, dtype=float) > 0.5).astype(int)))


def score_fold(labels: np.ndarray, scores: Mapping[int, np.ndarray], seeds: Sequence[int]) -> dict[str, Any]:
    """Single-seed and k-ensemble MCC of one fold; subsets are consecutive blocks in seed order."""

    single = {seed: mcc(labels, scores[seed]) for seed in seeds}
    ensembles = {}
    for k, size in SUBSETS.items():
        blocks = [seeds[i:i + size] for i in range(0, len(seeds) - size + 1, size)]
        ensembles[str(k)] = statistics.fmean(
            mcc(labels, np.mean([scores[s] for s in block], axis=0)) for block in blocks)  # fmt: skip
    return {"single": {str(s): v for s, v in single.items()}, "ensemble": ensembles}


def checkpoint_predictor(readout: EnsembleReadout, *, batch_size: int = 512) -> Predict:
    """Positive relative capsule score of a fold checkpoint, rebuilt with the v2 training change (F1)."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .g3_test import training_settings
    from .models.capsprom import binary_capsule_predictions
    from .neural_training import build_neural_model, encode_one_hot

    training = training_settings(readout.stage, "cpu")
    adjust = training_adjust(readout.stage.contract)

    def predict(path: Path, config: Mapping[str, Any], seed: int, sequences: Sequence[str]) -> np.ndarray:
        settings = _canonical_training_config(model_contract("capsprom", config, training), seed, path.parent)
        if adjust is not None:
            settings = adjust(settings)
        model = build_neural_model(settings)
        model.load_state_dict(torch.load(path, map_location="cpu", weights_only=False)["model_state"])
        model.eval()
        out = []
        with torch.no_grad():
            for start in range(0, len(sequences), batch_size):
                features = encode_one_hot(sequences[start:start + batch_size], settings.capsule.sequence_length)
                positive, _ = binary_capsule_predictions(model(features).scores)
                out.append(positive.numpy())
        return np.concatenate(out)

    return predict


def run(readout: EnsembleReadout, root: Path, predict: Predict, *, release_path: Path | None = None,
        limit: int | None = None) -> int:  # fmt: skip
    """Score every dataset not yet in the state; the state is rewritten after each dataset."""

    release_sha256 = check_gate(readout, release_path)
    state = (json.loads(readout.state_path.read_text(encoding="utf-8")) if readout.state_path.exists()
             else {"readout_contract_sha256": readout.sha256, "release_sha256": release_sha256, "datasets": {}})  # fmt: skip
    if state["readout_contract_sha256"] != readout.sha256:
        raise ValueError("the state belongs to another readout contract")
    done = 0
    for dataset in readout.stage.study.datasets:
        if dataset in state["datasets"]:
            continue
        if limit is not None and done >= limit:
            break
        jobs = fold_jobs(readout, dataset)
        sequences, labels, folds = fold_rows(readout, root, dataset)
        config = readout.stage.locks[dataset]["config"]
        per_fold = []
        for fold in range(5):
            mask = folds == fold
            rows = [s for s, m in zip(sequences, mask) if m]
            scores = {}
            for seed in readout.seeds:
                path = checkpoint_path(readout, dataset, seed, fold)
                if sha256_file(path) != jobs[(seed, fold)]["checkpoint_sha256"]:
                    raise ValueError(f"checkpoint differs from the final-fit plan: {path}")
                scores[seed] = predict(path, config, seed, rows)
            result = score_fold(labels[mask], scores, readout.seeds)
            result["fold"] = fold
            result["rows"] = int(mask.sum())
            result["reproduction_max_abs"] = max(
                abs(result["single"][str(s)] - float(jobs[(s, fold)]["best_validation_mcc"])) for s in readout.seeds)  # fmt: skip
            per_fold.append(result)
        state["datasets"][dataset] = {"folds": per_fold}
        write_json_atomic(readout.state_path, state)
        done += 1
    return done


def dataset_summary(folds: Sequence[Mapping[str, Any]], seeds: Sequence[int]) -> dict[str, Any]:
    single = [statistics.fmean(f["single"][str(s)] for f in folds) for s in seeds]
    ensembles = {k: statistics.fmean(f["ensemble"][k] for f in folds) for k in folds[0]["ensemble"]}
    median_single = statistics.median(single)
    return {
        "single_median": median_single,
        "single_sd": statistics.stdev(single),
        "ensemble": ensembles,
        "gain": {k: v - median_single for k, v in ensembles.items()},
        "reproduction_max_abs": max(f["reproduction_max_abs"] for f in folds),
    }


def report(readout: EnsembleReadout, state: Mapping[str, Any]) -> dict[str, Any]:
    """Per-dataset summaries, the gain summary per k, and the predeclared reading."""

    rule = readout.contract["reading"]
    delta = float(rule["delta_mcc"])
    per_dataset = {d: dataset_summary(v["folds"], readout.seeds) for d, v in state["datasets"].items()}
    complete = len(per_dataset) == len(readout.stage.study.datasets)
    summary = {}
    for k in map(str, SUBSETS):
        gains = [s["gain"][k] for s in per_dataset.values()]
        if gains:
            summary[k] = {"median": statistics.median(gains), "min": min(gains), "max": max(gains),
                          "at_or_above_delta": sum(g >= delta - 1e-12 for g in gains),
                          "at_or_below_minus_delta": sum(g <= -delta + 1e-12 for g in gains)}  # fmt: skip
    if not complete:
        reading = "incomplete"
    elif summary["10"]["median"] >= delta - 1e-12 and summary["10"]["at_or_below_minus_delta"] <= 3:
        reading = "positive"
    elif summary["10"]["median"] > -delta:
        reading = "stability_only"
    else:
        reading = "negative"
    return {"datasets_scored": len(per_dataset), "reading": reading, "summary": summary,
            "per_dataset": per_dataset, "caveat": rule["caveat"]}  # fmt: skip
