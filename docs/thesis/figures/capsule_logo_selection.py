"""Selection of capsule-unit sequence logos of the tuned CapsProm, with both controls (Template C).

Usage: python capsule_logo_selection.py [READOUT_DIR] [OUT_DIR]
Input: the logo list and the per-unit matrices of the capsule internals reading, on promoter
windows of the fold-training partitions; no test row is read.

Selection rule, applied here and not by hand: among the units of the tuned CapsProm with at
least ten windows on real promoters, excluding the RegulonDB-derived E. coli sigma70 units and
those the list flags as identical or similar to another unit of the same network, take the
units that matched in the most of the 15 fits, at most one per dependency cluster, ties broken
by the list's own rank. The first three of the stem and the first three of the primary capsules
are drawn. The rule was written after the complete atlas had been looked at, so it is stated in
full rather than called preregistered; it selects the most reproducible units, not typical ones.

The E. coli sigma70 units are excluded explicitly, although the ten-window rule already drops
all three (9, 1 and 1 windows): any figure holding them is written outside git until the owner
says otherwise (R-939), and this one is tracked.

Beside the PDF the script writes capsule_logo_selection_units.csv, which identifies every drawn
unit for the traceability appendix.
"""
import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from eligible_positional_signal import glyph
from plot_style import FULL_WIDTH_IN, GRAY, GRID, INK, NAVY, apply_style, save

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "outputs/remote_snapshots/explainability_xa1_v1_recompute_v1"
HELD_IN_OUTPUTS = "cnnprom-ecoli-sigma70"
CONDITIONS = {"real": "Trained weights,\nreal promoters", "c1": "Randomized weights,\nreal promoters",
              "c2": "Trained weights,\nshuffled promoters"}
PANELS = [("s", "A", "Stem maps"), ("p", "B", "Primary capsules")]
# Identifies every drawn unit for the traceability appendix, which the figure itself leaves out.
TRACE = ["pair", "model", "dataset", "seed", "fold", "unit", "matched_fits", "dependency_cluster",
         "windows_real", "windows_c1", "windows_c2", "sha256_real", "sha256_c1", "sha256_c2"]
# The units the rule returns, so a changed reading cannot be drawn under the same caption.
EXPECTED = {
    "s": [("ipro-mp-16-shigella-flexneri-5a-m90t.orig-common-v1", "234"),
          ("ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1", "48"),
          ("ipro-mp-21-thermococcus-kodakarensis-kod1.orig-common-v1", "103")],
    "p": [("ipro-mp-03-burkholderia-cenocepacia-j2315.orig-common-v1", "0"),
          ("ipro-mp-17-sinorhizobium-meliloti-1021.orig-common-v1", "12"),
          ("cdbprom-pseudonomas-aeruginosa.orig-common-v1", "10")],
}
ORGANISM = {
    "ipro-mp-16-shigella-flexneri-5a-m90t.orig-common-v1": ("S. flexneri", "5a M90T"),
    "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1": ("P. putida", "KT2440"),
    "ipro-mp-21-thermococcus-kodakarensis-kod1.orig-common-v1": ("T. kodakarensis", "KOD1"),
    "ipro-mp-03-burkholderia-cenocepacia-j2315.orig-common-v1": ("B. cenocepacia", "J2315"),
    "ipro-mp-17-sinorhizobium-meliloti-1021.orig-common-v1": ("S. meliloti", "1021"),
    "cdbprom-pseudonomas-aeruginosa.orig-common-v1": ("P. aeruginosa", ""),
}


def select(units, pair):
    """The selection rule of the docstring, as code."""
    eligible = [u for u in units
                if u["pair"] == pair and u["model"] == "tuned_capsprom"
                and int(u["windows_real"]) >= 10 and HELD_IN_OUTPUTS not in u["dataset"]
                and not u["identical_to_rank"] and not u["similar_same_network_rank"]]
    eligible.sort(key=lambda u: (-int(u["matched_fits"]), int(u["rank"])))
    chosen, clusters = [], set()
    for unit in eligible:
        if unit["dependency_cluster"] in clusters:
            continue
        clusters.add(unit["dependency_cluster"])
        chosen.append(unit)
    assert [(u["dataset"], u["unit"]) for u in chosen[:3]] == EXPECTED[pair], pair
    return chosen[:3]


def logo(ax, ppm, ic, windows, width):
    ax.set(xlim=(0.4, width + 0.6), ylim=(0, 2.34), yticks=[0, 1, 2])  # headroom for the count
    ax.set_xticks([1, *range(5, width + 1, 5)])
    ax.tick_params(length=2, pad=1.5, labelsize=7)
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    for position in range(width):
        base = 0.0
        for column in np.argsort(ppm[position]):  # tallest letter on top
            glyph(ax, "ACGT"[column], position + 1, base, ppm[position, column] * ic[position])
            base += ppm[position, column] * ic[position]
    ax.text(0.99, 0.985, rf"$n={windows}$", transform=ax.transAxes, ha="right", va="top",
            fontsize=7, color=GRAY)


def main(readout, out):
    with open(readout / "xa1_logo_list.csv", encoding="utf-8") as handle:
        units = list(csv.DictReader(handle))

    apply_style()
    drawn = []
    fig = plt.figure(figsize=(FULL_WIDTH_IN, 3.95))
    for index, (pair, letter, title) in enumerate(PANELS):
        top, bottom = (0.900, 0.545) if index == 0 else (0.415, 0.060)
        grid = fig.add_gridspec(3, 3, left=0.185, right=0.995, top=top, bottom=bottom,
                                hspace=0.30, wspace=0.09)
        fig.text(0.004, top + 0.072, letter, fontsize=10, fontweight="bold", color=NAVY, va="center")
        fig.text(0.040, top + 0.072, title, fontsize=9, fontweight="bold", color=NAVY, va="center")
        for row, unit in enumerate(select(units, pair)):
            drawn.append({"panel": letter, **{key: unit[key] for key in TRACE}})
            genus, strain = ORGANISM[unit["dataset"]]
            axes = [fig.add_subplot(grid[row, column]) for column in range(3)]
            box = axes[0].get_position()
            fig.text(0.004, (box.y0 + box.y1) / 2,
                     rf"\textit{{{genus}}}" + (f"\n{strain}" if strain else "") + f"\nunit {unit['unit']}",
                     fontsize=7.5, color=INK, va="center", linespacing=1.5)
            for ax, condition in zip(axes, CONDITIONS):
                with np.load(readout / unit["job_folder"] / f"{condition}.npz") as arrays:
                    ppm, ic, windows = (arrays[f"{pair}_{key}"][int(unit["unit"])]
                                        for key in ("ppm", "ic", "windows"))
                assert int(windows) == int(unit[f"windows_{condition}"]), (unit["unit"], condition)
                logo(ax, ppm, ic, int(windows), len(ic))
                if ax is not axes[0]:
                    ax.set_yticklabels([])
                if row == 0:
                    ax.set_title(CONDITIONS[condition], fontsize=7.5, color=INK, pad=4,
                                 linespacing=1.5)
                if row < 2:
                    ax.set_xticklabels([])
                elif ax is axes[1]:
                    ax.set_xlabel("Position in the window (bp)", fontsize=7.5, labelpad=1)
            axes[0].set_ylabel("bits", fontsize=7.5, labelpad=2)
    save(fig, "capsule_logo_selection", out)
    with open(out / "capsule_logo_selection_units.csv", "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["panel", *TRACE])
        writer.writeheader()
        writer.writerows(drawn)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(Path(args[0]) if args else DEFAULT, Path(args[1]) if len(args) > 1 else Path(__file__).parent)
