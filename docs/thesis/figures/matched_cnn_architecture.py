"""Parameter-matched CNN of a CapsProm configuration (rule D3), in the series style.

Row 1 repeats the tuned CapsProm figure with scalar maps in place of the primary capsules;
row 2 is the CNNProm head with the dense width that matches the parameter count. Panel B maps
the CapsProm layers to the CNN layers and counts the parameters on the reference architecture
with the arithmetic of CapsProm, CnnPromLayered and matched_cnn() (src/capsprom/models/).

Usage: python matched_cnn_architecture.py [talk figure folder]
"""
import ast
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SLIDES = Path(sys.argv[1]) if len(sys.argv) > 1 else None  # talk folder: also write the slide version there
sys.path.insert(0, str(HERE))
from architecture_series import *  # noqa: E402,F403

# ---------------------------------------------------------------- counts on the reference architecture
src = REPO / "src" / "capsprom" / "models" / "capsprom.py"
cls = next(n for n in ast.parse(src.read_text(encoding="utf-8")).body
           if isinstance(n, ast.ClassDef) and n.name == "CapsPromConfig")
R = {s.target.id: ast.literal_eval(s.value) for s in cls.body if isinstance(s, ast.AnnAssign) and s.value is not None}
C, k, types, d_in, kp, s = (R[a] for a in ("convolution_filters", "convolution_kernel", "primary_channels",
                                            "primary_dim", "primary_kernel", "primary_stride"))
d_out, L = R["output_dim"], 81
P = (L - k + 1 - kp) // s + 1
N = types * P
stem = C * (4 * k + 1)
second = types * d_in * (C * kp + 1)
votes = N * 2 * d_in * d_out
caps_total = stem + second + votes  # decoder disabled, no class bias (reference)


def cnn_total(width):
    return stem + second + (types * d_in * P + 1) * width + 2 * width + 2


per_unit = types * d_in * P + 3
estimate = max(1, round((caps_total - cnn_total(1)) / per_unit) + 1)
WIDTH = min({max(1, estimate - 1), estimate, estimate + 1}, key=lambda w: (abs(cnn_total(w) - caps_total), w))
CNN_TOTAL = cnn_total(WIDTH)
DIFF = (CNN_TOTAL - caps_total) / caps_total
assert (P, N, caps_total, WIDTH, CNN_TOTAL) == (33, 1056, 869_888, 32, 869_986), (P, N, caps_total, WIDTH, CNN_TOTAL)
assert abs(DIFF) <= 0.05


def overview(top, trace=True, note=False):
    cy1, cy2 = top + 44, top + 150
    xr, _ = dna_input(14, cy1 - 30)
    shape(46, cy1 + 40, "$x$: 4 × $L$")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shape(xr + 87, cy1 + 40, "$C$ × $L$′")
    x = xr + 102
    chip(x + 6, cy1, 44, ["conv", "ReLU"])
    for i in range(4):  # the same tensor as the primary capsules, now scalar maps
        cells(x + 56 + i * 9, cy1 - 20, 1, 8, 5)
    text(x + 92, cy1 + 4, "…", size=T, color=GRAY)
    mt(x + 64, cy1 + 40, "$N$ × $d$_{in}", size=T, anchor="end", color=GRAY)
    arrows(cy1, (xr - 4, xr), (xr + 66, xr + 72), (x, x + 6), (x + 50, x + 56))
    poly([(x + 74, cy1 + 22), (x + 74, cy1 + 50), (16, cy1 + 50), (16, cy2), (28, cy2)], NAVY, 1.3)
    h = chip(28, cy2, 84, ["flatten, dense", "ReLU"])
    if trace:  # the one free choice of rule D3, traced in ink
        rect(25, cy2 - h / 2 - 3, 90, h + 6, fill="none", stroke=INK, sw=1.2, rx=11)
    cells(124, cy2 - 18, 1, 6)
    text(127, cy2 + 40, "matched width", size=T, anchor="middle", color=GRAY)
    chip(140, cy2, 50, ["sigmoid"])
    score_bars(200, cy2, 64)
    text(232, cy2 + 40, "2 scores in [0, 1]", size=T, anchor="middle", color=GRAY)
    arrows(cy2, (112 + 3 * trace, 124), (130, 140), (190, 198))
    if note:
        text(388, cy2 + 4, "replaces votes, routing", size=T, anchor="end", color=MUTED, style="italic")
        text(388, cy2 + 18, "and class capsules", size=T, anchor="end", color=MUTED, style="italic")
    return cy2 + 50


def table(y0):
    """Two lines per layer: name and counts, then the CapsProm layer -> its CNN counterpart."""
    rows = [("Stem convolution", f"{C} filters, width {k}  →  the same", stem, stem),
            ("Primary convolution", f"{types}·{d_in} filters, width {kp}, stride {s}, squash  →  the same with ReLU",
             second, second),
            ("Votes, routing, class capsules", f"{N:,} × 2 vote matrices of {d_in} × {d_out}  →  dense {WIDTH}, ReLU; 2 sigmoid outputs",
             votes, CNN_TOTAL - stem - second)]
    text(20, y0, "Layer", size=TB, weight="bold")
    text(330, y0, "CapsProm", size=TB, anchor="end", weight="bold")
    text(386, y0, "CNN", size=TB, anchor="end", weight="bold")
    add(f'<line x1="18" y1="{y0 + 5}" x2="388" y2="{y0 + 5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
    y = y0 + 18
    for name, change, a, b in rows:
        text(20, y, name, size=TB)
        text(330, y, f"{a:,}", size=TB, anchor="end", color=GRAY)
        text(386, y, f"{b:,}", size=TB, anchor="end", color=GRAY)
        mt(28, y + 12, change, size=TB, color=GRAY)
        y += 30
    add(f'<line x1="18" y1="{y - 13}" x2="388" y2="{y - 13}" stroke="{BOX_LINE}" stroke-width="0.6"/>')
    text(20, y, "Total parameters", size=TB, weight="bold")
    text(330, y, f"{caps_total:,}", size=TB, anchor="end", weight="bold")
    text(386, y, f"{CNN_TOTAL:,}", size=TB, anchor="end", weight="bold")
    return y + 4



if SLIDES:
    H = 220
    begin(W, H, "Parameter-matched CNN architecture")
    overview(10)
    save(SLIDES, "matched_cnn_architecture_slide", W, H, "Parameter-matched CNN architecture")

H = 410
begin(W, H, "Parameter-matched CNN architecture")
panel(6, 232, "A", "Architecture, derived from each tuned CapsProm", width=W - 20)
overview(26)
panel(240, 404, "B", "Layer by layer, on the reference architecture", width=W - 20)
end = table(274)
text(20, end + 14, f"dense width chosen as the closest total; {DIFF * 100:+.2f} % here, at most ±5 % by rule",
     size=TB, color=MUTED, style="italic")
save(HERE, "matched_cnn_architecture", W, H, "Parameter-matched CNN architecture")
