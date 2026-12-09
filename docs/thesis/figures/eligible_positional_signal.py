"""Positional information and consensus matches of the eligible prokaryotic datasets (Template C).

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

from plot_style import FULL_WIDTH_IN, GRAY, GRID, INK, MUTED, NAVY, RED, SOURCE_MARKER, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_eligible_scope_v1"
PROMOTER, NON_PROMOTER = "#00897B", "#8E5FC2"  # class-enrichment pair, spec Layer 3
SOURCE = {"cdbprom": "CDBProm", "cnnprom": "CNNProm", "ipro": "iPro-MP"}
SHADE = {"CDBProm": INK, "CNNProm": GRAY, "iPro-MP": MUTED}


def title(ax, letter, text):
    ax.set_title(rf"\textbf{{{letter}}}\quad {text}", loc="left", fontsize=9, color=NAVY)


def main(data):
    profile = pd.read_csv(data / "positional_profile.csv")
    motifs = pd.read_csv(data / "motif_matches.csv")
    motifs = motifs[motifs.variant == "published"]
    assert motifs.identity.nunique() == 36

    apply_style()
    fig, (a, b) = plt.subplots(1, 2, figsize=(FULL_WIDTH_IN, 2.6), layout="constrained", width_ratios=[1.6, 1])
    for lo, hi, name in ((-40, -30, r"$-35$"), (-15, -5, r"$-10$")):
        a.axvspan(lo - 0.5, hi + 0.5, color="#EDF0F3", lw=0)
        a.text((lo + hi) / 2, 0.39, name, ha="center", va="bottom", fontsize=7, color=GRAY)
    for key, label in SOURCE.items():
        rows = profile[profile.source == key]
        a.plot(rows.position, rows.information_bits, color=SHADE[label], marker=SOURCE_MARKER[label],
               markevery=10, ms=3.5, label=label)
    a.axvline(0, color=RED, lw=0.8)
    a.text(0.8, 0.39, "TSS", fontsize=7, color=RED, va="bottom")
    a.set(xlim=(-60, 20), ylim=(0, 0.42), xlabel="Position relative to the TSS (bp)", ylabel="Information content (bits)")
    a.yaxis.grid(True, color=GRID)
    a.set_axisbelow(True)
    a.legend(loc="upper left", bbox_to_anchor=(0, 0.88), fontsize=7, handlelength=1.6)  # below the -35 label
    title(a, "A", "Positional information of promoter windows")

    rng = np.random.default_rng(0)
    for column, motif in enumerate(("minus_10", "minus_35")):
        for offset, label, color in ((-0.17, 1, PROMOTER), (0.17, 0, NON_PROMOTER)):
            rows = motifs[(motifs.motif == motif) & (motifs.label == label)]
            for key, src in SOURCE.items():
                part = rows[rows.dataset_id.str.startswith(key)]
                x = column + offset + rng.uniform(-0.06, 0.06, len(part))  # jitter only separates dots
                b.scatter(x, part.fraction_within_one, s=9, marker=SOURCE_MARKER[src], facecolor=color,
                          edgecolor="white", linewidth=0.3, zorder=3)
            median = rows.fraction_within_one.median()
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
