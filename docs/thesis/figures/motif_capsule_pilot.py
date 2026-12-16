"""Generate the motif-capsule pilot figure: synthetic spacing task, architecture, dilated motif layer, arms.

Exploratory prototype (`src/capsprom/models/motif_caps.py`) on the synthetic spacing benchmark, in the
design of the fair comparison of class layers over the dilated motif layer (research log R-703); shows the
design only, no results. Labels are in English, like the thesis text; the caption lives in
motif_capsule_pilot.tex.

Usage: python motif_capsule_pilot.py
"""
import ast
import math
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 796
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


M = model_defaults() | {"window": 9, "dilation": 4}  # the dilated motif layer of the comparison (R-703)
STEM = M["length"] - M["kernel"] + 1  # stem positions (primary convolution has width 1)
SPAN = (M["window"] - 1) * M["dilation"] + 1  # positions one motif window covers
REACH = SPAN + M["kernel"] - 1  # bp one motif capsule sees
QPOS = STEM - SPAN + 1  # motif positions
N_PRI, N_MOT = STEM * M["channels"], QPOS * M["motifs"]
assert (STEM, SPAN, REACH, QPOS, N_PRI, N_MOT) == (76, 33, 38, 44, 608, 176), M

begin(W, H, "Motif-capsule pilot on a synthetic spacing task")


def factor(cx, cy, n):
    badge(cx, cy, n, color=PURPLE)


def dot(cx, cy, filled=True):
    add(f'<circle cx="{cx}" cy="{cy}" r="4" fill="{INK if filled else "#FFFFFF"}" stroke="{INK}" stroke-width="1"/>')


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Data flow")
factor(140, 20, 1)
text(152, 24, "Factor varied between arms (see D)")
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
for i, (span, color, label) in enumerate([(M["kernel"], L_TEAL, f"primary capsule: {M['kernel']} bp"),
                                         (23, MUTED, "hexamer starts in positives: 21–25 bp apart"),
                                         (REACH, TEAL, f"motif capsule: {REACH} bp")]):
    y = 190 + i * 14
    rect(rx0, y, span * CW, 6, fill=color, stroke=TEAL if color == L_TEAL else color, sw=0.6, rx=1)  # both capsules teal, primary light
    text(rx0 + span * CW + 6, y + 6.5, label, color=GRAY)
add(f'<line x1="{rx0}" y1="184" x2="{rx0}" y2="226" stroke="{MUTED}" stroke-width="0.6" stroke-dasharray="2 2"/>')

# ---------------------------------------------------------------- panel B
panel(244, 404, "B", "Architecture", width=PW)
BX, BW, BY, BH = [20, 144, 268, 392, 516], 108, 284, 80
blocks = [
    ("Input", ["one-hot sequence", f"of {M['length']} bp"], "#FFFFFF", f"4 × {M['length']}"),
    ("Stem", [f"convolution, {M['filters']}", f"filters of width {M['kernel']}", "ReLU"], L_GRAY,
     f"{M['filters']} × {STEM}"),
    ("Primary caps.", [f"{M['channels']} types, *d* = {M['primary_dim']}"], L_TEAL, f"{N_PRI} × {M['primary_dim']}"),
    ("Motif caps.", [f"{M['window']} positions, every {M['dilation']}th", f"{M['motifs']} types, *d* = {M['motif_dim']}",
                     "routing over types"], L_TEAL, f"{N_MOT} × {M['motif_dim']}"),
    ("Class layer", ["one of four", "(see D)"], "#FFFFFF", "class score"),
]
text(BX[4] - 14, 272, "capsule shapes: number × dimension", anchor="end", color=GRAY)
for x, (head, rows, fill, shape) in zip(BX, blocks):
    box(x, BY, BW, BH, head, rows, fill=fill, stroke=TEAL if fill == L_TEAL else BOX_LINE,
        sw=CAPS_SW if fill == L_TEAL else 1.0)
    text(x + BW / 2, BY + BH + 16, shape, anchor="middle")
for a, b in zip(BX, BX[1:]):
    data_flow([(a + BW, BY + BH / 2), (b, BY + BH / 2)])
factor(BX[2] + BW - 2, BY, 2)
factor(BX[3] + BW - 2, BY, 2)
factor(BX[4] + BW - 2, BY, 1)

# ---------------------------------------------------------------- panel C
panel(412, 568, "C", "Dilated motif layer and the two capsule nonlinearities", width=PW)
# C, left: one dilated window of primary capsules routed to the motif capsules of one position
GX, GY, GS = 24, 462, 6.1
text(20, 446, f"Primary capsules, {M['channels']} types × positions", color=GRAY)
rect(GX - 4, GY - 5, (SPAN - 1) * GS + 8, 7 * GS + 10, fill=L_TEAL, stroke=TEAL, sw=1, rx=3)
for c in range(SPAN):
    on = c % M["dilation"] == 0
    for r in range(M["channels"]):
        add(f'<circle cx="{GX + c * GS:.1f}" cy="{GY + r * GS:.1f}" r="{2.2 if on else 1.4}" '
            f'fill="{TEAL if on else "#FFFFFF"}" stroke="{TEAL if on else BOX_LINE}" stroke-width="0.6"/>')
text(GX + (SPAN - 1) * GS / 2, GY + 7 * GS + 20, f"{M['window']} positions, every {M['dilation']}th: {REACH} bp",
     anchor="middle", color=GRAY)
MX = 262
for m in range(M["motifs"]):
    my = GY + 2 + m * 14
    add(f'<line x1="{GX + (SPAN - 1) * GS + 4:.1f}" y1="{GY + 3.5 * GS:.1f}" x2="{MX - 7}" y2="{my}" '
        f'stroke="{BOX_LINE}" stroke-width="0.6"/>')
    add(f'<circle cx="{MX}" cy="{my}" r="6" fill="{L_TEAL}" stroke="{TEAL}" stroke-width="1"/>')
    text(MX + 11, my + 4, f"motif {m + 1}", color=GRAY)
text(MX - 6, 446, "Motif capsules", color=GRAY)
text(160, 558, f"coupling normalized over the {M['motifs']} motif types (3 iterations)", anchor="middle",
     color=MUTED, style="italic")

# C, right: output length against input length for the two nonlinearities
factor(388, 442, 2)
text(400, 446, "Nonlinearity of every capsule layer", color=GRAY)
PX, PY, PWD, PHT, SMAX = 412, 530, 170, 60, 4.0
add(f'<path d="M{PX},{PY - PHT - 4} V{PY} H{PX + PWD + 4}" fill="none" stroke="{INK}" stroke-width="0.8"/>')
for v in (0, 1):
    text(PX - 5, PY - v * PHT + 4, str(v), anchor="end", color=GRAY)
for name, f, color, lx, ly in (("squash", lambda s: s * s / (1 + s * s), NAVY, 2.4, 0.62),
                              ("exponential squash", lambda s: 1 - math.exp(-s), MUTED, 1.6, 0.98)):
    pts = " L".join(f"{PX + s / SMAX * PWD:.1f},{PY - f(s) * PHT:.1f}" for s in [i * SMAX / 60 for i in range(61)])
    add(f'<path d="M{pts}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    text(PX + lx / SMAX * PWD + 6, PY - ly * PHT - 2, name, color=GRAY)
text(PX + PWD / 2, PY + 16, "input length", anchor="middle", color=GRAY)
text(PX - 18, PY - PHT / 2, "output", anchor="end", color=GRAY)
text(PX - 18, PY - PHT / 2 + 13, "length", anchor="end", color=GRAY)
text(388, 558, "near zero, squash ≈ length², exponential ≈ length", color=MUTED, style="italic")

# ---------------------------------------------------------------- panel D
panel(576, 788, "D", "Arms: four capsule class layers and a CNN control, 8 arms", width=PW)
C1, C2, C3, C4, C5 = 20, 156, 446, 534, 620  # column edges
RH, TY = 22, 614
for x0, x1, label in ((C1, C2, "Class layer"), (C2, C3, "How the class score is formed"), (C3, C4, "squash"),
                      (C4, C5, "exponential")):
    rect(x0, TY - 8, x1 - x0, RH, fill=L_PURPLE, stroke=PANEL_LINE, sw=0.8, rx=0)
    text((x0 + x1) / 2 + (8 if x0 == C3 else 0), TY + 7, label, anchor="middle")
factor(C1 + 8, TY - 8 + RH / 2, 1)
factor(C3 + 10, TY - 8 + RH / 2, 2)  # after the header cells, which would cover it
rows = [
    ("Max + linear", "longest motif capsule per type → linear score", (True, True)),
    ("Max-pose routing", "strongest pose per type → routing → 2 class capsules", (True, True)),
    ("Pooling + shortcut", "pooling over all motif capsules + max-length shortcut", (False, True)),
    ("Learned-query pooling", "cosine to a learned query per class, pooled", (True, True)),
    ("CNN control", f"no capsules: convolution of width {SPAN}, max pooling", None),
]
for i, (name, how, cells) in enumerate(rows):
    y = TY - 8 + RH * (i + 1)
    for x0, x1 in ((C1, C2), (C2, C3), (C3, C4), (C4, C5)):
        rect(x0, y, x1 - x0, RH, fill="#FFFFFF", stroke=PANEL_LINE, sw=0.8, rx=0)
    text(C1 + 6, y + 15, f"**{name}**")
    text(C2 + 6, y + 15, how, color=GRAY)
    if cells is None:
        text((C3 + C5) / 2, y + 15, "one arm, no capsules", anchor="middle", color=MUTED, style="italic")
    else:
        for x0, x1, on in ((C3, C4, cells[0]), (C4, C5, cells[1])):
            dot((x0 + x1) / 2, y + RH / 2) if on else text((x0 + x1) / 2, y + 15, "—", anchor="middle", color=MUTED)
lines(20, 758, ["Every arm: 10 seeds × 60 epochs, the same batch order per seed; 3,000 training and",
                "1,000 validation sequences; validation accuracy read at epoch 60"], color=GRAY)

save(HERE, "motif_capsule_pilot", W, H, "Motif-capsule pilot on a synthetic spacing task")
