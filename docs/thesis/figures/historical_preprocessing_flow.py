"""Generate the historical preprocessing figure of the appendix: the ten stages of the earlier
data scope, from the source studies to the audited partitions.

Replaces the TikZ column of dataset_processing_latex.tex with the house schematic style. Labels
are in English, like the thesis text; the caption lives in historical_preprocessing_flow.tex
(float and caption). Drawing helpers: schematic_svg.py.

Usage: python historical_preprocessing_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 262
BW, BH, GAP, ROW = 140, 64, 15, 90  # box width and height, gap between boxes, row pitch

begin(W, H, "CapsProm: historical preprocessing workflow")

STAGES = [
    [("Source studies", ["Bhandari et al.,", "CDBProm, CNNProm", "and GraphPro"]),
     ("Source normalization", ["heterogeneous records to", "labeled sequence sets"]),
     ("TSS-centered cropping", ["81-bp windows,", "−60 to +20"]),
     ("Class construction", ["source negatives or", "declared Bhandari", "shuffles"])],
    [("Cross-label collisions", ["conflicting sequences", "removed from", "both classes"]),
     (["Within-class", "deduplication"], ["one row per", "sequence and label"]),
     ("Alphabet filtering", ["only A, C, G and T"])],
    [("Partition definition", ["deterministic splits;", "exact-sequence groups", "kept whole"]),
     ("Constraint validation", ["length, labels,", "class counts, duplicates", "and overlap"]),
     ("Audited partitions", ["labeled sets used in the", "exploratory experiments"])],
]

for r, row in enumerate(STAGES):
    y = 12 + r * ROW
    for c, (head, rows) in enumerate(row):
        x = 18 + c * (BW + GAP)
        first, last = (r, c) == (0, 0), (r, c) == (2, len(row) - 1)
        box(x, y, BW, BH, head, rows, fill=L_GRAY if first else "#FFFFFF",
            stroke=INK if last else BOX_LINE, sw=1.6 if last else 1.0)
        if c:
            data_flow([(x - GAP, y + BH / 2), (x, y + BH / 2)])
    if r < len(STAGES) - 1:  # return to the start of the next row, in the gap between rows
        xe = 18 + (len(row) - 1) * (BW + GAP) + BW / 2
        ym = y + BH + (ROW - BH) / 2
        data_flow([(xe, y + BH), (xe, ym), (18 + BW / 2, ym), (18 + BW / 2, y + ROW)])

save(HERE, "historical_preprocessing_flow", W, H, "CapsProm: historical preprocessing workflow")
