"""Composition covariates and homology redundancy of the eligible datasets (Template C).

Usage: python eligible_composition_redundancy.py [EDA_DIR]
Input: composition_separation.csv and redundancy.csv of the eligible-scope EDA
(configs/eda_eligible_scope_v1.yaml). AUROCs use training partitions only; group
sizes use every row, without reading sequence content of the test partition.
Eukaryotic rows show the published datasets.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from plot_style import FULL_WIDTH_IN, GRAY, GRID, INK, NAVY, SOURCE_MARKER, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_eligible_scope_v1"
SOURCE = {"cdbprom": "CDBProm", "cnnprom": "CNNProm", "ipro": "iPro-MP"}


def title(ax, letter, text):
    ax.set_title(rf"\textbf{{{letter}}}\quad {text}", loc="left", fontsize=9, color=NAVY)


def strips(ax, groups, column):
    """One dot per dataset, marker by source (hollow: sensitivity only), navy bar at the median."""
    rng = np.random.default_rng(1)
    for row, (_, frame) in enumerate(groups):
        y = len(groups) - 1 - row
        for _, item in frame.iterrows():
            source = SOURCE[item.dataset_id.split("-")[0]]
            ax.scatter(item[column], y + rng.uniform(-0.15, 0.15), s=11, marker=SOURCE_MARKER[source],
                       facecolor="white" if item.scope == "sensitivity" else INK, edgecolor=INK, linewidth=0.5, zorder=3)
        median = frame[column].median()
        ax.plot([median, median], [y - 0.32, y + 0.32], color=NAVY, lw=1.6, zorder=4)
    ax.set_yticks(range(len(groups))[::-1], [label for label, _ in groups])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, 1)
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)


def main(data):
    sep = pd.read_csv(data / "composition_separation.csv")
    red = pd.read_csv(data / "redundancy.csv")
    pub, rec, euk = (sep[sep.variant == v] for v in ("published", "reconstructed", "eukaryotic_published"))
    assert (len(pub), len(rec), len(euk)) == (36, 36, 5)

    apply_style()
    fig, (a, b) = plt.subplots(2, 1, figsize=(FULL_WIDTH_IN, 4.4), layout="constrained", height_ratios=[1.6, 1])
    strips(a, [
        ("GC, published", pub.assign(value=pub.auroc_gc)),
        ("GC, reconstructed", rec.assign(value=rec.auroc_gc)),
        ("coding fraction, published", pub.assign(value=pub.auroc_coding_fraction)),
        ("coding fraction, reconstructed", rec.assign(value=rec.auroc_coding_fraction)),
        ("GC, eukaryotic", euk.assign(value=euk.auroc_gc)),
        ("CpG o/e, eukaryotic", euk.assign(value=euk.auroc_cpg_observed_to_expected)),
    ], "value")
    a.axvline(0.5, color=GRAY, lw=0.8, ls=(0, (2, 2)))
    a.set_xlabel("AUROC of the raw covariate (dotted line: no separation)")
    title(a, "A", "Class separation by composition covariates")

    strips(b, [(label, red[red.variant == v]) for label, v in (
        ("published", "published"), ("reconstructed", "reconstructed"), ("eukaryotic", "eukaryotic_published"))],
        "expected_test_with_training_homolog_random_split")
    b.set_xlabel("Expected test fraction with a training homolog, random 80/20 split")
    title(b, "B", "Homology redundancy")

    handles = [plt.Line2D([], [], ls="", marker=SOURCE_MARKER[s], mfc=INK, mec=INK, ms=4, label=s) for s in SOURCE.values()]
    handles.append(plt.Line2D([], [], ls="", marker=SOURCE_MARKER["iPro-MP"], mfc="white", mec=INK, ms=4, label="iPro-MP, sensitivity only"))
    handles.append(plt.Line2D([], [], color=NAVY, lw=1.6, label="median"))
    fig.legend(handles=handles, loc="outside lower center", ncol=5, fontsize=7)
    save(fig, "eligible_composition_redundancy")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
