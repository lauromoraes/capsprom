"""Sequence logos of the eukaryotic promoter windows, one per dataset (Template C).

Usage: python eligible_eukaryotic_logos.py [DATA_DIR]
Input: positional_profile.csv of scripts/run_eukaryotic_profile.py, promoter windows of the
training partitions of the five eukaryotic datasets; no test row is read.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from eligible_positional_signal import glyph
from plot_style import FULL_WIDTH_IN, GRAY, GRID, INK, RED, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_eukaryotic_profile_v1"
DATASETS = {
    "Human_non_tata": "Human non-TATA",
    "Mouse_tata": "Mouse TATA",
    "Mouse_non_tata": "Mouse non-TATA",
    "Arabidopsis_tata": "Arabidopsis TATA",
    "Arabidopsis_non_tata": "Arabidopsis non-TATA",
}
LO, HI = -40, 10


def main(data):
    profile = pd.read_csv(data / "positional_profile.csv")
    assert profile.dataset_id.nunique() == 5

    apply_style()
    fig, rows = plt.subplots(5, 1, figsize=(FULL_WIDTH_IN, 3.9), layout="constrained", sharex=True)
    for ax, (key, label) in zip(rows, DATASETS.items()):
        part = profile[(profile.dataset_id == f"cnnprom-eukaryotic-{key}") & profile.position.between(LO, HI)]
        ax.axvspan(-32.5, -23.5, color="#EDF0F3", lw=0, zorder=0)
        for _, r in part.iterrows():
            heights = {n: r[n] * r.information_bits for n in "ACGT"}
            base = 0.0
            for n in sorted(heights, key=heights.get):  # tallest letter on top
                glyph(ax, n, r.position, base, heights[n])
                base += heights[n]
        ax.axvline(0, ymin=0.9, color=RED, lw=1.0, zorder=1)  # tick above the letters (spec: TSS tick)
        ax.set(xlim=(LO - 0.6, HI + 0.6), ylim=(0, 1.15), yticks=[0, 0.5, 1.0])
        ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
        windows = f"{int(part.windows.iloc[0]):,}".replace(",", r"\,")
        ax.text(-22, 1.0, rf"{label} ({windows} windows)", fontsize=7,  # clear of the TATA band and the TSS
                color=INK, va="center")
    rows[0].text(-28, 1.17, "TATA", ha="center", va="bottom", fontsize=7, color=GRAY)
    rows[0].text(0.5, 1.17, "TSS", fontsize=7, color=RED, va="bottom")
    rows[2].set_ylabel("Information (bits)")
    rows[-1].set_xlabel("Position relative to the TSS (bp)")
    save(fig, "eligible_eukaryotic_logos")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
