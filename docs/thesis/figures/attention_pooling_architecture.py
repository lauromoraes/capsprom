"""Attention-pooling CapsProm (the repository's Efficient CapsProm, S2g) in the series style.

Changes from the tuned CapsProm, traced in ink: depthwise-separable primary capsules, and one
pass of attention pooling over the primary capsules with a learned gain per class in place of
dynamic routing (src/capsprom/models/capsprom_efficient.py, capsprom_effcaps_pool_gain).
Panel B lists the search spaces of its local study and of its dimension study, read from
configs/efficient_capsprom_{local,dimension}_study_v1.yaml.

Usage: python attention_pooling_architecture.py [talk figure folder]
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

# ---------------------------------------------------------------- facts from the code and the contracts
code = (REPO / "src" / "capsprom" / "models" / "capsprom_efficient.py").read_text(encoding="utf-8")
assert '"capsprom_effcaps_pool_gain"' in code and "math.log(input_capsules / output_capsules)" in code
assert "/ math.sqrt(self.output_dim)" in code and "logits.softmax(dim=2)" in code  # softmax over inputs i


def space(name):
    text_ = (REPO / "configs" / name).read_text(encoding="utf-8")
    block = text_.split("  space:", 1)[1].split("  space_note", 1)[0]
    return {k: v.strip() for k, v in re.findall(r"^\s+(\w+): (.+)$", block, re.M)}


LOCAL, DIM = space("efficient_capsprom_local_study_v1.yaml"), space("efficient_capsprom_dimension_study_v1.yaml")
LOCAL_MODEL = (REPO / "configs" / "efficient_capsprom_local_study_v1.yaml").read_text(encoding="utf-8")
assert "name: capsprom_effcaps_pool_gain" in LOCAL_MODEL and "2 class capsules of dimension 16" in LOCAL_MODEL


def vals(sp, key, rng=False):
    v = [x.strip() for x in sp[key].strip("[]").split(",")]
    consecutive = all(x.isdigit() for x in v) and [int(x) for x in v] == list(range(int(v[0]), int(v[-1]) + 1))
    if rng or (len(v) > 4 and consecutive):
        return f"{v[0]}–{v[-1]}"
    return ", ".join(v)


def lr(sp):
    lo, hi = (float(x) for x in sp["learning_rate"].strip("[]").split(","))
    return f"{lo:.0e}–{hi:.0e}".replace("e-0", "e-")


ROWS = [  # axis, symbol, local study, dimension study
    ("stem filters", "$C$", vals(LOCAL, "convolution_filters", True), vals(DIM, "convolution_filters", True)),
    ("stem kernel width", "", vals(LOCAL, "convolution_kernels"), vals(DIM, "convolution_kernels")),
    ("primary capsule types", "", vals(LOCAL, "primary_channels", True), vals(DIM, "primary_channels", True)),
    ("primary dimension", "$d$_{in}", vals(LOCAL, "primary_dims"), vals(DIM, "primary_dims")),
    ("primary kernel width", "", vals(LOCAL, "primary_kernels"), vals(DIM, "primary_kernels")),
    ("primary stride", "", vals(LOCAL, "primary_strides"), vals(DIM, "primary_strides")),
    ("class dimension", "$d$_{out}", "16 (fixed)", vals(DIM, "output_dims")),
    ("learning rate", "", lr(LOCAL), lr(DIM)),
]
assert ROWS[4][2] == "7, 9, 11, 13, 15" and ROWS[3][2] == "8, 9, 10, 11" and ROWS[3][3] == "4–16" and ROWS[6][3] == "4, 8, 16, 32", ROWS

POOL = "$s$_{$j$} = Σ_{$i$} $a$_{$ji$}**û**_{$j$|$i$}"


def trace(x, cy, w, h):
    rect(x - 3, cy - h / 2 - 3, w + 6, h + 6, fill="none", stroke=INK, sw=1.2, rx=11)


def overview(top, split=False, weights=False):
    cy1, cy2 = top + 44, top + 150
    xr, _ = dna_input(14, cy1 - 30)
    shape(46, cy1 + 40, "$x$: 4 × $L$")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shape(xr + 87, cy1 + 40, "$C$ × $L$′")
    x = xr + 108
    if split:
        h = chip(x, cy1, 52, ["depthwise", "conv"])
        chip(x + 58, cy1, 52, ["pointwise", "squash"])
        trace(x, cy1, 110, h)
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
    chip(28, cy2, 84, ["votes", "**û**_{$j$|$i$} = **W**_{$ij$}**u**_{$i$}"], math=True)
    for j in range(2):
        caps(118 + j * 8, cy2 - 20, 1, 8, 5)
    shape(125, cy2 + 40, "2 × $N$ × $d$_{out}")
    h = chip(138, cy2, 118, ["attention pooling", POOL, "class gain, squash"], math=True)
    trace(138, cy2, 118, h)
    if weights:  # pooling weights a_ji over the primary capsules i, one class; heights illustrative
        hs = [3, 5, 4, 12, 16, 7, 4, 3, 9, 4, 3, 5, 3]
        for n, hh in enumerate(hs):
            rect(152 + n * 7, cy2 - 34 - hh, 5, hh, fill=GRAY, stroke="none", rx=0)
        mt(250, cy2 - 38, "$a$_{$ji$} over $i$", size=T, color=GRAY)
    caps(278, cy2 - 12, 6, 1, 5)
    caps(278, cy2 + 7, 6, 1, 5)
    mt(275, cy2 - 7.5, "**v**_{0}", size=T, anchor="end")
    mt(275, cy2 + 11.5, "**v**_{1}", size=T, anchor="end")
    shape(293, cy2 + 40, "2 × $d$_{out}")
    score_bars(316, cy2, 60)
    mt(386, cy2 + 58, "score $f$ as in CapsProm", size=T, anchor="end", color=GRAY)
    mt(28, cy2 + 58, "one pass, no iterations", size=T, color=GRAY, style="italic")
    arrows(cy2, (112, 118), (132, 138), (256, 262), (308, 314))
    return cy2 + 64


def table(y0):
    cols = [(20, "start", "Axis"), (140, "start", "Symbol"), (282, "end", "Local study"), (384, "end", "Dimension study")]
    for x, anchor, head in cols:
        text(x, y0, head, size=TB, anchor=anchor, weight="bold")
    add(f'<line x1="18" y1="{y0 + 5}" x2="386" y2="{y0 + 5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
    for i, (axis, sym, a, b) in enumerate(ROWS):
        y = y0 + 17 + i * 13
        text(20, y, axis, size=TB)
        mt(140, y, sym, size=TB, color=GRAY)
        text(282, y, a, size=TB, anchor="end", color=GRAY)
        text(384, y, b, size=TB, anchor="end", color=GRAY)
    return y0 + 17 + len(ROWS) * 13



if SLIDES:
    H = 236
    begin(W, H, "Attention-pooling CapsProm architecture")
    overview(12, split=True, weights=True)
    save(SLIDES, "attention_pooling_architecture_slide", W, H, "Attention-pooling CapsProm architecture")

H = 430
begin(W, H, "Attention-pooling CapsProm architecture")
panel(6, 254, "A", "Architecture; changes from CapsProm traced", width=W - 20)
overview(30, split=True, weights=True)
panel(262, 424, "B", "Search spaces of its two studies", width=W - 20)
end = table(294)
text(20, end + 4, "stem filters log-uniform in multiples of 32; routing axes not read (no iterations)",
     size=TB, color=MUTED, style="italic")
save(HERE, "attention_pooling_architecture", W, H, "Attention-pooling CapsProm architecture")
