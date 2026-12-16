"""Shared drawing pieces of the architecture series (style fixed by the CNNProm figure).

Import after `schematic_svg` is on sys.path. Text at T = 11.5 units on a 400-unit canvas
prints at about 11.4 pt on a 140 mm Beamer frame.
"""
from schematic_svg import *  # noqa: F403

T, TB, W = 11.5, 9.5, 400
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
SEQ = "TTGACAAT"


def tint(c, a=0.25):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(round(255 - (255 - v) * a) for v in (r, g, b))


def dna_input(x, y, cell=8, kernel=3):
    """Sequence row (25 % tints, ink letters) over its one-hot matrix; one kernel window traced in ink.
    Returns (x where the first arrow starts, centre line y)."""
    for i, b in enumerate(SEQ):
        rect(x + i * cell, y, cell, cell + 2, fill=tint(NUC[b]), stroke="#FFFFFF", sw=0.5, rx=0)
        text(x + i * cell + cell / 2, y + cell - 0.3, b, size=8, anchor="middle", weight="bold")
    oy = y + cell + 6
    for r, b in enumerate("ACGT"):
        for i, s in enumerate(SEQ):
            rect(x + i * cell, oy + r * cell, cell, cell, fill=NUC[b] if s == b else "#FFFFFF",
                 stroke=PANEL_LINE, sw=0.5, rx=0)
    rect(x - 0.8, oy - 0.8, kernel * cell + 1.6, 4 * cell + 1.6, fill="none", stroke=INK, sw=1.2, rx=1)
    text(x + len(SEQ) * cell + 2, oy + 2 * cell + 3, "…", size=T, color=GRAY)
    return x + len(SEQ) * cell + 14, oy + 2 * cell


def cells(x, y, cols, rows, size=6, fill=L_GRAY, stroke=BOX_LINE):
    for i in range(cols):
        for j in range(rows):
            rect(x + i * size, y + j * size, size, size, fill=fill, stroke=stroke, sw=0.5, rx=0)


def caps(x, y, cols, rows, size=6):
    """Capsules: teal cells with the heavier 1.6 outline (the grayscale cue of capsule layers)."""
    cells(x, y, cols, rows, size, fill=L_TEAL, stroke=TEAL)
    rect(x, y, cols * size, rows * size, fill="none", stroke=TEAL, sw=1.6, rx=0)


def chip(x, cy, w, rows, math=False):
    h = 8 + 13 * len(rows)
    rect(x, cy - h / 2, w, h, fill="#FFFFFF", stroke=BOX_LINE, rx=h / 2 if len(rows) == 1 else 9)
    for k, r in enumerate(rows):
        (mt if math else text)(x + w / 2, cy - h / 2 + 15.5 + 13 * k, r, size=T, anchor="middle")
    return h


def arrows(cy, *pairs):
    for a, b in pairs:
        data_flow([(a, cy), (b, cy)])


def shape(x, y, s):
    mt(x, y, s, size=T, anchor="middle", color=GRAY)


def score_bars(bx, cy, track, labels=("non-promoter", "promoter"), scores=(0.15, 0.85)):
    """Two outputs as bars on a [0, 1] track, names above; lengths illustrative."""
    for k, (lab, s) in enumerate(zip(labels, scores)):
        y = cy - 16 + 31 * k  # the arrow at cy passes between the two rows
        mt(bx, y - 3, lab, size=T, color=GRAY)
        rect(bx, y, track, 7, fill="#FFFFFF", stroke=BOX_LINE, sw=0.6, rx=1)
        rect(bx, y, round(track * s, 1), 7, fill=GRAY if k else BOX_LINE, stroke="none", rx=1)


def routing_loop(x_from, x_to, y, label, up=False):
    """Routing iteration: dotted purple curve from the class capsules back to the coupling step."""
    s = -1 if up else 1
    add(f'<path d="M{x_from},{y} C{x_from},{y + s * 22} {x_to},{y + s * 22} {x_to},{y + s * 3}" fill="none" '
        f'stroke="{PURPLE}" stroke-width="1.3" stroke-dasharray="1.5 2.5" marker-end="url(#a-purple)"/>')
    mt((x_from + x_to) / 2, y + (-24 if up else 30), label, size=T, anchor="middle", color=PURPLE)
