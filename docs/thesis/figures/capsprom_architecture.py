"""CapsProm reference architecture in the architecture-series style, as two figures.

capsprom_architecture: (A) the data flow with the reference shapes for 81-bp and 251-bp windows,
(B) the 17 bases one primary capsule sees, block widths proportional to sequence positions.
capsprom_class_capsules (its own generator imports this one): (A) the class capsules computed
from one primary capsule, with the routing update, (B) a convolution unit beside a capsule.
Panel A of the first figure follows the box-and-arrow figures of capsule networks for biological
sequences (Wang et al. 2019; Nguyen et al. 2019); the class-capsule detail their per-class
diagrams; the unit-versus-capsule panel the comparison of De Sousa Ribeiro et al. (2022).
Every dimension is read from the defaults of `CapsPromConfig` and checked by asserts.

Usage: python capsprom_architecture.py
"""
import ast
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
from architecture_series import *  # noqa: E402,F403

src = (REPO / "src" / "capsprom" / "models" / "capsprom.py").read_text(encoding="utf-8")
cls = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "CapsPromConfig")
CFG = {s.target.id: ast.literal_eval(s.value) for s in cls.body if isinstance(s, ast.AnnAssign) and s.value is not None}


def dims(length):
    c = CFG
    stem = length - c["convolution_kernel"] + 1
    positions = (stem - c["primary_kernel"]) // c["primary_stride"] + 1
    return {"L": length, "F": c["convolution_filters"], "k": c["convolution_kernel"], "stem": stem,
            "kp": c["primary_kernel"], "s": c["primary_stride"], "C": c["primary_channels"], "d_in": c["primary_dim"],
            "P": positions, "N": c["primary_channels"] * positions, "d_out": c["output_dim"],
            "r": c["routing_iterations"], "field": c["primary_kernel"] - 1 + c["convolution_kernel"]}


d, e = dims(81), dims(251)
assert (d["stem"], d["P"], d["N"], d["field"], e["stem"], e["P"], e["N"]) == (73, 33, 1056, 17, 243, 118, 3776)
assert (d["F"], d["C"], d["d_in"], d["d_out"], d["r"]) == (256, 32, 8, 16, 3)


def shapes(x, y, s81, s251, anchor="middle"):
    mt(x, y, s81, size=T, anchor=anchor, color=GRAY)
    mt(x, y + 13, s251, size=T, anchor=anchor, color=GRAY, style="italic")


def overview(top):
    cy1, cy2 = top + 44, top + 162
    xr, _ = dna_input(14, cy1 - 30)
    shapes(46, cy1 + 40, f"4 × {d['L']}", f"4 × {e['L']}")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shapes(xr + 87, cy1 + 40, f"{d['F']} × {d['stem']}", f"{e['F']} × {e['stem']}")
    x = xr + 102
    chip(x + 6, cy1, 44, ["conv", "squash"])
    for i in range(4):
        caps(x + 56 + i * 9, cy1 - 20, 1, 8, 5)
    text(x + 92, cy1 + 4, "…", size=T, color=GRAY)
    shapes(x + 72, cy1 + 40, f"{d['N']:,} × {d['d_in']}", f"{e['N']:,} × {e['d_in']}")
    arrows(cy1, (xr - 4, xr), (xr + 66, xr + 72), (x, x + 6), (x + 50, x + 56))
    poly([(x + 74, cy1 + 22), (x + 74, cy1 + 26), (x + 106, cy1 + 26), (x + 106, cy1 + 62), (16, cy1 + 62), (16, cy2), (28, cy2)], NAVY, 1.3)
    chip(28, cy2, 84, ["votes", "**û**_{$j$|$i$} = **W**_{$ij$}**u**_{$i$}"], math=True)
    for j in range(2):
        caps(118 + j * 8, cy2 - 20, 1, 8, 5)
    shapes(125, cy2 + 40, f"2 × {d['N']:,} × {d['d_out']}", f"2 × {e['N']:,} × {e['d_out']}")
    chip(148, cy2, 100, ["Σ_{$i$} $c$_{$ij$}**û**_{$j$|$i$}", "squash"], math=True)
    caps(270, cy2 - 12, 8, 1, 5)
    caps(270, cy2 + 7, 8, 1, 5)
    mt(267, cy2 - 7.5, "**v**_{0}", size=T, anchor="end")
    mt(267, cy2 + 11.5, "**v**_{1}", size=T, anchor="end")
    shapes(290, cy2 + 40, f"2 × {d['d_out']}", f"2 × {e['d_out']}")
    score_bars(320, cy2, 60)
    arrows(cy2, (112, 118), (132, 148), (248, 254), (312, 318))
    routing_loop(290, 210, cy2 - 14, f"{d['r']} iterations", up=True)
    mt(386, cy2 + 70, "score $f$ = ‖**v**_{1}‖ / (‖**v**_{0}‖ + ‖**v**_{1}‖)", size=T, anchor="end", color=GRAY)
    text(28, cy2 + 70, "shapes: 81 bp,", size=T, color=GRAY)
    text(104, cy2 + 70, "251 bp", size=T, color=GRAY, style="italic")
    return cy2 + 76


def field(top):
    """One primary capsule traced back to its 17 input bases; widths proportional to positions."""
    U, CH = 1.4, 7
    mid = top + 56
    x_in, w_in = 20, d["L"] * U
    top_in = mid - 2 * CH
    random.seed(7)
    seq = "".join(random.choice("ACGT") for _ in range(d["L"]))
    for q, b in enumerate(seq):
        rect(x_in + q * U, top_in + "ACGT".index(b) * CH, U, CH, fill=NUC[b], stroke="none", rx=0)
    rect(x_in, top_in, w_in, 4 * CH, fill="none", stroke=BOX_LINE, sw=0.8, rx=0)
    x_st, w_st, h = x_in + w_in + 20, d["stem"] * U, 60
    x_pc, w_pc = x_st + w_st + 20, d["P"] * U
    tb = mid - h / 2
    rect(x_st, tb, w_st, h, fill=L_GRAY, stroke=BOX_LINE, rx=0)
    rect(x_pc, tb, w_pc, h, fill=L_TEAL, stroke=TEAL, sw=1.6, rx=0)
    band = h / 8
    for t in range(1, 8):  # 8 of the 32 capsule types drawn as bands
        add(f'<line x1="{x_pc}" y1="{tb + t * band}" x2="{x_pc + w_pc}" y2="{tb + t * band}" stroke="{TEAL}" stroke-width="0.4"/>')
    for cx, name, n in ((x_in + w_in / 2, "input", d["L"]), (x_st + w_st / 2, "stem", d["stem"]),
                        (x_pc + w_pc / 2, "primary", d["P"])):
        text(cx, tb - 8, name, size=T, anchor="middle")
        text(cx, tb + h + 15, f"{n} positions", size=T, anchor="middle", color=GRAY)
    arrows(mid, (x_in + w_in + 4, x_st - 4), (x_st + w_st + 4, x_pc - 4))
    p = 12
    cell_y, s0 = tb + 2 * band, p * d["s"]
    rect(x_pc + p * U, cell_y, U, band, fill=INK, stroke=INK, sw=0.8, rx=0)
    rect(x_st + s0 * U, tb, d["kp"] * U, h, fill="none", stroke=INK, sw=1.2, rx=0)
    rect(x_in + s0 * U, top_in, d["field"] * U, 4 * CH, fill="none", stroke=INK, sw=1.2, rx=0)
    for (xa, ya), (xb, yb) in [((x_pc + p * U, cell_y), (x_st + (s0 + d["kp"]) * U, tb)),
                               ((x_pc + p * U, cell_y + band), (x_st + (s0 + d["kp"]) * U, tb + h)),
                               ((x_st + s0 * U, tb), (x_in + (s0 + d["field"]) * U, top_in)),
                               ((x_st + s0 * U, tb + h), (x_in + (s0 + d["field"]) * U, top_in + 4 * CH))]:
        add(f'<line x1="{xa}" y1="{ya}" x2="{xb}" y2="{yb}" stroke="{INK}" stroke-width="0.6" stroke-dasharray="1.5 2"/>')
    mt(x_in + (s0 + d["field"] / 2) * U, top_in + 4 * CH + 13, f"{d['field']} bp", size=T, anchor="middle")
    vx = x_pc + w_pc + 16
    caps(vx, tb + 6, 1, d["d_in"], 6)
    add(f'<line x1="{x_pc + (p + 1) * U}" y1="{cell_y + band / 2}" x2="{vx - 2}" y2="{tb + 30}" stroke="{INK}" '
        f'stroke-width="0.6" stroke-dasharray="1.5 2"/>')
    mt(vx + 10, tb + 24, "**u**_{$i$}", size=T)
    mt(vx + 10, tb + 40, "‖**u**_{$i$}‖ < 1", size=T, color=GRAY)
    return tb + h + 22


def inside(top):
    """Class capsules from one primary capsule u_i: two vote rows, coupled sum, squash, length."""
    ux, uy = 20, top + 34
    caps(ux, uy, 1, d["d_in"], 6)
    mt(ux + 3, uy - 6, "**u**_{$i$}", size=T, anchor="middle")
    rows = [(top + 18, 0, "non-promoter", 0.15), (top + 106, 1, "promoter", 0.85)]
    for ry, j, name, s in rows:
        cy = ry + 12
        data_flow([(ux + 8, uy + 24), (58, cy)])
        mt(42, cy + (-10 if j == 0 else 18), f"**W**_{{$i${j}}}", size=T, anchor="middle", color=GRAY)
        rect(60, ry, 66, 24, fill=L_TEAL, stroke=TEAL, sw=1.6, rx=0)
        mt(93, cy + 4, f"**û**_{{{j}|$i$}}", size=T, anchor="middle")
        mt(93, ry - 4, f"{d['N']:,} votes", size=T, anchor="middle", color=GRAY)
        mt(146, cy - 5, f"$c$_{{$i${j}}}", size=T, anchor="middle", color=GRAY)
        add(f'<circle cx="172" cy="{cy}" r="9" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
        text(172, cy + 4, "Σ", size=T, anchor="middle")
        h = chip(196, cy, 50, ["squash"])
        mt(188, cy - 12, f"**s**_{{{j}}}", size=T, anchor="middle", color=GRAY)
        caps(256, cy - 3, 16, 1, 4)
        mt(288, cy - 8, f"**v**_{{{j}}}", size=T, anchor="middle")
        arrows(cy, (126, 163), (181, 196), (246, 254), (322, 330))
        mt(330, cy - 8, name, size=T, color=GRAY)
        rect(330, cy - 3, 56, 7, fill="#FFFFFF", stroke=BOX_LINE, sw=0.6, rx=1)
        rect(330, cy - 3, round(56 * s, 1), 7, fill=GRAY if j else BOX_LINE, stroke="none", rx=1)
        add(f'<path d="M288,{cy + 6} C288,{cy + 28} 146,{cy + 28} 146,{cy + 6}" fill="none" stroke="{PURPLE}" '
            f'stroke-width="1.3" stroke-dasharray="1.5 2.5" marker-end="url(#a-purple)"/>')
    mid = top + 70
    mt(217, mid + 4, "$b$_{$ij$} ← $b$_{$ij$} + **û**_{$j$|$i$} · **v**_{$j$}", size=T, anchor="middle", color=PURPLE)
    mt(217, mid + 18, "$c$_{$ij$} = softmax over $j$ of $b$_{$ij$}", size=T, anchor="middle", color=PURPLE)
    return top + 150


def unit(top):
    """A convolution unit (scalars in, one scalar out) beside a capsule (vectors in, one vector out)."""
    cy = top + 30
    for k, lab in enumerate(("scalar", "⋮", "scalar")):
        mt(52, cy - 16 + k * 16, lab, size=T, anchor="end" if k != 1 else "end", color=GRAY)
    for k in (0, 2):
        data_flow([(56, cy - 20 + k * 16), (80, cy)])
    add(f'<circle cx="90" cy="{cy}" r="9" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
    text(90, cy + 4, "Σ", size=T, anchor="middle")
    chip(110, cy, 44, ["ReLU"])
    arrows(cy, (99, 110), (154, 162))
    text(164, cy + 4, "scalar", size=T)
    text(20, cy + 40, "scalars in, one scalar out", size=T, color=GRAY)
    add(f'<line x1="200" y1="{top + 4}" x2="200" y2="{top + 66}" stroke="{PANEL_LINE}" stroke-width="1"/>')
    for k, lab in enumerate(("**u**_{1}", "⋮", "**u**_{$N$}")):
        mt(226, cy - 16 + k * 16, lab, size=T, anchor="end")
    for k in (0, 2):
        data_flow([(230, cy - 20 + k * 16), (256, cy)])
    add(f'<circle cx="266" cy="{cy}" r="9" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
    text(266, cy + 4, "Σ", size=T, anchor="middle")
    chip(286, cy, 52, ["squash"])
    caps(346, cy - 3, 8, 1, 4)
    arrows(cy, (275, 286), (338, 344))
    mt(362, cy - 8, "**v**_{$j$}", size=T, anchor="middle")
    text(212, cy + 40, "vectors in, one vector out", size=T, color=GRAY)
    return top + 80


def figure(name, parts, title):
    """Stack lettered panels (letter, title, drawing function, height) and save <name>.{svg,pdf} here."""
    y, layout = 6, []
    for letter, head, fn, height in parts:
        layout.append((y, letter, head, fn, height))
        y += height + 8
    begin(W, y, title)
    for y0, letter, head, fn, height in layout:
        panel(y0, y0 + height, letter, head, width=W - 20)
        fn(y0 + 24)
    save(HERE, name, W, y, title)


if __name__ == "__main__":
    figure("capsprom_architecture", [("A", "Data flow and tensor shapes", overview, 262),
                                     ("B", f"The {d['field']} bases one primary capsule sees", field, 128)],
           "CapsProm reference architecture")
