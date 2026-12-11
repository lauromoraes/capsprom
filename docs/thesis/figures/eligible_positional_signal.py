"""Sequence logos and consensus matches of the eligible prokaryotic datasets (Template C).

Usage: python eligible_positional_signal.py [EDA_DIR]
Input: positional_profile.csv and motif_matches.csv of the eligible-scope EDA
(configs/eda_eligible_scope_v1.yaml), training partitions of the 36 published
prokaryotic datasets; no test row is read.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.font_manager import FontProperties
from matplotlib.patches import PathPatch
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D

from plot_style import FULL_WIDTH_IN, GRAY, GRID, INK, NAVY, NUC, RED, SOURCE_MARKER, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_eligible_scope_v1"
PROMOTER, NON_PROMOTER = "#00897B", "#8E5FC2"  # class-enrichment pair, spec Layer 3
SOURCE = {"cnnprom": "CNNProm", "cdbprom": "CDBProm", "ipro": "iPro-MP"}
LO, HI = -45, 5
FONT = FontProperties(family="DejaVu Sans", weight="bold")


def title(ax, letter, text):
    ax.set_title(rf"\textbf{{{letter}}}\quad {text}", loc="left", fontsize=9, color=NAVY)


def glyph(ax, n, x, y, height):
    if height <= 1e-4:
        return
    path = TextPath((0, 0), n, size=1, prop=FONT)
    ext = path.get_extents()
    move = Affine2D().translate(-ext.xmin, -ext.ymin).scale(0.86 / ext.width, height / ext.height).translate(x - 0.43, y)
    ax.add_patch(PathPatch(move.transform_path(path), facecolor=NUC[n], edgecolor="none", zorder=2))


def main(data):
    profile = pd.read_csv(data / "positional_profile.csv")
    motifs = pd.read_csv(data / "motif_matches.csv")
    motifs = motifs[motifs.variant == "published"]
    assert motifs.identity.nunique() == 36

    apply_style()
    fig = plt.figure(figsize=(FULL_WIDTH_IN, 3.1), layout="constrained")
    left, right = fig.subfigures(1, 2, width_ratios=[1.75, 1])
    rows = left.subplots(3, 1, sharex=True)
    for ax, (key, label) in zip(rows, SOURCE.items()):
        part = profile[(profile.source == key) & profile.position.between(LO, HI)]
        for lo, hi in ((-40, -30), (-15, -5)):
            ax.axvspan(lo - 0.5, hi + 0.5, color="#EDF0F3", lw=0, zorder=0)
        for _, r in part.iterrows():
            heights = {n: r[n] * r.information_bits for n in "ACGT"}
            base = 0.0
            for n in sorted(heights, key=heights.get):  # tallest letter on top
                glyph(ax, n, r.position, base, heights[n])
                base += heights[n]
        ax.axvline(0, ymin=0.9, color=RED, lw=1.0, zorder=1)  # tick above the letters (spec: TSS tick)
        ax.set(xlim=(LO - 0.6, HI + 0.6), ylim=(0, 0.42), yticks=[0, 0.2, 0.4])
        ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
        ax.plot([0.012], [0.88], marker=SOURCE_MARKER[label], ms=3.5, color=INK, transform=ax.transAxes, clip_on=False)
        ax.text(0.03, 0.88, label, fontsize=7, color=INK, va="center", transform=ax.transAxes)
    for x, name in ((-35, r"$-35$"), (-10, r"$-10$")):
        rows[-1].text(x, 0.30, name, ha="center", va="bottom", fontsize=7, color=GRAY)
    rows[-1].text(0.7, 0.36, "TSS", fontsize=7, color=RED, va="bottom")
    rows[-1].set_xlabel("Position relative to the TSS (bp)")
    rows[1].set_ylabel("Information (bits)")
    title(rows[0], "A", "Sequence logos of promoter windows")

    b = right.subplots()
    rng = np.random.default_rng(0)
    for column, motif in enumerate(("minus_10", "minus_35")):
        for offset, label, color in ((-0.17, 1, PROMOTER), (0.17, 0, NON_PROMOTER)):
            sel = motifs[(motifs.motif == motif) & (motifs.label == label)]
            for key, src in SOURCE.items():
                part = sel[sel.dataset_id.str.startswith(key)]
                x = column + offset + rng.uniform(-0.06, 0.06, len(part))
                b.scatter(x, part.fraction_within_one, s=9, marker=SOURCE_MARKER[src], facecolor=color,
                          edgecolor="white", linewidth=0.3, zorder=3)
            median = sel.fraction_within_one.median()
            b.plot([column + offset - 0.12, column + offset + 0.12], [median, median], color=INK, lw=1.2, zorder=4)
    b.set_xticks([0, 1], [r"$-10$ \texttt{TATAAT}", r"$-35$ \texttt{TTGACA}"])
    b.set(xlim=(-0.5, 1.5), ylim=(0, 1), ylabel=r"Windows with a match, $\leq 1$ mismatch")
    b.yaxis.grid(True, color=GRID)
    b.set_axisbelow(True)
    b.text(-0.17, 0.97, "promoter", ha="center", fontsize=7, color=INK)
    b.text(0.2, 0.97, "non-promoter", ha="left", fontsize=7, color=INK)
    title(b, "B", "Consensus matches")
    save(fig, "eligible_positional_signal")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
