"""Generate the model construction figure: configuration per model and final refit.

Local setting only (one dataset D); the transfer setting has its own figure
(transfer_protocol_flow.py) and the test and inference its own as well
(model_evaluation_flow.py). Labels are in English, like the thesis text; the caption lives
in model_construction_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python model_construction_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 602
X0, X1 = 10, 630  # panel edges
PW = X1 - X0

begin(W, H, "CapsProm: building the models")


def pill(x, y, label, reported=False):
    """Status tag: solid grey outline and italic text for scores never reported (dashes are reserved), solid teal for the reported test."""
    w = round(len(label) * 5.25 + 14)
    if reported:
        rect(x, y, w, 14, fill=L_TEAL, stroke=TEAL, sw=1, rx=7)
    else:
        rect(x, y, w, 14, fill="#FFFFFF", stroke=MUTED, sw=0.8, rx=7)
    text(x + w / 2, y + 10.5, label, anchor="middle", color=TEAL if reported else MUTED,
         style="normal" if reported else "italic", weight="bold" if reported else "normal")
    return w


def stripe(y0, y1, label, note):
    rect(160, y0, X1 - 168, y1 - y0, fill="#FFFFFF", stroke=PANEL_LINE, sw=1, rx=4)
    text(168, y0 + 15, f"**{label}**  ·  *{note}*", color=NAVY)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Data or model flow")
config_flow([(196, 20), (226, 20)])
text(232, 24, "Derived or fixed configuration")
pill(410, 13, "not reported")
text(14, 46, "*D* = target dataset · *ê* = selected epoch")
add(f'<line x1="{X0}" y1="58" x2="{X1}" y2="58" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(66, 458, "A", "Configuration selection on `train(D)`, per model", width=PW)

rect(18, 120, 132, 244, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(84, 146, "`train(D)`", size=HEAD, weight="bold", anchor="middle")
lines(84, 164, ["published datasets", "source-provided negatives"], anchor="middle", color=GRAY)
lines(84, 214, ["5 inner folds", "grouped by", "homology"], anchor="middle", color=GRAY)
folds(23, 256, "D", NAVY, L_GRAY)
lines(84, 296, ["the same folds", "serve all", "models"], anchor="middle", color=MUTED, style="italic")

# Tuned CapsProm and the controls derived from its selected configuration
stripe(96, 276, "Tuned CapsProm", "two-stage search")
data_flow([(150, 163), (168, 163)])
box(168, 120, 150, 88, "Preliminary screening", ["Sobol, 64 configurations", "fold 0, seed 42",
                                                 "parsimony, *δ* = 0.01"], top=4)
pill(204, 190, "not reported")
data_flow([(318, 163), (332, 163)])
box(332, 120, 134, 88, "TPE search", ["fixed search space", "*K* = 50, *S* = 10, pruning", "mean inner MCC"], top=4)
pill(362, 190, "not reported")
data_flow([(466, 163), (480, 163)])
box(480, 120, 142, 88, "Selection", ["fewest parameters", "within *δ* = 0.01", "of the best trial"],
    fill=L_TEAL, stroke=TEAL, top=4)

config_flow([(492, 208), (492, 214), (399, 214), (399, 222)])
config_flow([(551, 208), (551, 222)])
box(332, 222, 134, 48, "Ablations", ["routing, representations,", "fusion"])
box(480, 222, 142, 48, "Matched CNN", ["parameter-matched, same", "stem, no capsules"])

# G0
stripe(284, 372, "Classical baselines", "exhaustive grid")
data_flow([(150, 334), (168, 334)])
rect(168, 306, 298, 58, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
lines(176, 321, ["logistic regression: *C* ∈ {0.01, 0.1, 1, 10}", "XGBoost: 3 × 2 × 2 = 12 configurations",
                 "3-mer, GC, skew; mean inner MCC"], color=GRAY)
pill(390, 346, "not reported")
data_flow([(466, 334), (480, 334)])
box(480, 306, 142, 58, "Selection per family", ["cheapest within 0.005", "of the best member,", "ranked by inner MCC"],
    fill=L_TEAL, stroke=TEAL)

# G1
stripe(380, 450, "CNNProm", "published architecture, no search")
box(168, 402, 298, 40, None, ["the paper's Table 2 architecture for *D*, if listed;",
                              "otherwise the architecture in its text"], fill="#FFFFFF", stroke=PURPLE)
config_flow([(466, 422), (480, 422)])
box(480, 402, 142, 40, "Fixed configuration", ["from the paper"], fill=L_TEAL, stroke=TEAL)

# ---------------------------------------------------------------- panel B
panel(468, 594, "B", "Final refit of each selected configuration", width=PW)
text(X1 - 8, 487, "every model and ablation; 10 seeds", anchor="end", color=MUTED, style="italic")

box(18, 500, 190, 82, "Epoch selection", ["5 folds × 10 seeds", "max 50, patience 15",
                                          "*ê* = lower median"], top=4)
pill(66, 564, "not reported")
data_flow([(208, 541), (222, 541)])
box(222, 500, 190, 82, "Final refit", ["all of `train(D)`, epoch *ê*,", "last-epoch weights",
                                        "classical: direct refit", "*sensitivity: fold ensemble*"], top=2)
box(428, 500, 194, 82, "OOF training predictions", ["from the fold models:", "calibrator and secondary",
                                                      "threshold, never from the test"], top=4)

save(HERE, "model_construction_flow", W, H, "CapsProm: building the models")
