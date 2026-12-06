"""Generate the motif-capsule pilot figure: synthetic spacing task, architecture, factors, design.

Exploratory prototype (`src/capsprom/models/motif_caps.py`) on the synthetic spacing benchmark
(`scripts/run_motif_spacing_benchmark.py`); shows the design only, no results. Labels are in
English, like the thesis text; the caption lives in motif_capsule_pilot.tex.

Usage: python motif_capsule_pilot.py
"""
import ast
import random
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 784
PW = 620  # panels span x = 10 to 630
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
CAPS_SW = 1.6  # outline of capsule blocks, as in capsprom_architecture.py (grayscale cue)


def model_defaults():
    """Keyword defaults of MotifCapsNet.__init__, read with ast so the figure follows the code."""
    src = HERE.parents[2] / "src" / "capsprom" / "models" / "motif_caps.py"
    cls = next(n for n in ast.parse(src.read_text(encoding="utf-8")).body
               if isinstance(n, ast.ClassDef) and n.name == "MotifCapsNet")
    init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
    return {a.arg: ast.literal_eval(v) for a, v in zip(init.args.kwonlyargs, init.args.kw_defaults) if v is not None}


M = model_defaults()
STEM = M["length"] - M["kernel"] + 1  # stem positions (primary convolution has width 1)
QPOS = STEM - (M["window"] - 1) * M["dilation"]  # motif positions
N_PRI, N_MOT = STEM * M["channels"], QPOS * M["motifs"]
assert (STEM, N_PRI, QPOS, N_MOT) == (76, 608, 72, 288), M

begin(W, H, "Motif-capsule pilot on a synthetic spacing task")


def factor(cx, cy, n):
    badge(cx, cy, n, color=PURPLE)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Data flow")
config_flow([(126, 20), (156, 20)])
text(162, 24, "Path used only in some arms")
factor(330, 20, 1)
text(342, 24, "Factor varied between arms (see D)")
for i, (base, col) in enumerate(NUC.items()):
    rect(530 + i * 24, 14, 9, 11, fill=col, stroke=col, sw=0.6, rx=1)
    text(542 + i * 24, 24, base)
add(f'<line x1="10" y1="36" x2="630" y2="36" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(44, 236, "A", "Synthetic spacing task (illustrative sequences)", width=PW)
X0, CW = 96, 6.4  # first cell, cell width (one bp)


def strip(y, start, spacer, label, note):
    text(20, y + 9, f"**{label}**")
    rect(X0, y, 81 * CW, 11, fill=L_GRAY, stroke=BOX_LINE, sw=0.6, rx=1)
    for offset, motif in ((start, "TTGACA"), (start + 6 + spacer, "TATAAT")):
        for k, base in enumerate(motif):
            rect(X0 + (offset + k) * CW, y, CW, 11, fill=NUC[base], stroke="#FFFFFF", sw=0.4, rx=0)
        text(X0 + (offset + 3) * CW, y - 4, f"`{motif}`", anchor="middle", color=GRAY)
    a, b = X0 + (start + 6) * CW, X0 + (start + 6 + spacer) * CW
    add(f'<path d="M{a},{y + 14} v4 H{b} v-4" fill="none" stroke="{INK}" stroke-width="0.9"/>')
    text((a + b) / 2, y + 30, note, anchor="middle", color=GRAY)


strip(84, 20, 17, "Positive", "spacer 17 bp (positives: 15–19 bp)")
strip(140, 8, 24, "Negative", "spacer 24 bp (negatives: 10–13 or 22–26 bp)")

text(20, 202, "**Reach**")
rx0 = X0 + 20 * CW  # aligned on the positive TTGACA
for i, (span, color, label) in enumerate([(6, NAVY, "primary capsule: 6 bp"),
                                         (10, TEAL, "motif capsule: 10 bp"),
                                         (23, MUTED, "hexamer starts in positives: 21–25 bp apart")]):
    y = 190 + i * 14
    rect(rx0, y, span * CW, 6, fill=color, stroke=color, sw=0.6, rx=1)
    text(rx0 + span * CW + 6, y + 6.5, label, color=GRAY)
add(f'<line x1="{rx0}" y1="184" x2="{rx0}" y2="226" stroke="{MUTED}" stroke-width="0.6" stroke-dasharray="2 2"/>')

# ---------------------------------------------------------------- panel B
panel(244, 446, "B", "Architecture", width=PW)
BX, BW, BY, BH = [20, 144, 268, 392, 516], 108, 282, 80
blocks = [
    ("Input", ["one-hot sequence", f"of {M['length']} bp"], "#FFFFFF", BOX_LINE, None, f"4 × {M['length']}"),
    ("Stem", [f"convolution, {M['filters']}", f"filters of width {M['kernel']}", "ReLU"], L_GRAY, BOX_LINE, None,
     f"{M['filters']} × {STEM}"),
    ("Primary caps.", [f"{M['channels']} types, *d* = {M['primary_dim']}", "squash"], L_TEAL, TEAL, None,
     f"{N_PRI} × {M['primary_dim']}"),
    ("Motif caps.", [f"window of {M['window']} positions", f"{M['motifs']} types, *d* = {M['motif_dim']}",
                     "routing over types"], L_TEAL, PURPLE, "4 2", f"{N_MOT} × {M['motif_dim']}"),
    ("Class caps.", ["votes shared", "over positions", "pooling over inputs"], L_TEAL, TEAL, None,
     f"2 × {M['class_dim']}"),
]
text(BX[4] - 14, 263, "capsule shapes: number × dimension", anchor="end", color=GRAY)
for x, (head, rows, fill, stroke, dash, shape) in zip(BX, blocks):
    box(x, BY, BW, BH, head, rows, fill=fill, stroke=stroke, dash=dash, sw=CAPS_SW if fill == L_TEAL else 1.0)
    text(x + BW / 2, BY + BH + 16, shape, anchor="middle")
for a, b in zip(BX, BX[1:]):
    data_flow([(a + BW, BY + BH / 2), (b, BY + BH / 2)])
factor(BX[3] + BW - 2, BY, 1)
factor(BX[4] + BW - 24, BY, 2)
factor(BX[4] + BW - 2, BY, 3)
# arms without the motif layer: primary capsules feed the class layer directly
config_flow([(BX[2] + 8, BY + BH), (BX[2] + 8, 410), (BX[4] + BW - 10, 410), (BX[4] + BW - 10, BY + BH + 22)])
text(BX[2] + 20, 426, "without the motif layer, primary capsules feed the class capsules directly",
     color=GRAY, style="italic")
text(BX[4] + BW / 2, 270, "score = *s*(‖**v**_{1}‖ − ‖**v**_{0}‖)", anchor="middle", color=GRAY)

# ---------------------------------------------------------------- panel C
panel(454, 640, "C", "Motif layer and class pooling", width=PW)
# C, left: one window of primary capsules routed to the motif capsules of one position
GX, GY, GS = 40, 514, 11
text(20, 496, "Primary capsules, 8 types × positions", color=GRAY)
rect(GX + 2 * GS - 6, GY - 7, 5 * GS + 1, 8 * GS + 3, fill=L_PURPLE, stroke=PURPLE, sw=1, rx=3, dash="4 2")
for c in range(9):
    for r in range(8):
        inside = 2 <= c <= 6
        add(f'<circle cx="{GX + c * GS}" cy="{GY + r * GS}" r="3" fill="{TEAL if inside else "#FFFFFF"}" '
            f'stroke="{TEAL if inside else BOX_LINE}" stroke-width="0.8"/>')
text(GX + 4 * GS, GY + 8 * GS + 14, "window of 5 positions", anchor="middle", color=GRAY)
MX = 214
for m in range(4):
    my = GY + 8 + m * 22
    for r in (0, 3.5, 7):
        add(f'<line x1="{GX + 6 * GS + 7}" y1="{GY + r * GS}" x2="{MX - 8}" y2="{my}" stroke="{BOX_LINE}" '
            f'stroke-width="0.6"/>')
    add(f'<circle cx="{MX}" cy="{my}" r="7" fill="{L_TEAL}" stroke="{TEAL}" stroke-width="1"/>')
    text(MX + 12, my + 4, f"motif {m + 1}", color=GRAY)
text(MX - 6, 496, "Motif capsules", color=GRAY)
text(144, 630, "coupling normalized over the 4 motif types (3 iterations)", anchor="middle", color=MUTED,
     style="italic")

# C, right: weights of the pooling map over the N input capsules
rng = random.Random(7)
soft = [0.35 + 0.65 * rng.random() for _ in range(36)]
sparse = [0.0] * 36
for i, v in ((5, 0.55), (6, 1.0), (7, 0.4), (21, 0.8), (22, 0.6)):
    sparse[i] = v
for x0, vals, head, note in ((330, soft, "softmax", "every input has weight > 0"),
                             (488, sparse, "sparsemax", "exact zeros, sparse support")):
    text(x0 + 14, 496, f"**{head}**")
    add(f'<line x1="{x0}" y1="572" x2="{x0 + 136}" y2="572" stroke="{INK}" stroke-width="0.8"/>')
    for i, v in enumerate(vals):
        if v:
            rect(x0 + 2 + i * 3.7, 572 - 50 * v, 2.6, 50 * v, fill=NAVY, stroke="none", rx=0)
    text(x0, 586, "input capsules", color=MUTED, style="italic")
    text(x0, 600, note, color=GRAY)
factor(330, 492, 2)
factor(318, 616, 3)
# words, not t/(T − 1): T is a nucleotide in this figure
text(330, 620, "with position: each input pose gains ‖**u**‖ × relative position (0 to 1)", color=GRAY)

# ---------------------------------------------------------------- panel D
panel(648, 776, "D", "Factorial design: 2 × 2 × 2 = 8 arms", width=PW)
TX, CWD = 150, 60
cols = [(0, "softmax"), (2, "sparsemax")]
factor(28, 682, 2)
text(40, 686, "pooling map", color=GRAY)
factor(28, 702, 3)
text(40, 706, "position", color=GRAY)
for c, head in cols:
    rect(TX + c * CWD, 674, 2 * CWD, 18, fill=L_PURPLE, stroke=PANEL_LINE, sw=0.8, rx=0)
    text(TX + (c + 1) * CWD, 687, head, anchor="middle")
for c in range(4):
    rect(TX + c * CWD, 692, CWD, 18, fill=L_PURPLE, stroke=PANEL_LINE, sw=0.8, rx=0)
    text(TX + c * CWD + CWD / 2, 705, "without" if c % 2 == 0 else "with", anchor="middle")
factor(28, 734, 1)
for r, (label, n) in enumerate([("no motif layer", "608"), ("motif layer", "288")]):
    y = 710 + r * 28
    text(40, y + 13, label, color=GRAY)
    text(40, y + 25, f"*N* = {n} inputs", color=MUTED, style="italic", size=BODY)
    for c in range(4):
        rect(TX + c * CWD, y, CWD, 28, fill="#FFFFFF", stroke=PANEL_LINE, sw=0.8, rx=0)
        text(TX + c * CWD + CWD / 2, y + 18, f"**{r * 4 + c + 1}**", anchor="middle")
box(410, 674, 210, 92, "Every arm", ["5 seeds × 60 epochs", "3,000 training, 1,000 validation",
                                     "measures: validation accuracy,", "pooling support, class norm"],
    fill="#FFFFFF", stroke=BOX_LINE, top=6)

save(HERE, "motif_capsule_pilot", W, H, "Motif-capsule pilot on a synthetic spacing task")
