"""Describe learning convergence from pilot inner-fold histories.

Reads only per-fold state files, which hold training and validation history. It opens
no test file, changes no contract, and selects nothing. Seeds are stability replicates,
so differences are reported as paired seed medians with no significance test.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import statistics
from pathlib import Path

import numpy as np
import torch

from capsprom.data.loading import sha256_file
from capsprom.models.capsprom import CapsProm, CapsPromConfig, capsprom_loss
from capsprom.models.cnnprom import CnnProm, CnnPromConfig, cnnprom_loss

MAXIMUM_EPOCHS = 50
EARLY_WINDOW = 15
TAIL_WINDOW = 15
ROOTS = {
    "cnnprom": "outputs/cnnprom_ecoli_pilot_v3/remote_bioserver03_cnnprom",
    "capsprom": "outputs/cnnprom_ecoli_pilot_v3/remote_bioserver03",
}
LEARNING_RATES = {"cnnprom": 0.001, "capsprom": 0.0001}
BATCH_SIZES = {"cnnprom": 16, "capsprom": 64}
CONDITIONS = ("native", "genomic")


def first_epoch_reaching(curve: np.ndarray, target: float) -> int:
    return int(np.argmax(curve >= target)) + 1


def fold_metrics(history: list[dict], model: str) -> dict[str, float]:
    """Summarize one fold; losses are compared within a model or as log ratios."""

    mcc = np.array([row["validation_mcc"] for row in history], dtype=float)
    train_loss = np.array([row["training_loss"] for row in history], dtype=float)
    validation_loss = np.array([row["validation_loss"] for row in history], dtype=float)
    running = np.maximum.accumulate(mcc)
    best = float(mcc.max())
    best_epoch = int(mcc.argmax()) + 1
    last = history[-1]
    validation_rows = sum(
        last[f"validation_{name}"]
        for name in ("true_positive", "true_negative", "false_positive", "false_negative")
    )
    epochs = len(history)
    early = min(EARLY_WINDOW, epochs - 1)
    prior = running[-TAIL_WINDOW - 1] if epochs > TAIL_WINDOW else 0.0
    half = (train_loss - train_loss[-1]) / max(train_loss[0] - train_loss[-1], 1e-12)
    tail_x = np.arange(max(0, epochs - 10), epochs)
    pairs = [
        (mcc[j] - mcc[i]) / (tail_x[j - tail_x[0]] - tail_x[i - tail_x[0]])
        for i in tail_x
        for j in tail_x
        if j > i
    ]
    return {
        "validation_rows": validation_rows,
        "epochs_completed": epochs,
        "reached_ceiling": float(epochs == MAXIMUM_EPOCHS),
        "best_mcc": best,
        "best_epoch": best_epoch,
        "first_positive_mcc_epoch": first_epoch_reaching(mcc, 1e-9) if best > 0 else math.nan,
        "epoch_to_50pct_best": first_epoch_reaching(running, 0.50 * best),
        "epoch_to_90pct_best": first_epoch_reaching(running, 0.90 * best),
        "epoch_to_95pct_best": first_epoch_reaching(running, 0.95 * best),
        "mean_mcc_first_15_epochs": float(mcc[:EARLY_WINDOW].mean()),
        "loss_log_reduction_per_epoch": float(math.log(train_loss[0] / train_loss[early]) / early),
        "epoch_to_half_loss_drop": first_epoch_reaching(-half, -0.5),
        "tail_gain_running_best": float(running[-1] - prior),
        "tail_slope_mcc_per_10_epochs": float(statistics.median(pairs) * 10),
        "validation_loss_min_epoch": int(validation_loss.argmin()) + 1,
        "best_minus_final_mcc": float(best - mcc[-1]),
        "validation_loss_rise_after_min": float(validation_loss[-1] / validation_loss.min() - 1),
        "validation_to_train_loss_ratio": float(validation_loss[-1] / max(train_loss[-1], 1e-12)),
        "mcc_step_sd": float(np.diff(mcc).std(ddof=1)),
    }


def fold_seconds(database: Path) -> dict[str, float]:
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        rows = connection.execute(
            "select name, (end_time - start_time) / 1000.0 from runs where end_time is not null"
        ).fetchall()
    return {name: seconds for name, seconds in rows if name and "--fold-" in name}


def load(root: Path) -> list[dict]:
    records = []
    for model, relative in ROOTS.items():
        base = root / relative / "outputs/cnnprom_ecoli_pilot_v3"
        seconds = fold_seconds(base / "mlflow.db")
        for condition in CONDITIONS:
            output = base / f"{model}_{condition}"
            plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
            dataset = plan["datasets"][0]["dataset_id"]
            rows = plan["datasets"][0]["train_rows"]
            for job in plan["jobs"]:
                if job["stage"] != "inner_fold":
                    continue
                path = output / "jobs" / dataset / f"seed-{job['seed']}" / f"fold-{job['fold']}" / "state.json"
                state = json.loads(path.read_text(encoding="utf-8"))
                metrics = fold_metrics(state["history"], model)
                fit_rows = rows - metrics["validation_rows"]
                updates = math.ceil(fit_rows / BATCH_SIZES[model])
                metrics.update(
                    updates_per_epoch=updates,
                    updates_to_90pct=metrics["epoch_to_90pct_best"] * updates,
                    updates_to_best=metrics["best_epoch"] * updates,
                    lr_updates_to_90pct=metrics["epoch_to_90pct_best"] * updates * LEARNING_RATES[model],
                    seconds_per_epoch=seconds.get(f"{dataset}--seed-{job['seed']}--fold-{job['fold']}", math.nan)
                    / metrics["epochs_completed"],
                )
                records.append(
                    {"model": model, "condition": condition, "seed": job["seed"], "fold": job["fold"], **metrics,
                     "history": state["history"]}
                )
    return records


def median_curves(records: list[dict]) -> dict[str, dict]:
    """Median running-best MCC by epoch, carrying each stopped fold's last value forward."""

    curves = {}
    for model in ROOTS:
        for condition in CONDITIONS:
            chosen = [r for r in records if r["model"] == model and r["condition"] == condition]
            matrix = np.full((len(chosen), MAXIMUM_EPOCHS), np.nan)
            raw = matrix.copy()
            for index, record in enumerate(chosen):
                mcc = np.array([row["validation_mcc"] for row in record["history"]], dtype=float)
                raw[index, : len(mcc)] = mcc
                running = np.maximum.accumulate(mcc)
                matrix[index, : len(mcc)] = running
                matrix[index, len(mcc) :] = running[-1]
            curves[f"{model}/{condition}"] = {
                "running_best_median": np.median(matrix, axis=0).tolist(),
                "running_best_q25": np.quantile(matrix, 0.25, axis=0).tolist(),
                "running_best_q75": np.quantile(matrix, 0.75, axis=0).tolist(),
                "observed_median": [
                    float(np.median(column[~np.isnan(column)])) if (~np.isnan(column)).any() else None
                    for column in raw.T
                ],
                "folds_observed": np.sum(~np.isnan(raw), axis=0).astype(int).tolist(),
                "updates_per_epoch": chosen[0]["updates_per_epoch"],
            }
    return curves


def late_windows(records: list[dict], rng_seed: int = 20260715) -> dict[str, dict[str, float]]:
    """Compare window means in folds that hit the ceiling; a running maximum rises on noise alone."""

    table = {}
    rng = np.random.default_rng(rng_seed)
    for model in ROOTS:
        for condition in CONDITIONS:
            chosen = [
                r for r in records
                if r["model"] == model and r["condition"] == condition and r["reached_ceiling"]
            ]
            if len(chosen) < 5:
                continue
            windows = {}
            for name in ("validation_mcc", "validation_loss", "training_loss"):
                values = np.array([[row[name] for row in r["history"]] for r in chosen], dtype=float)
                windows[name] = (values[:, 20:30].mean(1), values[:, 30:40].mean(1), values[:, 40:50].mean(1))
            mcc = np.array([[row["validation_mcc"] for row in r["history"]] for r in chosen], dtype=float)
            late = mcc[:, 30:50]
            null_gains = []
            for row in late:
                draws = np.array([rng.permutation(row) for _ in range(200)])
                gain = np.maximum.accumulate(draws, axis=1)
                null_gains.append(np.mean(gain[:, -1] - gain[:, 4]))
            observed = np.maximum.accumulate(late, axis=1)
            difference = windows["validation_mcc"][2] - windows["validation_mcc"][1]
            table[f"{model}/{condition}"] = {
                "folds": len(chosen),
                "mcc_epochs_21_30": float(np.median(windows["validation_mcc"][0])),
                "mcc_epochs_31_40": float(np.median(windows["validation_mcc"][1])),
                "mcc_epochs_41_50": float(np.median(windows["validation_mcc"][2])),
                "folds_mcc_higher_in_41_50": int((difference > 0).sum()),
                "validation_loss_31_40": float(np.median(windows["validation_loss"][1])),
                "validation_loss_41_50": float(np.median(windows["validation_loss"][2])),
                "training_loss_31_40": float(np.median(windows["training_loss"][1])),
                "training_loss_41_50": float(np.median(windows["training_loss"][2])),
                "running_best_gain_35_to_50": float(np.median(observed[:, -1] - observed[:, 4])),
                "same_gain_if_late_order_were_random": float(np.median(null_gains)),
            }
    return table


def figure(curves: dict, path: Path) -> None:
    """Median running-best MCC by epoch and by optimizer update, one panel per condition."""

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    colors = {"capsprom": "#2a78d6", "cnnprom": "#eb6834"}
    names = {"capsprom": "CapsProm", "cnnprom": "CNNProm"}
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.6), sharey="col", constrained_layout=True, facecolor="#fcfcfb")
    for column, condition in enumerate(CONDITIONS):
        for row, unit in enumerate(("Epoch", "Optimizer updates")):
            axis = axes[row, column]
            axis.set_facecolor("#fcfcfb")
            for model in ROOTS:
                curve = curves[f"{model}/{condition}"]
                x = np.arange(1, MAXIMUM_EPOCHS + 1) * (curve["updates_per_epoch"] if row else 1)
                axis.fill_between(x, curve["running_best_q25"], curve["running_best_q75"], color=colors[model], alpha=0.15, lw=0)
                axis.plot(x, curve["running_best_median"], color=colors[model], lw=2, label=names[model])
            if row:
                axis.set_xlim(0, 1950)
            axis.set_xlabel(unit, color="#52514e")
            axis.grid(axis="y", color="#e6e5e0", lw=0.8)
            axis.tick_params(colors="#52514e", length=0)
            for side in ("top", "right", "left"):
                axis.spines[side].set_visible(False)
            axis.spines["bottom"].set_color("#c9c8c2")
            axis.set_title(f"{condition.capitalize()} training condition", loc="left", color="#0b0b0b", fontsize=11)
            if column == 0:
                axis.set_ylabel("Best validation MCC so far", color="#52514e")
    axes[0, 0].legend(frameon=False, loc="lower right")
    fig.savefig(path, dpi=160)
    plt.close(fig)


def saturation_fit(curve: list[float], first_epoch: int = 10) -> dict[str, float]:
    """Fit a - b exp(-k t) after the initial phase; extrapolation is descriptive."""

    from scipy.optimize import curve_fit

    epochs = np.arange(first_epoch, len(curve) + 1, dtype=float)
    values = np.array(curve[first_epoch - 1 :])
    (a, b, k), _ = curve_fit(
        lambda t, a, b, k: a - b * np.exp(-k * t),
        epochs,
        values,
        p0=(values[-1] + 0.02, 0.2, 0.05),
        bounds=((0.0, 0.0, 1e-4), (1.0, 5.0, 2.0)),
        maxfev=20000,
    )
    fitted = a - b * np.exp(-k * epochs)
    return {
        "asymptote": float(a),
        "rate_per_epoch": float(k),
        "time_constant_epochs": float(1 / k),
        "value_at_50": float(a - b * math.exp(-k * 50)),
        "value_at_100": float(a - b * math.exp(-k * 100)),
        "rmse": float(np.sqrt(np.mean((fitted - values) ** 2))),
    }


def architecture_cost() -> dict[str, dict[str, float]]:
    """Parameters and multiply-accumulates per sequence, from the pilot architectures."""

    capsule_config = CapsPromConfig(decoder_mode="disabled")
    cnn = CnnPromConfig()
    capsule = capsule_config
    after_first = capsule.sequence_length - capsule.convolution_kernel + 1
    primary_out = capsule.primary_channels * capsule.primary_dim
    votes = capsule.primary_capsules * capsule.output_capsules * capsule.primary_dim * capsule.output_dim
    routing = capsule.routing_iterations * capsule.primary_capsules * capsule.output_capsules * capsule.output_dim
    capsule_macs = (
        after_first * capsule.convolution_kernel * capsule.input_channels * capsule.convolution_filters
        + capsule.primary_positions * capsule.primary_kernel * capsule.convolution_filters * primary_out
        + votes
        + routing
    )
    first_positions = cnn.sequence_length - cnn.first_kernel + 1
    second_positions = first_positions - cnn.second_kernel + 1
    flat = cnn.second_filters * cnn.pooled_positions
    cnn_macs = (
        first_positions * cnn.first_kernel * cnn.input_channels * cnn.first_filters
        + second_positions * cnn.second_kernel * cnn.first_filters * cnn.second_filters
        + flat * cnn.dense_units
        + cnn.dense_units * 2
    )
    count = lambda model: sum(parameter.numel() for parameter in model.parameters())  # noqa: E731
    return {
        "capsprom": {"parameters": count(CapsProm(capsule_config)), "macs_per_sequence": capsule_macs},
        "cnnprom": {"parameters": count(CnnProm(cnn)), "macs_per_sequence": cnn_macs},
    }


def recorded_resources(root: Path) -> dict[str, dict]:
    """Time and storage as the runs recorded them; peak GPU memory was never recorded."""

    table = {}
    for model, relative in ROOTS.items():
        base = root / relative / "outputs/cnnprom_ecoli_pilot_v3"
        with sqlite3.connect(f"file:{base / 'mlflow.db'}?mode=ro", uri=True) as connection:
            rows = connection.execute(
                "select name, start_time, end_time from runs where end_time is not null and name like '%--fold-%'"
            ).fetchall()
        for condition, token in (("native", ".native--"), ("genomic", ".genomic-gc-matched--")):
            chosen = [row for row in rows if token in row[0]]
            output = base / f"{model}_{condition}"
            checkpoints = list(output.rglob("best.pt"))
            plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
            epochs = sum(job["epochs_completed"] for job in plan["jobs"] if job["stage"] == "inner_fold")
            busy = sum((end - start) / 1000 for _, start, end in chosen)
            table[f"{model}/{condition}"] = {
                "folds": len(chosen),
                "fold_seconds_sum": busy,
                "queue_span_seconds": (max(r[2] for r in chosen) - min(r[1] for r in chosen)) / 1000,
                "fold_seconds_median": statistics.median((end - start) / 1000 for _, start, end in chosen),
                "epochs_run": epochs,
                "seconds_per_epoch_all_folds": busy / epochs,
                "checkpoint_mib_each": statistics.median(path.stat().st_size for path in checkpoints) / 2**20,
                "checkpoint_mib_total": sum(path.stat().st_size for path in checkpoints) / 2**20,
            }
    return table


def cpu_profile(model_name: str) -> dict[str, float]:
    """Synthetic CPU measure, one process per model so peak memory stays separable."""

    import resource
    import time

    torch.manual_seed(0)
    rows, batch = 2457, BATCH_SIZES[model_name]
    features = torch.nn.functional.one_hot(torch.randint(0, 4, (rows, 81)), 4).float()
    labels = torch.randint(0, 2, (rows,))
    if model_name == "cnnprom":
        model, step_loss = CnnProm(), lambda: cnnprom_loss(model(x), y)
    else:
        model = CapsProm(CapsPromConfig(decoder_mode="disabled"))
        step_loss = lambda: capsprom_loss(model(x, labels=y), y, x, 0.0, "mean")  # noqa: E731
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATES[model_name])
    start = time.perf_counter()
    for index in range(0, rows, batch):
        x, y = features[index : index + batch], labels[index : index + batch]
        optimizer.zero_grad(set_to_none=True)
        step_loss().backward()
        optimizer.step()
    epoch = time.perf_counter() - start
    model.eval()
    start = time.perf_counter()
    with torch.no_grad():
        for index in range(0, rows, 64):
            model(features[index : index + 64])
    inference = time.perf_counter() - start
    return {
        "train_epoch_seconds": epoch,
        "train_us_per_example": epoch / rows * 1e6,
        "inference_us_per_example": inference / rows * 1e6,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("outputs/reports/pilot_convergence_v1"))
    parser.add_argument("--cpu-profile", choices=sorted(ROOTS), help="Print one synthetic CPU profile and stop")
    args = parser.parse_args()
    if args.cpu_profile:
        print(json.dumps(cpu_profile(args.cpu_profile)))
        return 0
    records = load(args.root)
    names = [key for key in records[0] if key not in {"model", "condition", "seed", "fold", "history"}]
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "fold_metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["model", "condition", "seed", "fold", *names])
        writer.writeheader()
        writer.writerows({key: value for key, value in record.items() if key != "history"} for record in records)

    seed_medians: dict[tuple[str, str, int], dict[str, float]] = {}
    for record in records:
        seed_medians.setdefault((record["model"], record["condition"], record["seed"]), {})
    for key in seed_medians:
        chosen = [r for r in records if (r["model"], r["condition"], r["seed"]) == key]
        seed_medians[key] = {name: float(np.nanmedian([r[name] for r in chosen])) for name in names}

    summary: dict[str, dict] = {}
    for model in ROOTS:
        for condition in CONDITIONS:
            rows = [value for key, value in seed_medians.items() if key[:2] == (model, condition)]
            summary[f"{model}/{condition}"] = {
                name: {
                    "seed_median": float(np.median([row[name] for row in rows])),
                    "low": float(np.min([row[name] for row in rows])),
                    "high": float(np.max([row[name] for row in rows])),
                }
                for name in names
            }
    paired = {}
    for condition in CONDITIONS:
        seeds = sorted({key[2] for key in seed_medians})
        for name in names:
            differences = [
                seed_medians[("cnnprom", condition, seed)][name] - seed_medians[("capsprom", condition, seed)][name]
                for seed in seeds
            ]
            paired[f"{condition}/{name}"] = {
                "median_cnnprom_minus_capsprom": float(np.median(differences)),
                "seeds_cnnprom_higher": int(sum(value > 0 for value in differences)),
                "seeds": len(seeds),
            }
    curves = median_curves(records)
    report = {
        "scope": "inner-fold training and validation histories only; no test file opened",
        "inputs": {
            f"{model}/{condition}": sha256_file(
                args.root / ROOTS[model] / f"outputs/cnnprom_ecoli_pilot_v3/{model}_{condition}/plan_state.json"
            )
            for model in ROOTS
            for condition in CONDITIONS
        },
        "summary": summary,
        "paired_seed_medians": paired,
        "saturation_fits_from_epoch_10": {
            key: saturation_fit(value["running_best_median"]) for key, value in curves.items()
        },
        "late_windows_of_folds_at_the_ceiling": late_windows(records),
        "architecture_cost": architecture_cost(),
        "recorded_resources": recorded_resources(args.root),
    }
    (args.output / "convergence_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.output / "curves.json").write_text(json.dumps(curves), encoding="utf-8")
    figure(curves, args.output / "learning_curves.png")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
