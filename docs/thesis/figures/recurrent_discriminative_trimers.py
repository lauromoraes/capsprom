"""Recurrent discriminative 3-mers of the historical harmonized scope (Template C).

Usage: python recurrent_discriminative_trimers.py [TOP_KMER_DIFFERENCES_CSV]
Input: top_kmer_differences.csv of the exploratory feature analysis
(configs/eda_intra_features.yaml), default below. Only training partitions and
k = 3 are read: one count per dataset, and no test data in an exploratory selection.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from plot_style import FULL_WIDTH_IN, GRID, INK, apply_style, save

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/eda/intra_strict_feature_exploration/top_kmer_differences.csv"
PROMOTER, NON_PROMOTER = "#00897B", "#8E5FC2"  # class-enrichment pair, spec Layer 3
TOP = 18


def recurrent_trimers(path, keep=lambda row: True):
    """(kmer, promoter-enriched count, non-promoter-enriched count), as in src/capsprom/eda/plots.py."""
    stats = defaultdict(list)
    datasets = set()
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            if row["k"] == "3" and row["split"] == "train" and keep(row):
                stats[row["kmer"]].append(float(row["difference"]))
                datasets.add(row["file"])
    ranked = sorted(
        ((kmer, len(v), sum(abs(x) for x in v) / len(v), sum(x > 0 for x in v)) for kmer, v in stats.items()),
        key=lambda item: (item[1], item[2]),
        reverse=True,
    )[:TOP]
    return [(kmer, up, count - up) for kmer, count, _, up in ranked], len(datasets)


def draw(rows, n_datasets, stem, height=3.3):
    assert rows and all(up + down <= n_datasets for _, up, down in rows)
    apply_style()
    fig, ax = plt.subplots(figsize=(FULL_WIDTH_IN, height), layout="constrained")
    y = range(len(rows))[::-1]
    kmers = [k for k, _, _ in rows]
    up = [u for _, u, _ in rows]
    down = [d for _, _, d in rows]
    # diverging: promoter-enriched counts to the right of zero, non-promoter-enriched to the left
    ax.barh(y, up, height=0.68, color=PROMOTER, label="more frequent in promoters")
    ax.barh(y, [-d for d in down], height=0.68, color=NON_PROMOTER, label="more frequent in non-promoters")
    for yi, u, d in zip(y, up, down):
        if u:
            ax.text(u + 0.3, yi, str(u), va="center", ha="left", fontsize=7, color=INK)
        if d:
            ax.text(-d - 0.3, yi, str(d), va="center", ha="right", fontsize=7, color=INK)
    ax.axvline(0, color=INK, linewidth=0.8)
    ax.set_yticks(list(y), [rf"\texttt{{{k}}}" for k in kmers])
    ax.set_xlim(-n_datasets, n_datasets)
    step = 5 if n_datasets > 15 else 2
    ticks = [t for t in range(-n_datasets, n_datasets + 1) if t % step == 0]
    ax.set_xticks(ticks, [str(abs(t)) for t in ticks])
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel(f"Datasets (training partition, of {n_datasets}) in which the 3-mer is among the 25 largest class differences")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=7)
    save(fig, stem)


def main():
    rows, n_datasets = recurrent_trimers(sys.argv[1] if len(sys.argv) > 1 else DEFAULT)
    draw(rows, n_datasets, "recurrent_discriminative_trimers")


if __name__ == "__main__":
    main()
