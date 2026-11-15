"""Synthetic benchmark and equivalence probe for the neural training path.

It measures, on seeded synthetic sequences only, (1) the training engine: one-hot
preparation time, seconds per epoch, throughput, and peak RSS; and (2) the complete
canonical inner-fold job: wall time of a five-fold bounded tranche, with one process per
fold or all folds in one process. It also prints SHA-256 digests of the epoch history and of the best
checkpoint tensors, so two code versions can be compared for exact equality under the
same conditions. No project dataset, test file, or tracking store is read or written.

Usage:
    python scripts/benchmark_neural_training.py --rows 1000 --epochs 5 --output before.json
    python scripts/benchmark_neural_training.py --compare before.json after.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import random
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch

from capsprom.models.cnnprom import CnnPromConfig
from capsprom.models.capsprom import CapsPromConfig
from capsprom.neural_training import (
    NeuralTrainingConfig,
    encode_one_hot,
    run_training_with_validation,
)

MOTIF = "TATAAT"
# Repeated CPU runs of unchanged code differ by about 2e-7 in epoch metrics.
HISTORY_TOLERANCE = 1e-6
EXACT_KEYS = ("history_sha256", "model_state_sha256", "best_epoch", "best_validation_mcc")


def synthetic_rows(rows: int, length: int, seed: int) -> tuple[list[str], list[int]]:
    """Balanced random sequences; four in five positives carry a planted motif."""

    rng = random.Random(seed)
    sequences, labels = [], []
    for index in range(rows):
        label = index % 2
        symbols = rng.choices("ACGT", k=length)
        if label == 1 and rng.random() < 0.8:
            start = length - 30
            symbols[start : start + len(MOTIF)] = MOTIF
        sequences.append("".join(symbols))
        labels.append(label)
    return sequences, labels


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _state_digest(checkpoint: Path) -> str:
    state = torch.load(checkpoint, map_location="cpu", weights_only=False)["model_state"]
    digest = hashlib.sha256()
    for name in sorted(state):
        digest.update(name.encode())
        digest.update(state[name].cpu().numpy().tobytes())
    return digest.hexdigest()


def benchmark_engine(
    model_name: str, rows: int, length: int, epochs: int, device: str, workdir: Path
) -> dict[str, object]:
    sequences, labels = synthetic_rows(rows, length, seed=20261115)
    cut = rows - rows // 5
    started = time.perf_counter()
    encode_one_hot(sequences, length)
    encode_seconds = time.perf_counter() - started
    job_dir = workdir / f"engine-{model_name}"
    config = NeuralTrainingConfig(
        model_name=model_name,
        random_seed=13,
        validation_fraction=0.2,
        batch_size=64,
        learning_rate=0.0001,
        maximum_epochs=epochs,
        patience=epochs,
        checkpoint_path=job_dir / "best.pt",
        state_path=job_dir / "state.json",
        capsule=CapsPromConfig(sequence_length=length, decoder_mode="disabled"),
        reconstruction_weight=0.0,
        reconstruction_reduction="mean",
        device=device,
        cnnprom=CnnPromConfig(sequence_length=length) if model_name == "cnnprom_ecoli" else None,
    )
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    result = run_training_with_validation(
        sequences[:cut], labels[:cut], sequences[cut:], labels[cut:], config, "synthetic", 0
    )
    training_seconds = time.perf_counter() - started
    history = json.loads(config.state_path.read_text(encoding="utf-8"))["history"]
    return {
        "model": model_name,
        "rows": rows,
        "sequence_length": length,
        "epochs": result.epochs_completed,
        "device": device,
        "encode_seconds": encode_seconds,
        "training_seconds": training_seconds,
        "seconds_per_epoch": training_seconds / result.epochs_completed,
        "training_rows_per_second": cut * result.epochs_completed / training_seconds,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "peak_gpu_reserved_bytes": torch.cuda.max_memory_reserved() if device == "cuda" else None,
        "best_epoch": result.best_epoch,
        "best_validation_mcc": result.best_validation_mcc,
        "history_sha256": _digest(history),
        "model_state_sha256": _state_digest(config.checkpoint_path),
    }


def benchmark_fold_jobs(
    rows: int, epochs: int, device: str, workdir: Path, *, in_process: bool
) -> dict[str, object]:
    """Time a five-fold bounded tranche on a synthetic project.

    The tranche driver runs one process per fold, or all folds in its own process
    with `in_process`.
    """

    project = workdir / "project"
    data = project / "data"
    data.mkdir(parents=True)
    (project / "configs").mkdir()
    sequences, labels = synthetic_rows(rows, 81, seed=20261116)
    half = rows // 2
    with (data / f"synthetic-source-organism-p-{half}-n-{rows - half}-train.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(["sequence", "label"])
        writer.writerows(zip(sequences, labels))
    config = project / "configs" / "canonical.yaml"
    config.write_text(
        f"""protocol:
  name: synthetic-benchmark
  dataset_root: data
  dataset_ids: [synthetic-source-organism]
selection: {{method: five_fold_then_full_refit, folds: 5, fold_seed: 42, epoch_rule: lower_median_fold_best_epoch}}
replication: {{seeds: [13]}}
model:
  name: capsprom_basic
  input: {{encoding: one_hot, k: 1, sequence_length: 81, channels: 4}}
  architecture: {{decoder_mode: disabled}}
training:
  runner_contract_version: 7
  device: {device}
  batch_size: 64
  learning_rate: 0.0001
  learning_rate_schedule: fixed
  maximum_epochs: {epochs}
  patience: {epochs}
  reconstruction_weight: 0.0
prediction: {{decision: raw_score_argmax}}
tracking: {{backend: mlflow, tracking_uri: "sqlite:///{project.as_posix()}/mlflow.db", experiment_name: synthetic-benchmark}}
execution_gates: {{external_test_enabled: false, canonical_jobs_enabled: false}}
""",
        encoding="utf-8",
    )
    output = project / "outputs"
    prefix = [sys.executable, "-m", "capsprom"]
    subprocess.run(
        [*prefix, "prepare-neural-canonical", str(config), str(output)],
        check=True,
        capture_output=True,
    )
    release = project / "configs" / "release.yaml"
    release.write_text(
        f"""scope:
  execution_contract_sha256: {hashlib.sha256(config.read_bytes()).hexdigest()}
  dataset_id: synthetic-source-organism
  seeds: [13]
  folds: [0, 1, 2, 3, 4]
  maximum_new_inner_fits: 5
execution_gates:
  authorized_inner_folds_enabled: true
  additional_inner_folds_enabled: false
  final_fits_enabled: false
  external_test_enabled: false
  embedding_jobs_enabled: false
""",
        encoding="utf-8",
    )
    driver = Path(__file__).with_name("run_bounded_canonical_tranche.py")
    started = time.perf_counter()
    subprocess.run(
        [sys.executable, str(driver), "--contract", str(config), "--release", str(release),
         "--output-dir", str(output), "--exit-code-path", str(output / "tranche.exit"),
         *(["--in-process"] if in_process else [])],
        check=True,
        capture_output=True,
    )
    total_wall_seconds = time.perf_counter() - started
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    folds = [job for job in plan["jobs"] if job["stage"] == "inner_fold"]
    histories = [
        json.loads(
            (output / "jobs" / "synthetic-source-organism" / "seed-13" / f"fold-{fold}" / "state.json")
            .read_text(encoding="utf-8")
        )["history"]
        for fold in range(5)
    ]
    return {
        "rows": rows,
        "epochs": epochs,
        "device": device,
        "driver": "in_process" if in_process else "process_per_fold",
        "total_wall_seconds": total_wall_seconds,
        "best_epochs": [job["best_epoch"] for job in folds],
        "best_validation_mcc": [job["best_validation_mcc"] for job in folds],
        "history_sha256": _digest(histories),
        "histories": histories,
    }


def compare(before_path: Path, after_path: Path) -> int:
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))
    passed = True
    for old, new in zip(before["engine"], after["engine"], strict=True):
        same = all(old[key] == new[key] for key in EXACT_KEYS)
        passed &= same
        print(
            f"{old['model']}: exact={same} encode {old['encode_seconds']:.3f}s -> "
            f"{new['encode_seconds']:.3f}s; epoch {old['seconds_per_epoch']:.3f}s -> "
            f"{new['seconds_per_epoch']:.3f}s ({old['seconds_per_epoch'] / new['seconds_per_epoch']:.2f}x)"
        )
    if before.get("fold_jobs") and after.get("fold_jobs"):
        old, new = before["fold_jobs"], after["fold_jobs"]
        decisions = all(old[key] == new[key] for key in ("best_epochs", "best_validation_mcc"))
        difference = max(
            abs(float(a[key]) - float(b[key]))
            for old_fold, new_fold in zip(old["histories"], new["histories"], strict=True)
            for a, b in zip(old_fold, new_fold, strict=True)
            for key in a
        )
        passed &= decisions and difference <= HISTORY_TOLERANCE
        print(
            f"five fold jobs ({old['driver']} -> {new['driver']}): selection exact={decisions} "
            f"max history difference={difference:.3g} (tolerance {HISTORY_TOLERANCE:g}) "
            f"wall {old['total_wall_seconds']:.1f}s -> {new['total_wall_seconds']:.1f}s"
        )
    return 0 if passed else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--sequence-length", type=int, default=81)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--skip-fold-jobs", action="store_true")
    parser.add_argument("--in-process", action="store_true", help="Run the tranche in one process")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    if args.compare:
        return compare(*args.compare)
    with tempfile.TemporaryDirectory(prefix="capsprom-benchmark-") as temporary:
        workdir = Path(temporary)
        report = {
            "host": platform.node(),
            "torch": torch.__version__,
            "torch_threads": torch.get_num_threads(),
            "engine": [
                benchmark_engine(
                    name, args.rows, args.sequence_length, args.epochs, args.device, workdir
                )
                for name in ("capsprom_basic", "cnnprom_ecoli")
            ],
            "fold_jobs": None
            if args.skip_fold_jobs
            else benchmark_fold_jobs(
                args.rows, args.epochs, args.device, workdir, in_process=args.in_process
            ),
        }
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
