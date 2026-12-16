"""Generate the transfer evaluation figure: the two test sets and the three contrasts.

Sister figure of transfer_protocol_flow.py, whose trained models and pretrained checkpoint
enter at the top. Labels are in English, like the thesis text; the caption lives in
transfer_contrasts_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python transfer_contrasts_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 344
begin(W, H, "CapsProm: evaluation and contrasts of the transfer protocol")
# Laid out in the coordinates of the former panel C of transfer_protocol_flow, moved up by 564.
add('<g transform="translate(0,-564)">')

# Inputs from transfer_protocol_flow
box(18, 596, 182, 36, "Local and fine-tuned models", ["final refits on `train(D)`"])
box(210, 596, 180, 36, "Checkpoint", ["*θ*_{0}(*D*, *s*, *g*), as pretrained"], fill=L_ORANGE, stroke=ORANGE)

padlock(398, 638)
text(415, 649, "Opened once, after selection", size=BODY, weight="bold", color=RED)
text(415, 662, "preregistered protocol", size=BODY, color=RED)
barrier(398, 668, 226, 10)

box(398, 688, 200, 48, "`test(D)` · reconstructed", ["leave-one-cluster-out: *θ*_{0} as is",
                                                      "no further training step"])
box(398, 754, 200, 48, "`test(D)` · published", ["source-provided negatives", "local and fine-tuned models"])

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
    poly([(MX + CW * 0.3, cy), (MX + CW * 1.45, cy)], GRAY, 1.2, start=True)
    badge(MX + CW, cy, 1, GRAY)
# (2) primary: CapsProm x CNNProm under fine-tuning, badge on the row border
x2 = MX + CW * 1.75
poly([(x2, MY + 4), (x2, MY + 2 * RH - 4)], NAVY, 2.2, start=True)
badge(x2, MY + RH, 2, NAVY)
# (3) secondary: CapsProm x CNNProm under leave-one-cluster-out, drawn like (2)
x3 = MX + CW * 2.75
poly([(x3, MY + 4), (x3, MY + 2 * RH - 4)], TEAL, 2.2, start=True)
badge(x3, MY + RH, 3, TEAL)

# Contrast table.
TY = 764
add(f'<line x1="18" y1="{TY}" x2="390" y2="{TY}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
text(22, TY - 6, "Contrast", weight="bold")
text(176, TY - 6, "Scientific question", weight="bold")
rows = [
    (1, GRAY, ["**Descriptive:**", "fine-tuning × local,", "for each model"],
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

# Routes drawn last; both cross the barrier, neither crosses the other.
weight_flow([(390, 614), (603, 614), (603, 712), (598, 712)])
data_flow([(109, 596), (109, 588), (614, 588), (614, 778), (598, 778)])

add("</g>")

save(HERE, "transfer_contrasts_flow", W, H, "CapsProm: evaluation and contrasts of the transfer protocol")
