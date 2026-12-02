"""Generate the CapsProm pretraining, target training and evaluation flow figure.

Labels are in English, like the thesis text; the caption lives in
transfer_protocol_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python transfer_protocol_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 950
begin(W, H, "CapsProm: pre-training outside the target cluster, training on the target, and contrasts")
# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Data or model flow")
weight_flow([(196, 20), (226, 20)])
text(232, 24, "Weight transfer")
config_flow([(366, 20), (396, 20)])
text(402, 24, "Configuration or exclusion rule")

barrier(14, 35, 30, 10)
text(50, 44, "Barrier (exclusion or test access)")
text(452, 44, "Both models: same protocol")

text(14, 66, "**D** = target dataset · **C** = dependency cluster of D · **θ**_{0} = pretrained checkpoint · "
             "**s** = seed", color=INK)
text(14, 66 + LEAD + 2, "**g** = model (tuned CapsProm or CNNProm) · **ê** = epoch selected on the folds of D",
     color=INK)
add(f'<line x1="10" y1="94" x2="598" y2="94" stroke="{PANEL_LINE}" stroke-width="1"/>')
# Everything below the legend is drawn 16 units lower.
add('<g transform="translate(0,16)">')

# ---------------------------------------------------------------- panel A
A0, A1 = 86, 352
panel(A0, A1, "A", "Pre-training outside the target cluster")

box(18, 116, 154, 78, "Donor training",
    ["datasets outside C (of 36)", "reconstructed datasets", "+ genomic GC-matched", "negatives"])
text(22, 211, "✗", size=BODY + 1, color=RED, weight="bold")
lines(34, 211, ["test partitions and", "source-provided negatives", "stay out of the pool"], color=GRAY,
      style="italic")

barrier(182, 118, 11, 88)
text(198, 220, "E(C)", size=HEAD, weight="bold", color=RED)
data_flow([(172, 155), (206, 155)])

box(206, 132, 112, 46, "`pool(C)`", ["donors − E(C)"], fill=L_TEAL, stroke=TEAL)
lines(262, 192, ["≈ 200,000 records;", "84–88% from iPro-MP"], color=MUTED, style="italic", anchor="middle")

box(120, 268, 120, 42, "Records of C", ["training and test"], fill=L_GRAY)
config_flow([(187, 268), (187, 209)])
lines(198, 240, ["proximity to C: only", "an exclusion criterion"], color=PURPLE, style="italic")

data_flow([(318, 155), (332, 155)])
rect(332, 116, 158, 124, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(411, 132, "Pre-training (each model)", size=HEAD, weight="bold", anchor="middle")
text(411, 148, "pool folds: train on P1–P4", anchor="middle", color=GRAY)
folds(349, 155, "P", TEAL, L_TEAL, hollow=0)
lines(411, 186, ["validation on P0: best MCC", "one fit, no refit", "max 20 epochs, patience 5",
                 "unlike the recipe in B"], anchor="middle", color=GRAY)

data_flow([(490, 177), (504, 177)])
box(504, 146, 86, 62, "Checkpoint", ["θ_{0}(D, s, g)", "one per target ×", "seed × model"],
    fill=L_ORANGE, stroke=ORANGE)

box(262, 270, 214, 74, "Architecture per target and model",
    ["tuned CapsProm: inner search on D", "CNNProm: published, applicable to D",
     "same in pre-training and fine-tuning"], fill=L_PURPLE, stroke=PURPLE, top=6)
config_flow([(411, 270), (411, 242)])
text(404, 260, "configuration only", color=PURPLE, style="italic", anchor="end")
text(369, 340, "no sample or weight from D", color=PURPLE, style="italic", anchor="middle")

lines(500, 228, ["Each of the 10", "seeds repeats the", "whole flow, pre-", "training included.", "Targets of C with",
                 "equal selected", "configurations", "share θ_{0}."], color=MUTED, style="italic")

# ---------------------------------------------------------------- panel B
B0, B1 = 368, 600
panel(B0, B1, "B", "Training on the target: local and fine-tuning")

box(18, 440, 112, 70, "`train(D)`", ["published datasets", "source-provided", "negatives"])
data_flow([(74, 440), (74, 423), (138, 423)])
data_flow([(74, 510), (74, 529), (138, 529)])

box(140, 396, 160, 54, "Fine-tuning", ["initialization: θ_{0}(D, s, g)", "same target, seed and model"],
    fill=L_ORANGE, stroke=ORANGE)
box(140, 456, 160, 44, None, ["all layers; learning rate, batch", "and optimizer of the selected",
                              "configuration, fresh state"], fill=L_ORANGE, stroke=ORANGE)
box(140, 508, 160, 42, "Local", ["random initialization"], fill=L_GRAY)

data_flow([(300, 423), (316, 423)])
data_flow([(300, 529), (316, 529)])
rect(316, 396, 132, 154, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(382, 413, "Same recipe", size=HEAD, weight="bold", anchor="middle")
text(382, 427, "on each path", anchor="middle", color=GRAY)
text(382, 445, "5 inner folds of D", anchor="middle", color=GRAY)
folds(320, 451, "D", NAVY, L_GRAY)
lines(382, 482, ["max 50 epochs", "patience 15", "epoch = lower median", "of the best epochs", "of the folds"],
      anchor="middle", color=GRAY)

data_flow([(448, 423), (462, 423)])
data_flow([(448, 529), (462, 529)])
box(462, 396, 128, 54, "Final refit", ["all of `train(D)`", "at epoch ê_{FT}"])
box(462, 496, 128, 54, "Final refit", ["all of `train(D)`", "at epoch ê_{loc}"])
lines(526, 466, ["ê_{FT} and ê_{loc} may", "differ"], anchor="middle", color=MUTED, style="italic")

text(140, 566, "Sensitivity analysis: ensemble of the fold checkpoints.",
     color=MUTED, style="italic")

# ---------------------------------------------------------------- panel C
C0, C1 = 612, 926
panel(C0, C1, "C", "Evaluation and contrasts")

padlock(398, 638)
text(415, 649, "Opened once, after selection", size=BODY, weight="bold", color=RED)
text(415, 662, "preregistered protocol", size=BODY, color=RED)
barrier(398, 668, 226, 10)

box(398, 688, 200, 48, "`test(D)` · published", ["source-provided negatives", "local and fine-tuned models"])
box(398, 754, 200, 48, "`test(D)` · reconstructed", ["leave-one-cluster-out: θ_{0} as is",
                                                      "no further training step"])

# Matrix: rows tuned CapsProm, CNNProm; columns local, fine-tuning, leave-one-cluster-out.
MX, MY, CW, RH = 74, 684, 100, 30
cols = [("Local", "published"), ("Fine-tuning", "published"), ("Leave-one-cluster-out", "reconstructed")]
for j, (c, sub) in enumerate(cols):
    text(MX + j * CW + CW / 2, MY - 19, c, weight="bold", anchor="middle", color=INK)
    text(MX + j * CW + CW / 2, MY - 6, sub, anchor="middle", color=MUTED)
for i, g in enumerate(["CapsProm", "CNNProm"]):
    text(MX - 8, MY + i * RH + RH / 2 + 4, g, size=HEAD, weight="bold", anchor="end")
    for j in range(3):
        fill = L_ORANGE if j == 1 else (L_TEAL if j == 2 else "#FFFFFF")
        rect(MX + j * CW, MY + i * RH, CW, RH, fill=fill, stroke=BOX_LINE, rx=0)
# (1) fine-tuning x local inside each row, badge on the column border
for i in range(2):
    cy = MY + i * RH + RH / 2
    poly([(MX + CW * 0.3, cy), (MX + CW * 1.45, cy)], INK, 1.2, start=True)
    badge(MX + CW, cy, 1, INK)
# (2) primary: CapsProm x CNNProm under fine-tuning, badge on the row border
x2 = MX + CW * 1.75
poly([(x2, MY + 4), (x2, MY + 2 * RH - 4)], NAVY, 2.2, start=True)
badge(x2, MY + RH, 2, NAVY)
# (3) secondary: leave-one-cluster-out column
rect(MX + 2 * CW, MY, CW, 2 * RH, fill="none", stroke=TEAL, sw=2.2, rx=0)
badge(MX + 2.5 * CW, MY + RH, 3, TEAL)

# Contrast table.
TY = 764
add(f'<line x1="18" y1="{TY}" x2="390" y2="{TY}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
text(22, TY - 6, "Contrast", weight="bold")
text(176, TY - 6, "Scientific question", weight="bold")
rows = [
    (1, INK, ["**Descriptive:**", "fine-tuning × local,", "for each model"],
     ["Does pre-training on other", "organisms add value to", "training on the target?"]),
    (2, NAVY, ["**Primary:**", "CapsProm × CNNProm,", "both fine-tuned"],
     ["Does CapsProm outperform", "CNNProm under the same", "transfer protocol?"]),
    (3, TEAL, ["**Secondary:**", "CapsProm × CNNProm,", "leave-one-cluster-out"],
     ["How far do the pretrained weights", "generalize to the target", "without local fitting?"]),
]
y = TY + 16
for n, col, left, right in rows:
    badge(26, y - 4, n, col)
    lines(38, y, left, color=INK)
    lines(176, y, right, color=GRAY)
    y += 3 * LEAD + 7
text(398, 820, "No arrow returns from the test to", color=MUTED, style="italic")
text(398, 833.5, "training or selection decisions.", color=MUTED, style="italic")

# ---------------------------------------------------------------- cross-panel routes, drawn last
# Checkpoint -> right lane -> fine-tuning init (B) and leave-one-cluster-out test (C).
TRUNK = 614
weight_flow([(590, 177), (TRUNK, 177), (TRUNK, 360), (292, 360), (292, 394)])
weight_flow([(TRUNK, 360), (TRUNK, 778), (600, 778)])
add(f'<text x="{TRUNK + 11}" y="512" font-family="{TEXT}" font-size="{BODY}" fill="{ORANGE}" font-weight="bold" '
    f'text-anchor="middle" transform="rotate(90 {TRUNK + 11} 512)">Leave-one-cluster-out: no weight fitting on D</text>')
# Trained models -> main test (C). No arrow ever returns upward.
data_flow([(590, 423), (603, 423), (603, 712), (600, 712)])
data_flow([(572, 550), (572, 686)])

add("</g>")

save(HERE, "transfer_protocol_flow", W, H, "CapsProm: pre-training, target training and contrasts")
