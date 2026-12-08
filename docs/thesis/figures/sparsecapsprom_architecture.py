"""SparseCapsProm in the series style: the attention-pooling CapsProm with shared votes and sparse pooling.

Changes from the attention-pooling CapsProm, traced in ink: one vote matrix per primary capsule
type, shared over positions, and entmax-1.5 in place of the softmax over the primary capsules,
so pooling weights can be exactly zero (src/capsprom/models/capsprom_efficient.py, sparsecapsprom).
Panel B is the search space of configs/sparse_capsprom_local_study_v1.yaml (36 datasets), which
equals that of configs/sparse_capsprom_search_study_v1.yaml.

Usage: python sparsecapsprom_architecture.py [talk figure folder]
"""
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SLIDES = Path(sys.argv[1]) if len(sys.argv) > 1 else None  # talk folder: also write the slide version there
sys.path.insert(0, str(HERE))
from architecture_series import *  # noqa: E402,F403

code = (REPO / "src" / "capsprom" / "models" / "capsprom_efficient.py").read_text(encoding="utf-8")
assert re.search(r'ENTMAX_MODELS = \([^)]*"sparsecapsprom"', code) and re.search(r'SHARED_VOTE_MODELS = \([^)]*"sparsecapsprom"', code)


def space(name):
    text_ = (REPO / "configs" / name).read_text(encoding="utf-8")
    block = text_.split("  space:", 1)[1].split("  space_note", 1)[0]
    return {k: v.strip() for k, v in re.findall(r"^\s+(\w+): (.+)$", block, re.M)}


SP, SP3, DIM = (space(f) for f in ("sparse_capsprom_local_study_v1.yaml", "sparse_capsprom_search_study_v1.yaml",
                                   "efficient_capsprom_dimension_study_v1.yaml"))
assert SP == SP3, "the 36-dataset search must use the stage 3 space"
assert {k: v for k, v in SP.items() if k != "output_dims"} == {k: v for k, v in DIM.items() if k != "output_dims"}
assert "name: sparsecapsprom" in (REPO / "configs" / "sparse_capsprom_local_study_v1.yaml").read_text(encoding="utf-8")


def vals(key, rng=False):
    v = [x.strip() for x in SP[key].strip("[]").split(",")]
    consecutive = all(x.isdigit() for x in v) and [int(x) for x in v] == list(range(int(v[0]), int(v[-1]) + 1))
    return f"{v[0]}–{v[-1]}" if rng or (len(v) > 4 and consecutive) else ", ".join(v)


lo, hi = (float(x) for x in SP["learning_rate"].strip("[]").split(","))
ROWS = [("stem filters", "$C$", vals("convolution_filters", True)),
        ("stem kernel width", "", vals("convolution_kernels")),
        ("primary capsule types", "", vals("primary_channels", True)),
        ("primary dimension", "$d$_{in}", vals("primary_dims")),
        ("primary kernel width", "", vals("primary_kernels")),
        ("primary stride", "", vals("primary_strides")),
        ("class dimension", "$d$_{out}", vals("output_dims") + "²"),
        ("learning rate", "", f"{lo:.0e}–{hi:.0e}".replace("e-0", "e-"))]
assert ROWS[6][2] == "16, 32²" and ROWS[3][2] == "4–16", ROWS

POOL = "$s$_{$j$} = Σ_{$i$} $a$_{$ji$}**û**_{$j$|$i$}"


def trace(x, cy, w, h):
    rect(x - 3, cy - h / 2 - 3, w + 6, h + 6, fill="none", stroke=INK, sw=1.2, rx=11)


def overview(top, split=True, weights=True, formula=False):
    cy1, cy2 = top + 44, top + 150
    xr, _ = dna_input(14, cy1 - 30)
    shape(46, cy1 + 40, "$x$: 4 × $L$")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shape(xr + 87, cy1 + 40, "$C$ × $L$′")
    x = xr + 108
    if split:
        chip(x, cy1, 52, ["depthwise", "conv"])
        chip(x + 58, cy1, 52, ["pointwise", "squash"])
        xc = x + 116
        arrows(cy1, (x + 52, x + 58), (x + 110, xc))
    else:
        h = chip(x, cy1, 70, ["separable", "conv, squash"])
        trace(x, cy1, 70, h)
        xc = x + 76
        arrows(cy1, (x + 70, xc))
    for i in range(4):
        caps(xc + i * 9, cy1 - 20, 1, 8, 5)
    text(xc + 36, cy1 + 4, "…", size=T, color=GRAY)
    mt(xc + 22, cy1 + 40, "$N$ × $d$_{in}", size=T, anchor="end", color=GRAY)  # clear of the connector
    arrows(cy1, (xr - 4, xr), (xr + 66, xr + 72), (xr + 102, x))
    poly([(xc + 30, cy1 + 22), (xc + 30, cy1 + 50), (16, cy1 + 50), (16, cy2), (28, cy2)], NAVY, 1.3)
    # row 2
    rows = (["shared votes", "**W** by type($i$)"] if formula else ["shared votes", "one **W** per type"])
    h = chip(28, cy2, 90, rows, math=True)
    trace(28, cy2, 90, h)
    for j in range(2):
        caps(124 + j * 8, cy2 - 20, 1, 8, 5)
    shape(131, cy2 + 40, "2 × $N$ × $d$_{out}")
    h = chip(144, cy2, 112, ["entmax-1.5 pooling", POOL, "class gain, squash"], math=True)
    trace(144, cy2, 112, h)
    if weights:  # pooling weights a_ji over the primary capsules i, one class; heights illustrative
        hs = [0, 0, 0, 14, 19, 0, 0, 0, 7, 0, 0, 0, 0]  # most weights exactly zero
        for n, hh in enumerate(hs):
            if hh:
                rect(156 + n * 7, cy2 - 34 - hh, 5, hh, fill=GRAY, stroke="none", rx=0)
            else:
                rect(156 + n * 7, cy2 - 35, 5, 1, fill=BOX_LINE, stroke="none", rx=0)
        mt(250, cy2 - 38, "$a$_{$ji$} over $i$, mostly 0", size=T, color=GRAY)
    caps(278, cy2 - 12, 6, 1, 5)
    caps(278, cy2 + 7, 6, 1, 5)
    mt(275, cy2 - 7.5, "**v**_{0}", size=T, anchor="end")
    mt(275, cy2 + 11.5, "**v**_{1}", size=T, anchor="end")
    shape(293, cy2 + 40, "2 × $d$_{out}")
    score_bars(316, cy2, 60)
    mt(386, cy2 + 58, "score $f$ as in CapsProm", size=T, anchor="end", color=GRAY)
    mt(28, cy2 + 58, "one pass, no iterations", size=T, color=GRAY, style="italic")
    arrows(cy2, (121, 124), (138, 144), (256, 262), (308, 314))
    return cy2 + 64


def table(y0):
    text(20, y0, "Axis", size=TB, weight="bold")
    text(170, y0, "Symbol", size=TB, weight="bold")
    text(384, y0, "Search space", size=TB, anchor="end", weight="bold")
    add(f'<line x1="18" y1="{y0 + 5}" x2="386" y2="{y0 + 5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
    for i, (axis, sym, v) in enumerate(ROWS):
        y = y0 + 17 + i * 13
        text(20, y, axis, size=TB)
        mt(170, y, sym, size=TB, color=GRAY)
        text(384, y, v, size=TB, anchor="end", color=GRAY)
    return y0 + 17 + len(ROWS) * 13



if SLIDES:
    H = 236
    begin(W, H, "SparseCapsProm architecture")
    overview(12)
    save(SLIDES, "sparsecapsprom_architecture_slide", W, H, "SparseCapsProm architecture")

H = 442
begin(W, H, "SparseCapsProm architecture")
panel(6, 254, "A", "Architecture; changes from attention pooling traced", width=W - 20)
overview(30)
panel(262, 436, "B", "Search space, every dataset", width=W - 20)
end = table(294)
text(20, end + 4, "stem filters log-uniform in multiples of 32; routing axes not read (no iterations)",
     size=TB, color=MUTED, style="italic")
text(20, end + 17, "² the attention-pooling dimension study also searched 4 and 8; other axes match",
     size=TB, color=MUTED, style="italic")
save(HERE, "sparsecapsprom_architecture", W, H, "SparseCapsProm architecture")
