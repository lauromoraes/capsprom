"""Motif-capsule pilot in the series style: a layer of motif capsules, routed from a dilated window of
primary capsules, between the primary capsules and one of four class layers. Slide version;
the thesis keeps motif_capsule_pilot.py.

Shapes from MotifCapsNet (src/capsprom/models/motif_caps.py) with window 9 and dilation 4, the design
of the class-layer comparison (fair comparison).
Synthetic task: TTGACA and TATAAT, spacer 15 to 19 bp in positives.

Usage: python motif_capsule_architecture.py
"""
import ast
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "docs" / "thesis" / "figures"))
from architecture_series import *  # noqa: E402,F403

src = (REPO / "src" / "capsprom" / "models" / "motif_caps.py").read_text(encoding="utf-8")
cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "MotifCapsNet")
init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
M = {a.arg: ast.literal_eval(v) for a, v in zip(init.args.kwonlyargs, init.args.kw_defaults) if v is not None}
M |= {"window": 9, "dilation": 4}  # the dilated motif layer of the class-layer comparison
P = M["length"] - M["kernel"] + 1  # stem and primary positions (primary conv is 1 x 1)
SPAN = (M["window"] - 1) * M["dilation"] + 1  # primary positions one window covers
REACH = SPAN + M["kernel"] - 1  # bp one motif capsule sees
Q = P - SPAN + 1  # motif positions
N_PRI, N_MOT = P * M["channels"], Q * M["motifs"]
assert (M["filters"], M["kernel"], M["primary_dim"], M["motif_dim"], M["routing_iterations"]) == (16, 6, 4, 8, 3)
assert (P, SPAN, REACH, Q, N_PRI, N_MOT) == (76, 33, 38, 44, 608, 176)


def trace(x, cy, w, h):
    rect(x - 3, cy - h / 2 - 3, w + 6, h + 6, fill="none", stroke=INK, sw=1.2, rx=11)


def synthetic_input(x, y, cell=6):
    """One-hot rows of TTGACA and TATAAT with the spacer between; the stem kernel (width 6) traced."""
    seq = [(i, b) for i, b in enumerate("TTGACA")] + [(i + 9, b) for i, b in enumerate("TATAAT")]
    for k, hexamer in enumerate(("TTGACA", "TATAAT")):
        text(x + (3 + 9 * k) * cell, y + 6, hexamer, size=TB, anchor="middle", family=MONO, weight="bold")
    oy = y + 12
    for r, base in enumerate("ACGT"):
        for i, b in seq:
            rect(x + i * cell, oy + r * cell, cell, cell, fill=NUC[base] if b == base else "#FFFFFF",
                 stroke=PANEL_LINE, sw=0.5, rx=0)
    rect(x - 0.8, oy - 0.8, 6 * cell + 1.6, 4 * cell + 1.6, fill="none", stroke=INK, sw=1.2, rx=1)
    text(x + 7.5 * cell, oy + 2 * cell + 3, "…", size=T, anchor="middle", color=GRAY)
    by = oy + 4 * cell + 5  # spacer bracket between the hexamers
    add(f'<path d="M{x + 6 * cell},{by - 2} v2 H{x + 9 * cell} v-2" fill="none" stroke="{GRAY}" stroke-width="0.8"/>')
    mt(x + 7.5 * cell, by + 12, "spacer", size=T, anchor="middle", color=GRAY)
    return x + 15 * cell + 8, oy + 2 * cell


def strip(x, cy, step=3):
    """Primary capsules by position (one column per position); one dilated window filled and traced."""
    n = SPAN + 4
    for p in range(n):
        on = 2 <= p < 2 + SPAN and (p - 2) % M["dilation"] == 0
        rect(x + p * step, cy - 14, step - 0.6, 28, fill=TEAL if on else L_TEAL, stroke="none", rx=0)
    rect(x, cy - 14, n * step - 0.6, 28, fill="none", stroke=TEAL, sw=1.6, rx=0)
    x0, x1 = x + 2 * step - 1, x + (1 + SPAN) * step
    rect(x0, cy - 16, x1 - x0 + 0.4, 32, fill="none", stroke=INK, sw=1.2, rx=1)
    mt((x0 + x1) / 2, cy - 21, "9 positions, every 4th", size=T, anchor="middle", color=GRAY)
    return x + n * step


def overview(top):
    cy1, cy2 = top + 46, top + 150
    xr, oy = synthetic_input(14, cy1 - 30)
    shape(56, cy1 + 40, f"4 × {M['length']}")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shape(xr + 87, cy1 + 40, f"{M['filters']} × {P}")
    x = xr + 102
    chip(x + 6, cy1, 40, ["1×1", "squash"])
    end = strip(x + 52, cy1)
    mt(end, cy1 + 40, f"{N_PRI} × {M['primary_dim']}", size=T, anchor="end", color=GRAY)
    arrows(cy1, (xr - 4, xr), (xr + 66, xr + 72), (x, x + 6), (x + 46, x + 52))
    poly([((x + 52 + end) / 2, cy1 + 16), ((x + 52 + end) / 2, cy1 + 47), (16, cy1 + 47), (16, cy2), (28, cy2)],
         NAVY, 1.3)
    # row 2: motif routing, motif capsules, class layer, score
    h = chip(28, cy2, 104, ["motif routing", "over 4 types"])
    trace(28, cy2, 104, h)
    for t in range(M["motifs"]):
        caps(144 + t * 8, cy2 - 20, 1, 8, 5)
    shape(158, cy2 + 40, f"{N_MOT} × {M['motif_dim']}")
    routing_loop(160, 80, cy2 - 17, f"{M['routing_iterations']} iterations", up=True)
    chip(190, cy2, 96, ["class layer", "(one of four)"])
    mt(300, cy2 + 4, "class score", size=T, color=GRAY)
    mt(386, cy2 + 58, "score: a logit, not in [0, 1]", size=T, anchor="end", color=GRAY, style="italic")
    arrows(cy2, (138, 144), (178, 190), (286, 296))
    mt(28, cy2 + 58, f"each motif capsule sees {REACH} bp", size=T, color=GRAY, style="italic")
    return cy2 + 64



H = 238
begin(W, H, "Motif-capsule pilot architecture")
overview(12)
save(HERE, "motif_capsule_architecture_slide", W, H, "Motif-capsule pilot architecture")
