"""CNNProm as implemented (CnnPromLayered): symbolic overview (panel A) and the Table 2 rows (panel B).

First figure of the architecture series; it fixes the series style: tensors as cell columns,
operations as rounded chips, the DNA window as a tinted sequence over its one-hot matrix, text
at slide scale (11.5 units print at about 11.4 pt on a 140 mm Beamer frame).
Shapes and parameter counts are computed from the layer rows with the arithmetic of
`CnnPromLayeredConfig` and checked against specs/cnnprom_published_architecture_baseline.md.

Usage: python cnnprom_architecture.py [talk figure folder]
Writes cnnprom_architecture.{svg,pdf} (panels A and B) here and, given a talk folder, cnnprom_architecture_slide.{svg,pdf} (A) there.
"""
import ast
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SLIDES = Path(sys.argv[1]) if len(sys.argv) > 1 else None  # talk folder: also write the slide version there
sys.path.insert(0, str(HERE))
from schematic_svg import *  # noqa: E402,F403

T = 11.5  # every label: the slide floor at this canvas width
W = 400
TB = 9.5  # table of panel B: thesis only, 10 pt at 150 mm
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
SEQ = "TTGACAAT"

# ---------------------------------------------------------------- shapes from the model code
src = REPO / "src" / "capsprom" / "models" / "cnnprom.py"
cls = {n.name: n for n in ast.parse(src.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)}
defaults = {s.target.id: ast.literal_eval(s.value) for s in cls["CnnPromLayeredConfig"].body
            if isinstance(s, ast.AnnAssign) and s.value is not None}
DENSE = defaults["dense_units"]
assert (DENSE, defaults["input_channels"]) == (128, 4), defaults


def shape_and_params(layers, length):
    """Output positions and trainable parameters, as CnnPromLayered builds them (stride 1)."""
    positions, channels, params = length, 4, 0
    for filters, kernel, pool in layers:
        params += filters * (channels * kernel + 1)
        positions = positions - kernel + 1
        if pool:
            positions //= pool
        channels = filters
    params += channels * positions * DENSE + DENSE + DENSE * 2 + 2
    return channels, positions, params


ROWS = [  # collection, window, layers (filters, width, pooling); expected (C, L', parameters) from the spec
    ("usual architecture¹", 81, [(200, 21, 2)], (200, 30, 785_386)),
    ("usual architecture¹", 251, [(200, 21, 2)], (200, 115, 2_961_386)),
    ("*E. coli* σ70", 81, [(100, 7, 0), (150, 21, 12)], (150, 4, 395_236)),
    ("*B. subtilis*", 81, [(100, 15, 2), (250, 17, 2)], (250, 8, 687_736)),
    ("human non-TATA", 251, [(300, 21, 231)], (300, 1, 64_286)),
    ("mouse TATA", 251, [(200, 21, 6)], (200, 38, 990_186)),
    ("mouse non-TATA", 251, [(100, 15, 2), (250, 21, 2)], (250, 49, 2_099_736)),
    ("*Arabidopsis* TATA", 251, [(200, 21, 4)], (200, 57, 1_476_586)),
    ("*Arabidopsis* non-TATA", 251, [(200, 21, 2)], (200, 115, 2_961_386)),
]
for name, length, layers, expected in ROWS:
    assert shape_and_params(layers, length) == expected, (name, shape_and_params(layers, length), expected)


def tint(c, a=0.25):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(round(255 - (255 - v) * a) for v in (r, g, b))


def dna_input(x, y, cell=8, kernel=3):
    """Sequence row (25 % tints, ink letters) over its one-hot matrix; one kernel window traced in ink."""
    for i, b in enumerate(SEQ):
        rect(x + i * cell, y, cell, cell + 2, fill=tint(NUC[b]), stroke="#FFFFFF", sw=0.5, rx=0)
        text(x + i * cell + cell / 2, y + cell - 0.3, b, size=8, anchor="middle", weight="bold")
    oy = y + cell + 6
    for r, b in enumerate("ACGT"):
        for i, s in enumerate(SEQ):
            rect(x + i * cell, oy + r * cell, cell, cell, fill=NUC[b] if s == b else "#FFFFFF",
                 stroke=PANEL_LINE, sw=0.5, rx=0)
    rect(x - 0.8, oy - 0.8, kernel * cell + 1.6, 4 * cell + 1.6, fill="none", stroke=INK, sw=1.2, rx=1)
    text(x + len(SEQ) * cell + 2, oy + 2 * cell + 3, "…", size=T, color=GRAY)
    return x + len(SEQ) * cell + 14, oy + 2 * cell


def cells(x, y, cols, rows, size=6):
    for i in range(cols):
        for j in range(rows):
            rect(x + i * size, y + j * size, size, size, fill=L_GRAY, stroke=BOX_LINE, sw=0.5, rx=0)


def chip(x, cy, w, rows):
    h = 8 + 13 * len(rows)
    rect(x, cy - h / 2, w, h, fill="#FFFFFF", stroke=BOX_LINE, rx=h / 2 if len(rows) == 1 else 9)
    for k, r in enumerate(rows):
        text(x + w / 2, cy - h / 2 + 15.5 + 13 * k, r, size=T, anchor="middle")


def overview(y0):
    """Panel A content; y0 is the top of the drawing area. Returns its bottom."""
    xr, cy = dna_input(14, y0 + 30)
    mt(46, cy + 40, "$x$: 4 × $L$", size=T, anchor="middle", color=GRAY)
    chip(xr, cy, 66, ["conv, ReLU", "max pool"])
    cells(xr + 72, cy - 24, 5, 8)
    mt(xr + 87, cy + 40, "$C$ × $L$′", size=T, anchor="middle", color=GRAY)
    # bracket over the repeated block
    bx0, bx1 = xr, xr + 102
    add(f'<path d="M{bx0},{cy - 32} v-5 H{bx1} v5" fill="none" stroke="{GRAY}" stroke-width="1"/>')
    text((bx0 + bx1) / 2, cy - 42, "1 or 2 blocks", size=T, anchor="middle", color=GRAY, style="italic")
    x2 = xr + 108
    chip(x2, cy, 44, ["dense", "ReLU"])
    cells(x2 + 50, cy - 21, 1, 7)
    text(x2 + 53, cy + 40, str(DENSE), size=T, anchor="middle", color=GRAY)
    x3 = x2 + 62
    chip(x3, cy, 44, ["sigmoid"])
    # the two sigmoid outputs as score bars on a [0, 1] track; the lengths are illustrative
    bx, track = x3 + 52, 70
    for k, (lab, score) in enumerate((("non-promoter", 0.15), ("promoter", 0.85))):
        y = cy - 16 + 31 * k
        text(bx, y - 3, lab, size=T, color=GRAY)
        rect(bx, y, track, 7, fill="#FFFFFF", stroke=BOX_LINE, sw=0.6, rx=1)
        rect(bx, y, round(track * score, 1), 7, fill=GRAY if k else BOX_LINE, stroke="none", rx=1)
    text(bx + track, cy + 40, "2 scores in [0, 1]", size=T, anchor="end", color=GRAY)
    for a, b in ((xr - 4, xr), (xr + 66, xr + 72), (xr + 102, x2), (x2 + 44, x2 + 50), (x2 + 56, x3), (x3 + 44, x3 + 51)):
        data_flow([(a, cy), (b, cy)])
    return cy + 48


def table(y0):
    """Panel B: the Table 2 rows on their own collections, and the usual architecture."""
    cols = [(20, "start", "Collection"), (148, "end", "Window"), (158, "start", "Blocks²"),
            (322, "end", "$C$ × $L$′"), (384, "end", "Parameters")]
    for x, anchor, head in cols:
        mt(x, y0, head, size=TB, anchor=anchor, weight="bold")
    add(f'<line x1="18" y1="{y0 + 5}" x2="386" y2="{y0 + 5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
    for i, (name, length, layers, (c, lp, params)) in enumerate(ROWS):
        y = y0 + 17 + i * 13
        blocks = " / ".join(f"{f}, {k}, {p if p else '–'}" for f, k, p in layers)
        text(20, y, name, size=TB)
        text(148, y, str(length), size=TB, anchor="end", color=GRAY)
        text(158, y, blocks, size=TB, color=GRAY)
        text(322, y, f"{c} × {lp}", size=TB, anchor="end", color=GRAY)
        text(384, y, f"{params:,}", size=TB, anchor="end", color=GRAY)
    return y0 + 17 + len(ROWS) * 13


# ---------------------------------------------------------------- slide version: panel A alone
if SLIDES:
    H = 128
    begin(W, H, "CNNProm architecture")
    overview(12)
    save(SLIDES, "cnnprom_architecture_slide", W, H, "CNNProm architecture")

# ---------------------------------------------------------------- thesis version: panels A and B
H = 346
begin(W, H, "CNNProm architecture")
panel(6, 144, "A", "Architecture, for any collection", width=W - 20)
overview(30)
panel(152, 340, "B", "Blocks by collection", width=W - 20)
end = table(184)
text(20, end + 4, "¹ every collection without a row in Table 2 of the CNNProm article", size=TB, color=MUTED, style="italic")
text(20, end + 17, "² filters, kernel width, max-pooling size per block; – no pooling", size=TB, color=MUTED, style="italic")
save(HERE, "cnnprom_architecture", W, H, "CNNProm architecture")
