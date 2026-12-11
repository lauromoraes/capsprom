"""Spacer between the -35 and -10 hexamers in the eligible prokaryotic datasets (Template C).

Usage: python eligible_spacer_profile.py [DATA_DIR]
Input: spacer_counts.csv of scripts/run_spacer_profile.py, training partitions of the 36
published prokaryotic datasets; no test row is read.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from plot_style import FULL_WIDTH_IN, GRID, INK, SOURCE_MARKER, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_spacer_profile_v1"
PROMOTER, NON_PROMOTER = "#00897B", "#8E5FC2"  # class-enrichment pair, spec Layer 3
SOURCE = {"cnnprom": "CNNProm", "cdbprom": "CDBProm", "ipro": "iPro-MP"}


def main(data):
    counts = pd.read_csv(data / "spacer_counts.csv")
    assert counts.identity.nunique() == 36

    apply_style()
    fig, axes = plt.subplots(1, 3, figsize=(FULL_WIDTH_IN, 2.2), layout="constrained", sharey=True)
    for ax, (key, label) in zip(axes, SOURCE.items()):
        part = counts[counts.source == key].groupby(["label", "spacer"]).windows.sum()
        for cls, name, y in ((1, "promoter", 0.84), (0, "non-promoter", 0.76)):
            values = part[cls]
            assigned = values[values.index >= 0]
            share = assigned / assigned.sum()
            if cls == 1:
                bars = ax.bar(share.index, share.values, width=0.8, color=PROMOTER, zorder=2)
            else:
                (line,) = ax.plot(share.index, share.values, color=NON_PROMOTER, marker="o", ms=2.5, lw=1.0, zorder=3)
            text = f"{int(assigned.sum()):,} of {int(values.sum()):,} {name}".replace(",", r"\,")
            ax.text(0.04, y, text, fontsize=6.5, color=INK, va="center", transform=ax.transAxes)
        ax.axvline(17, ymax=0.68, color=INK, lw=0.5, ls=":", zorder=1)  # stops below the counts
        ax.set_xticks(np.arange(12, 23, 2))
        ax.set(xlim=(11.4, 22.6), ylim=(0, 0.45), xlabel="Spacer (bp)")
        ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
        ax.plot([0.04], [0.93], marker=SOURCE_MARKER[label], ms=3.5, color=INK, transform=ax.transAxes)
        ax.text(0.08, 0.93, label, fontsize=7, color=INK, va="center", transform=ax.transAxes)
    axes[0].set_ylabel("Share of assigned windows")
    fig.legend([bars, line], ["promoter", "non-promoter"], loc="outside upper right", ncol=2, fontsize=7)
    save(fig, "eligible_spacer_profile")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
