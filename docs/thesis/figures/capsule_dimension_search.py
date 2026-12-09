"""Capsule-dimension search of the attention-pooling CapsProm (Efficient CapsProm, S2g; Template C): two figures.

Usage: python capsule_dimension_search.py [SEARCH_DIR]
Input: the returned search ledgers (git-ignored) and the committed lock record, which
names the selected trial of each dataset (fewest parameters within 0.01 of the best).
Only completed trials with all five inner folds are drawn: validation MCC, seed 42;
no test partition exists in a search ledger.
"""
import collections
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_hex, to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FixedLocator, NullLocator

from plot_style import FULL_WIDTH_IN, GRID, INK, MUTED, NAVY, SEQUENTIAL, apply_style, save

REPO = Path(__file__).resolve().parents[3]
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else (
    REPO / "outputs/remote_snapshots/efficient_capsprom_dimension_study_v1"
    "/outputs/efficient_capsprom_dimension_study_v1/search")
LOCKS = REPO / "manifests/provenance/efficient_capsprom_dimension_study_v1_locks/locks.json"
# Sources (CDBProm, CNNProm, iPro-MP) go in the caption; the panels are too narrow for them.
TITLE = {"cdbprom": r"\textit{C. pneumoniae}",
         "cnnprom": r"\textit{E. coli} $\boldsymbol{\sigma^{70}}$",
         "ipro-mp-15": r"\textit{P. putida} KT2440"}
SELECTED = {next(k for k in ("cdbprom", "cnnprom", "ipro-mp-15") if name.startswith(k)): entry["trial"]
            for name, entry in json.loads(LOCKS.read_text())["datasets"].items()}
assert SELECTED == {"cdbprom": 24, "cnnprom": 4, "ipro-mp-15": 23}, SELECTED
D_IN, D_OUT = list(range(4, 17)), [4, 8, 16, 32]
DELTA = 0.01
# Binned gap to the best; light end validated (dataviz --ordinal, 2.04:1 on white).
BINS = [(0.0, 0.01, r"$\leq 0.01$ (within $\delta$)"), (0.01, 0.02, "0.01--0.02"),
        (0.02, 0.04, "0.02--0.04"), (0.04, np.inf, r"$> 0.04$")]
STEP = [to_hex(SEQUENTIAL(x)) for x in (1.0, 0.76, 0.51, 0.32)]


def luminance(hex_):
    c = np.array(to_rgb(hex_))
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXT = [max(("white", INK), key=lambda t: contrast(t, s)) for s in STEP]
assert all(contrast(t, s) >= 4.5 for t, s in zip(TEXT, STEP)), [contrast(t, s) for t, s in zip(TEXT, STEP)]


def bin_of(gap):
    return next(i for i, (lo, hi, _) in enumerate(BINS) if gap < hi or (i == 0 and gap <= hi))


assert bin_of(0.0) == 0 and bin_of(0.01) == 0 and bin_of(0.015) == 1 and bin_of(0.06) == 3

apply_style()
data = {}
for f in sorted(ROOT.glob("*/ledger.json")):
    key = next(k for k in TITLE if f.parent.name.startswith(k))
    trials = [t for t in json.load(open(f))["trials"]
              if t["state"] == "completed" and t.get("fold_scores")
              and len(next(iter(t["fold_scores"].values()))) == 5]
    data[key] = trials
assert list(data) == list(TITLE)


def panel_title(ax, letter, key):
    ax.set_title(rf"{{\fontsize{{10}}{{12}}\selectfont\textbf{{{letter}}}}}\enspace\textbf{{{TITLE[key]}}}",
                 color=NAVY, fontsize=9, loc="left", pad=6)


# Figure 1: best validation MCC per (primary, class) dimension cell.
fig, axes = plt.subplots(1, 3, figsize=(FULL_WIDTH_IN, 4.3), sharey=True,
                         gridspec_kw={"wspace": 0.12})
fig.subplots_adjust(left=0.085, right=0.99, top=0.94, bottom=0.215)
for ax, letter, (key, trials) in zip(axes, "ABC", data.items()):
    best = max(t["value"] for t in trials)
    cell = collections.defaultdict(list)
    for t in trials:
        cell[(t["config"]["primary_dim"], t["config"]["output_dim"])].append(t["value"])
    ax.set_xlim(-0.5, len(D_OUT) - 0.5)
    ax.set_ylim(-0.5, len(D_IN) - 0.5)
    for r in range(len(D_IN)):
        for c in range(len(D_OUT)):
            v = cell.get((D_IN[r], D_OUT[c]))
            if v is None:
                ax.add_patch(Rectangle((c - 0.5, r - 0.5), 1, 1, fc="white", ec=GRID, lw=0.4))
                ax.text(c, r, "--", ha="center", va="center", fontsize=7, color=MUTED)
                continue
            b = bin_of(best - max(v))
            ax.add_patch(Rectangle((c - 0.5, r - 0.5), 1, 1, fc=STEP[b], ec="white", lw=0.8))
            ax.text(c, r, f"{max(v):.3f}\n" + rf"$n = {len(v)}$", ha="center", va="center",
                    fontsize=7, color=TEXT[b], linespacing=0.95)
    sel = next(t for t in trials if t["number"] == SELECTED[key])
    r, c = D_IN.index(sel["config"]["primary_dim"]), D_OUT.index(sel["config"]["output_dim"])
    # Navy is nearly ink, so the selection outline sits outside the cell on a white halo.
    for ec, lw in (("white", 3.2), (INK, 1.2)):
        ax.add_patch(Rectangle((c - 0.56, r - 0.56), 1.12, 1.12, fill=False, ec=ec, lw=lw, zorder=5, clip_on=False))
    ax.set_xticks(range(len(D_OUT)), D_OUT)
    ax.set_yticks(range(len(D_IN)), D_IN)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("Class-capsule dimension")
    panel_title(ax, letter, key)
axes[0].set_ylabel("Primary-capsule dimension")
handles = [Patch(fc=s, ec="none", label=lab) for s, (_, _, lab) in zip(STEP, BINS)]
handles += [Patch(fc="white", ec=GRID, label="not sampled (--)"),
            Patch(fc="none", ec=INK, lw=1.2, label="selected configuration")]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7,
           title="Gap to the dataset's best validation MCC", title_fontsize=7,
           bbox_to_anchor=(0.54, -0.01), handlelength=1.4, columnspacing=1.4)
assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
save(fig, "capsule_dimension_search_heatmap")

# Figure 2: validation MCC against trainable parameters; the rule picks the smallest in the band.
fig, axes = plt.subplots(1, 3, figsize=(FULL_WIDTH_IN, 2.35), gridspec_kw={"wspace": 0.32})
fig.subplots_adjust(left=0.095, right=0.975, top=0.80, bottom=0.19)  # room for the 2M tick label
TICKS = [1e5, 2e5, 5e5, 1e6, 2e6]
for ax, letter, (key, trials) in zip(axes, "ABC", data.items()):
    best = max(t["value"] for t in trials)
    x = np.array([t["parameters"] for t in trials], float)
    y = np.array([t["value"] for t in trials])
    ax.grid(axis="y", zorder=0)
    ax.axhspan(best - DELTA, best, color="#E6E8EB", lw=0, zorder=1)
    ax.scatter(x, y, s=14, color=NAVY, alpha=0.8, ec="white", lw=0.4, zorder=3)
    sel = next(t for t in trials if t["number"] == SELECTED[key])
    ax.scatter([sel["parameters"]], [sel["value"]], s=70, facecolor="none", ec=INK, lw=1.2, zorder=4)
    cfg = sel["config"]
    ax.text(0.97, 0.03, f"primary {cfg['primary_dim']}, class {cfg['output_dim']}\n"
            f"{sel['parameters'] / 1e3:.0f}k parameters\nMCC {sel['value']:.3f}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=INK,
            bbox=dict(fc="white", ec="none", pad=1.5), zorder=5)
    ax.set_xscale("log")
    lo, hi = x.min() / 1.25, x.max() * 1.25
    ax.set_xlim(lo, hi)
    ax.xaxis.set_major_locator(FixedLocator([t for t in TICKS if lo <= t <= hi]))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xticklabels([f"{t / 1e6:g}M" if t >= 1e6 else f"{t / 1e3:g}k" for t in TICKS if lo <= t <= hi])
    # Same MCC span in every panel; room below the lowest trial for the corner text.
    assert y.min() > best - 0.065, key
    ax.set_ylim(best - 0.08, best + 0.008)
    ax.set_xlabel("Trainable parameters")
    panel_title(ax, letter, key)
axes[0].set_ylabel("Validation MCC")
fig.legend(handles=[Line2D([], [], ls="", marker="o", ms=4, color=NAVY, label="completed trial"),
                    Patch(fc="#E6E8EB", ec="none", label=r"within $\delta = 0.01$ of the best"),
                    Line2D([], [], ls="", marker="o", ms=8, mfc="none", mec=INK, mew=1.2,
                           label="selected: fewest parameters in the band")],
           loc="upper center", ncol=3, frameon=False, fontsize=7, bbox_to_anchor=(0.54, 1.0))
assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
save(fig, "capsule_dimension_search_parsimony")

# Self-check: the drawn trials reproduce the selection rule (no smaller trial in the band).
for key, trials in data.items():
    best = max(t["value"] for t in trials)
    sel = next(t for t in trials if t["number"] == SELECTED[key])
    assert sel["value"] >= best - DELTA, key
    assert not [t for t in trials if t["value"] >= best - DELTA and t["parameters"] < sel["parameters"]], key
    print(key, "best", round(best, 4), "selected", round(sel["value"], 4), sel["parameters"], "trials", len(trials))
