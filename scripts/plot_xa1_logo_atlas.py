"""Atlas of the capsule internals reading (XA1) sequence logos: every unit of the contract's list (R-938).

Usage: python scripts/plot_xa1_logo_atlas.py [READOUT_DIR] [OUT_DIR]
Writes one PDF per group under outputs/reports/ (ignored by git). The E. coli units go to their own PDF and stay out of git (R-939).
"""
import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs/thesis/figures"))
from eligible_positional_signal import glyph  # noqa: E402
from plot_style import GRAY, GRID, INK, MM, NAVY, RED, apply_style  # noqa: E402

READOUT = ROOT / "outputs/remote_snapshots/explainability_xa1_v1_recompute_v1"
OUT = ROOT / "outputs/reports/xa1_logo_atlas"
HELD_IN_OUTPUTS = "cnnprom-ecoli-sigma70"
GROUPS = {
    ("s", "tuned_capsprom"): ("stem_tuned_capsprom", "Stem maps of the tuned CapsProm"),
    ("s", "matched_cnn"): ("stem_matched_cnn", "Stem maps of the parameter-matched CNN"),
    ("p", "tuned_capsprom"): ("primary_tuned_capsprom", "Primary capsule lengths of the tuned CapsProm"),
    ("p", "matched_cnn"): ("primary_matched_cnn", "Second-layer filter groups of the parameter-matched CNN"),
}
CONDITIONS = {
    "real": "Trained weights, real promoters",
    "c1": "Randomized weights, real promoters",
    "c2": "Trained weights, shuffled promoters",
}
SOURCE = {"cnnprom": "CNNProm", "cdbprom": "CDBProm", "ipro": "iPro-MP"}
NOTE = (
    r"Letter height: information content in bits against a uniform background; every panel uses the same 0--2 bit axis. "
    r"$n$: windows behind the logo (at most 500). Shaded panels with a dagger have $n<10$: their height must not be "
    r"compared with other panels, because chance raises it and the pseudocount (0.25 per base) lowers it. Randomized weights: "
    r"stem and primary weights only. Shuffled promoters keep the dinucleotide counts. A similar logo on shuffled "
    r"promoters is expected: it shows the unit's own sequence preference, not enrichment in promoters. The threshold "
    r"lets about 1\% of shuffled promoters pass, so $n$ on real promoters close to $n$ on shuffled promoters means that "
    r"the unit does not respond more often to real promoters. Each logo shows what the unit responds to in the model, on training promoters of one "
    r"fold; it is not evidence of a biological motif."
)
ROWS = 9


def dataset_label(dataset):
    """`ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1` -> organism in italics, strain, source study."""
    words = dataset.split(".")[0].split("-")
    source = SOURCE[words.pop(0)]
    if source == "iPro-MP":
        words = words[2:]
    if words == ["ecoli", "sigma70"]:
        return r"\textit{Escherichia coli} $\sigma^{70}$", source
    for rank in ("subsp", "pv"):
        if rank in words:
            del words[words.index(rank):words.index(rank) + 2]
    genus = words[0].capitalize().replace("Mycrobacterium", "Mycobacterium")  # spelling of the source files
    if words[1:2] == ["sp"]:
        name, strain = rf"\textit{{{genus}}} sp.", words[2:]
    else:
        name, strain = rf"\textit{{{' '.join([genus, *words[1:2]])}}}", words[2:]
    text = " ".join(strain).upper().replace("81 176", "81-176").replace("5A M90T", "5a M90T")
    return f"{name} {text}".strip(), source


def draw(ax, ppm, ic, windows):
    width = len(ic)
    ax.set(xlim=(0.4, width + 0.6), ylim=(0, 2.0), yticks=[0, 1, 2])
    ax.set_xticks([1, *range(5, width + 1, 5)])
    ax.tick_params(length=2, pad=1.5, labelsize=6)
    if windows == 0:
        ax.set_facecolor("#EDF0F3")
        ax.text(0.5, 0.5, "no windows", transform=ax.transAxes, ha="center", va="center", color=RED)
        return
    if windows < 10:
        ax.set_facecolor("#EDF0F3")
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    for position in range(width):
        base = 0.0
        for column in np.argsort(ppm[position]):  # tallest letter on top
            height = ppm[position, column] * ic[position]
            glyph(ax, "ACGT"[column], position + 1, base, height)
            base += height
    ax.text(1, 1.03, rf"$n={windows}$" + (r"\,\textsuperscript{\dag}" if windows < 10 else ""),
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=RED if windows < 10 else INK)


def row_label(row):
    organism, source = dataset_label(row["dataset"])
    start = float(row["median_start"])
    lines = [organism, f"{source}; seed {row['seed']}, fold {row['fold']}",
             f"unit {row['unit']}; matched in {row['matched_fits']} of 15 fits",
             f"median window start: {start:.0f} (positions 0--80)",
             f"rank {row['rank']} in its dependency cluster"]
    if row["identical_to_rank"]:
        lines.append(f"identical to rank {row['identical_to_rank'].replace(';', ', ')} of the cluster")
    elif row["similar_same_network_rank"]:
        lines.append(f"similar to rank {row['similar_same_network_rank'].replace(';', ', ')}, same network")
    return lines


def page(rows, readout, title, number, total):
    fig, axes = plt.subplots(ROWS, 3, figsize=(210 * MM, 297 * MM), squeeze=False)
    fig.subplots_adjust(left=0.32, right=0.965, top=0.915, bottom=0.1, hspace=0.62, wspace=0.13)
    fig.text(0.04, 0.965, rf"\textbf{{{title}}}", fontsize=11, color=NAVY, va="center")
    fig.text(0.965, 0.965, f"{number} / {total}", ha="right", va="center", color=GRAY)
    for column, heading in enumerate(CONDITIONS.values()):
        box = axes[0, column].get_position()
        fig.text(box.x0, 0.937, heading, fontsize=7, color=INK)
    for index, line in enumerate(axes):
        if index >= len(rows):
            for ax in line:
                ax.remove()
            continue
        row = rows[index]
        box = line[0].get_position()
        for k, text in enumerate(row_label(row)):
            fig.text(0.04, box.y1 - k * 0.0118, text, va="top", fontsize=7 if k == 0 else 6.5, color=INK if k == 0 else GRAY)
        for ax, condition in zip(line, CONDITIONS):
            with np.load(readout / row["job_folder"] / f"{condition}.npz") as arrays:
                values = [arrays[f"{row['pair']}_{key}"][int(row["unit"])] for key in ("ppm", "ic", "windows")]
            assert int(values[2]) == int(row[f"windows_{condition}"]), (row["dataset"], row["unit"], condition)
            draw(ax, values[0], values[1], int(values[2]))
            if ax is not line[0]:
                ax.set_yticklabels([])
        line[0].set_ylabel("bits", fontsize=7, labelpad=2)
    for ax in axes[len(rows) - 1]:
        ax.set_xlabel("Position in the window (bp)", fontsize=7, labelpad=1)
    fig.text(0.04, 0.043, rf"\parbox{{190mm}}{{{NOTE}}}", fontsize=6.5, color=GRAY, va="center")
    return fig


def main(readout, out):
    with open(readout / "xa1_logo_list.csv", encoding="utf-8") as handle:
        units = list(csv.DictReader(handle))
    out.mkdir(parents=True, exist_ok=True)
    apply_style()
    jobs = [(stem, title, [u for u in units if (u["pair"], u["model"]) == key and HELD_IN_OUTPUTS not in u["dataset"]])
            for key, (stem, title) in GROUPS.items()]
    jobs.append(("ecoli_sigma70_outputs_only", r"Primary capsule lengths of the tuned CapsProm, \textit{E. coli} $\sigma^{70}$",
                 [u for u in units if HELD_IN_OUTPUTS in u["dataset"]]))
    assert sum(len(rows) for _, _, rows in jobs) == len(units) == 258
    for stem, title, rows in jobs:
        pages = [rows[i:i + ROWS] for i in range(0, len(rows), ROWS)]
        with PdfPages(out / f"{stem}.pdf") as pdf:
            for number, part in enumerate(pages, 1):
                fig = page(part, readout, title, number, len(pages))
                pdf.savefig(fig)
                plt.close(fig)
        print(f"{stem}.pdf: {len(rows)} units, {len(pages)} pages", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else READOUT, Path(sys.argv[2]) if len(sys.argv) > 2 else OUT)
