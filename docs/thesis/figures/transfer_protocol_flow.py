"""Generate the CapsProm pre-training and target training flow figure.

The evaluation and contrasts have their own figure (transfer_contrasts_flow.py).

Labels are in English, like the thesis text; the caption lives in
transfer_protocol_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python transfer_protocol_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 604
begin(W, H, "CapsProm: pre-training outside the target cluster and training on the target")
# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Data or model flow")
weight_flow([(196, 20), (226, 20)])
text(232, 24, "Weight transfer")
config_flow([(366, 20), (396, 20)])
text(402, 24, "Configuration or exclusion rule")

# Barriers are labelled where they stand; the legend keeps only the three arrow styles.
text(14, 46, "*D* = target dataset · *C* = dependency cluster of *D* · *θ*_{0} = pretrained checkpoint · "
             "*s* = seed", color=INK)
text(14, 46 + LEAD + 2, "*g* = model (tuned CapsProm or CNNProm) · *ê* = epoch selected on the folds of *D*",
     color=INK)
text(596, 46 + LEAD + 2, "Both models: same protocol", anchor="end", weight="bold")
add(f'<line x1="10" y1="74" x2="598" y2="74" stroke="{PANEL_LINE}" stroke-width="1"/>')
# Everything below the legend is drawn 4 units higher.
add('<g transform="translate(0,-4)">')

# ---------------------------------------------------------------- panel A
A0, A1 = 86, 352
panel(A0, A1, "A", "Pre-training outside the target cluster")

box(18, 116, 154, 78, "Donor training",
    ["datasets outside *C* (of 36)", "reconstructed datasets", "+ genomic GC-matched", "negatives"])
# the cross is drawn, not typed: no Latin Modern font has the glyph
for x1, x2 in ((22.5, 29.5), (29.5, 22.5)):
    add(f'<line x1="{x1}" y1="203" x2="{x2}" y2="210" stroke="{RED}" stroke-width="1.6" stroke-linecap="round"/>')
lines(34, 211, ["test partitions and", "source-provided negatives", "stay out of the pool"], color=GRAY,
      style="italic")

barrier(182, 118, 11, 88)
text(198, 220, "*E*(*C*)", size=HEAD, weight="bold", color=RED)
data_flow([(172, 155), (206, 155)])

box(206, 132, 112, 46, "`pool(C)`", ["donors − *E*(*C*)"], fill="#FFFFFF", stroke=BOX_LINE)  # three box fills at most: gray, purple, orange
lines(262, 192, ["≈ 200,000 records;", "84–88% from iPro-MP"], color=MUTED, style="italic", anchor="middle")

box(120, 268, 120, 42, "Records of *C*", ["training and test"], fill=L_GRAY)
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
box(504, 146, 86, 62, "Checkpoint", ["*θ*_{0}(*D*, *s*, *g*)", "one per target ×", "seed × model"],
    fill=L_ORANGE, stroke=ORANGE)

box(262, 270, 214, 74, "Architecture per target and model",
    ["tuned CapsProm: inner search on *D*", "CNNProm: published, applicable to *D*",
     "same in pre-training and fine-tuning"], fill="#FFFFFF", stroke=PURPLE, top=6)
config_flow([(411, 270), (411, 242)])
text(404, 260, "configuration only", color=PURPLE, style="italic", anchor="end")
text(369, 340, "no sample or weight from D", color=PURPLE, style="italic", anchor="middle")

lines(500, 228, ["whole flow repeated", "for each of 10 seeds"], color=MUTED, style="italic")  # sharing of θ0: caption

# ---------------------------------------------------------------- panel B
B0, B1 = 368, 600
panel(B0, B1, "B", "Training on the target: local and fine-tuning")

box(18, 440, 112, 70, "`train(D)`", ["published datasets", "source-provided", "negatives"])
data_flow([(74, 440), (74, 423), (138, 423)])
data_flow([(74, 510), (74, 529), (138, 529)])

box(140, 396, 160, 54, "Fine-tuning", ["initialization: *θ*_{0}(*D*, *s*, *g*)", "same target, seed and model"],
    fill=L_ORANGE, stroke=ORANGE)
box(140, 456, 160, 44, None, ["all layers; learning rate, batch", "and optimizer of the selected",
                              "configuration, fresh state"], fill=L_ORANGE, stroke=ORANGE)
box(140, 508, 160, 42, "Local", ["random initialization"], fill=L_GRAY)

data_flow([(300, 423), (316, 423)])
data_flow([(300, 529), (316, 529)])
rect(316, 396, 132, 154, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(382, 413, "Same recipe", size=HEAD, weight="bold", anchor="middle")
text(382, 427, "on each path", anchor="middle", color=GRAY)
text(382, 445, "5 inner folds of *D*", anchor="middle", color=GRAY)
folds(320, 451, "D", NAVY, L_GRAY)
lines(382, 482, ["max 50 epochs", "patience 15", "epoch = lower median", "of the best epochs", "of the folds"],
      anchor="middle", color=GRAY)

data_flow([(448, 423), (462, 423)])
data_flow([(448, 529), (462, 529)])
box(462, 396, 128, 54, "Final refit", ["all of `train(D)`", "at epoch *ê*_{FT}"])
box(462, 496, 128, 54, "Final refit", ["all of `train(D)`", "at epoch *ê*_{loc}"])
lines(526, 466, ["ê_{FT} and ê_{loc} may", "differ"], anchor="middle", color=MUTED, style="italic")

text(140, 566, "Sensitivity analysis: ensemble of the fold checkpoints.",
     color=MUTED, style="italic")

# ---------------------------------------------------------------- cross-panel routes, drawn last
# Checkpoint -> right lane -> fine-tuning initialization (B).
TRUNK = 614
weight_flow([(590, 177), (TRUNK, 177), (TRUNK, 360), (292, 360), (292, 394)])

add("</g>")

save(HERE, "transfer_protocol_flow", W, H, "CapsProm: pre-training and target training")
