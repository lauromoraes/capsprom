"""Generate the model evaluation figure: the test, the metrics and the inference across clusters.

Sister figure of model_construction_flow.py, whose final models and out-of-fold threshold and
calibrator enter at the top. Labels are in English, like the thesis text; the caption lives in
model_evaluation_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python model_evaluation_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 364

begin(W, H, "CapsProm: testing and evaluating the models")


def pill(x, y, label, reported=False):
    """Status tag: solid grey outline and italic text for scores never reported (dashes are reserved), solid ink for the reported test."""
    w = round(len(label) * 5.25 + 14)
    if reported:
        rect(x, y, w, 14, fill="#FFFFFF", stroke=INK, sw=1, rx=7)
    else:
        rect(x, y, w, 14, fill="#FFFFFF", stroke=MUTED, sw=0.8, rx=7)
    text(x + w / 2, y + 10.5, label, anchor="middle", color=INK if reported else MUTED,
         style="normal" if reported else "italic", weight="bold" if reported else "normal")
    return w



# Laid out in the coordinates of the former panel C of model_construction_flow, moved up by 560.
add('<g transform="translate(0,-560)">')
box(222, 574, 190, 44, "Final models", ["each selected configuration, 10 seeds"])
box(428, 574, 194, 44, "Out-of-fold predictions", ["threshold and calibrator"])
# ---------------------------------------------------------------- panel C
padlock(330, 628)
text(347, 639, "Opened once, after selection", weight="bold", color=RED)
text(347, 652, "preregistered protocol", color=RED)
barrier(222, 660, 400, 10)

data_flow([(317, 618), (317, 680)])
data_flow([(525, 618), (525, 680)])
box(222, 680, 400, 52, "`test(D)` · published",
    ["threshold 0.5 (primary); OOF threshold and calibrator (secondary)", "predictions per record and seed"])
data_flow([(222, 706), (208, 706)])
box(18, 674, 190, 70, "Metrics per seed", ["MCC (primary), AUROC,", "Brier, log-loss, ECE"], top=4)
pill(78, 726, "reported", reported=True)

data_flow([(113, 744), (113, 760)])
chain = [("Dataset effect", ["median of paired", "MCC differences", "over seeds"]),
         ("Cluster effect", ["median of the datasets", "in the same", "dependency cluster"]),
         ("Test across clusters", ["two-sided Wilcoxon", "(≥ 10 clusters) and", "cluster bootstrap CI"]),
         ("Holm correction", ["*α* = 0.05 within", "each predeclared", "family"])]
bw, gap = 140, 12
for i, (head, rows) in enumerate(chain):
    x = 18 + i * (bw + gap)
    box(x, 760, bw, 70, head, rows, fill=L_GRAY)
    if i:
        data_flow([(x - gap, 795), (x, 795)])

# Families of contrasts
TY = 852
add(f'<line x1="18" y1="{TY}" x2="622" y2="{TY}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
text(22, TY - 6, "Family", weight="bold")
text(150, TY - 6, "Tuned CapsProm against, in this figure", weight="bold")
text(424, TY - 6, "In another figure or rule", weight="bold")
# Rows are told apart by their names alone, so the table reads in grayscale.
fams = [("Primary · Holm", "CNNProm, local (Exp. 2)", "transfer (Exp. 9)"),
        ("Secondary · Holm", "matched CNN (Exp. 3); best classical (Exp. 4)",
         "leave-one-cluster-out (Exp. 10)"),
        ("Descriptive", "reference (Exp. 4); ablations (Exp. 5–7)", "effect with CI; no *p*-value")]
for i, (fam, here, there) in enumerate(fams):
    y = TY + 17 + i * 19
    text(22, y, fam, weight="bold", color=INK)
    text(150, y, here, color=INK)
    text(424, y, there, color=GRAY)

add("</g>")

save(HERE, "model_evaluation_flow", W, H, "CapsProm: testing and evaluating the models")
