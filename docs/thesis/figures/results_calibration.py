"""Reliability diagram of the raw test scores (chapter 8; Template C), drawn from stored bins.

Usage (repository root): python docs/thesis/figures/results_calibration.py
Input: outputs/remote_snapshots/calibration_reading_v1/calibration_reading_v1.json (R-1046): ten
equal-frequency bins per seed, the split of the expected calibration error. No prediction is read.
Per dataset, each bin is the median over seeds of its mean score and of its positive fraction; the
bold line is the median over the 30 primary datasets, bin by bin. Descriptive; no selection use.
"""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
from plot_style import FULL_WIDTH_IN, GRID, INK, MODEL, MUTED, NAVY, apply_style, save  # noqa: E402

reading = json.loads((REPO / "outputs/remote_snapshots/calibration_reading_v1/calibration_reading_v1.json").read_text())
PANELS = [  # (key in the reading, panel title, color)
    ("CapsProm", "Tuned CapsProm", MODEL["tuned CapsProm"]),
    ("Matched CNN", "Matched CNN", MODEL["parameter-matched CNN"]),
    ("CNNProm", "CNNProm", MODEL["CNNProm"]),
    ("LR", "Logistic regression", MODEL["classical baselines"]),
    ("XGB", "XGBoost", MODEL["classical baselines"]),
]
assert set(reading["models"]) == {p[0] for p in PANELS}, sorted(reading["models"])


def dataset_curve(dataset):
    """Median over seeds, bin by bin: (mean score, positive fraction), each of shape (10,)."""
    seeds = list(dataset["seeds"].values())
    assert all(len(s["bins"]) == 10 for s in seeds)
    return tuple(np.median([[b[key] for b in s["bins"]] for s in seeds], axis=0)
                 for key in ("mean_score", "positive_fraction"))


def main():
    apply_style()
    fig, axes = plt.subplots(2, 3, figsize=(FULL_WIDTH_IN, 4.1), layout="constrained", sharex=True, sharey=True)
    flat = axes.ravel()
    for ax, (key, title, color), letter in zip(flat, PANELS, "ABCDE"):
        model = reading["models"][key]
        curves = [dataset_curve(d) for d in model["datasets"].values() if d["scope"] == "primary"]
        assert len(curves) == 30 == model["summary"]["primary"]["datasets"]
        ax.plot([0, 1], [0, 1], color=MUTED, linewidth=0.6, linestyle=(0, (3, 2)), zorder=1)
        for x, y in curves:
            ax.plot(x, y, color=color, linewidth=0.5, alpha=0.35, zorder=2)
        mx, my = np.median([c[0] for c in curves], axis=0), np.median([c[1] for c in curves], axis=0)
        # Numbers the text states (chapter 8, calibration subsection): bins 6 and 8 of the median curve.
        stated = {"CapsProm": [(0.33, 0.19), (0.74, 0.91)], "CNNProm": [(0.20, 0.24), (0.98, 0.84)]}
        if key in stated:
            assert [(round(float(mx[i]), 2), round(float(my[i]), 2)) for i in (5, 7)] == stated[key], (key, mx, my)
        if key == "LR":
            assert (my < mx).all()
        if key == "XGB":
            assert round(float(np.abs(my - mx).max()), 2) == 0.06
        ax.plot(mx, my,
                color=INK, linewidth=1.3, marker="o", markersize=2.6, zorder=3)
        ece = model["summary"]["primary"]["expected_calibration_error"]["median"]
        ax.text(0.97, 0.05, rf"\textit{{median ECE}} ${ece:.3f}$", transform=ax.transAxes, ha="right", va="bottom",
                fontsize=7, color=MUTED)
        ax.set_title(rf"{{\fontsize{{10}}{{12}}\selectfont\textbf{{{letter}}}}}\enspace\textbf{{{title}}}",
                     color=NAVY, fontsize=9, loc="left")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_aspect("equal")
        ax.set_xticks([0, 0.5, 1], ["0", "0.5", "1"])
        ax.set_yticks([0, 0.5, 1], ["0", "0.5", "1"])
        ax.grid(True)
        ax.set_axisbelow(True)
    for ax in axes[:, 0]:
        ax.set_ylabel("Observed promoter fraction")
    for ax in (axes[1, 0], axes[1, 1], axes[0, 2]):  # the panel above the key keeps its tick labels
        ax.set_xlabel("Mean score in the bin")
    axes[0, 2].tick_params(labelbottom=True)
    key = flat[5]  # the sixth cell holds the key
    key.axis("off")
    rows = [(dict(color=INK, linewidth=1.3, marker="o", markersize=2.6), "median over the 30 datasets"),
            (dict(color=GRID, linewidth=1.2), "one dataset, median over seeds"),
            (dict(color=MUTED, linewidth=0.6, linestyle=(0, (3, 2))), "score equals observed fraction")]
    for i, (style, label) in enumerate(rows):
        y = 0.74 - 0.17 * i
        key.plot([-0.22, -0.08], [y, y], transform=key.transAxes, clip_on=False, **style)
        key.text(-0.03, y, label, transform=key.transAxes, va="center", fontsize=7, color=INK)
    assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
    save(fig, "results_calibration")


if __name__ == "__main__":
    main()
