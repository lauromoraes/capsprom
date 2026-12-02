"""Shared matplotlib style for thesis data charts (specs/thesis_figure_spec.md, Template C).

Fonts come from LaTeX (text.usetex with lmodern), so labels and math match the thesis.
Palette hex values match schematic_svg.py and preamble/figure_styles.tex.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

MM = 1 / 25.4
FULL_WIDTH_IN = 150 * MM
HALF_WIDTH_IN = 72 * MM

INK, GRAY, MUTED, GRID = "#1E2833", "#4E5B68", "#6B7784", "#DDE3E8"
NAVY, ORANGE, PURPLE, RED, TEAL = "#1F3B5C", "#C25E12", "#6A4C93", "#9B2C2C", "#1F7A70"
# Layer 3 of the spec: color follows the model, never its rank in a chart.
MODEL = {
    "tuned CapsProm": "#C25E12",
    "CapsProm reference": "#E59A5C",
    "CNNProm": "#1F5F9E",
    "parameter-matched CNN": "#5AA3D6",
    "tuned CNN": "#5AA3D6",
    "classical baselines": "#2E8B57",
    "A-CapsProm": "#D46FA8",
    "SparseCapsProm": "#D46FA8",
}
SOURCE_MARKER = {"CNNProm": "o", "CDBProm": "s", "iPro-MP": "^", "GraphPro": "D", "Bhandari": "v"}
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
SEQUENTIAL = LinearSegmentedColormap.from_list("thesis_seq", ["#EDF0F3", NAVY])
# Diverging around zero: negative toward the second model (blue), positive toward CapsProm.
DIVERGING = LinearSegmentedColormap.from_list("thesis_div", [MODEL["CNNProm"], "#E6E8EB", MODEL["tuned CapsProm"]], N=257)  # odd N: exact gray at 0

HERE = Path(__file__).resolve().parent


def apply_style():
    plt.rcParams.update({
        "text.usetex": True,
        "text.latex.preamble": r"\usepackage[T1]{fontenc}\usepackage{lmodern}\usepackage{amsmath}",
        "font.family": "serif",
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "legend.fontsize": 7,
        "axes.edgecolor": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.prop_cycle": matplotlib.cycler(color=[INK]),  # colors come from MODEL, never a cycle
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.6,
        "lines.linewidth": 1.0,
        "grid.color": GRID,
        "grid.linewidth": 0.4,
        "legend.frameon": False,
        "pdf.fonttype": 42,
        "savefig.bbox": "standard",  # keep the declared printed width
    })


def save(fig, stem, directory=HERE):
    """Write <stem>.pdf at its declared size; the PDF is what LaTeX includes."""
    path = Path(directory) / f"{stem}.pdf"
    fig.savefig(path)
    print(f"wrote {path}")
    return path


if __name__ == "__main__":
    # Self-check: render a sample chart and confirm the printed width.
    import tempfile

    apply_style()
    fig, ax = plt.subplots(figsize=(FULL_WIDTH_IN, 2.0), layout="constrained")
    ax.plot([1, 2, 3], [0.61, 0.70, 0.74], marker="o", color=MODEL["tuned CapsProm"], label="tuned CapsProm")
    ax.plot([1, 2, 3], [0.58, 0.66, 0.69], marker="s", linestyle="--", color=MODEL["CNNProm"], label="CNNProm")
    ax.set_xlabel("Epoch")
    ax.set_ylabel(r"MCC, $\Delta_d$")
    ax.legend()
    with tempfile.TemporaryDirectory() as tmp:
        out = save(fig, "plot_style_selfcheck", tmp)
        assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
        assert out.stat().st_size > 0
        assert matplotlib.colors.to_hex(DIVERGING(0.5)) == "#e6e8eb"  # neutral midpoint
    print("plot_style self-check passed")
