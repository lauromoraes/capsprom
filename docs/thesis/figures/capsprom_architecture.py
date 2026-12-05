"""CapsProm reference architecture: data flow with tensor shapes, the bases one primary capsule
sees, a close-up of the class capsules, and a convolution unit beside a capsule.

Panel A uses the box-and-arrow idiom of the capsule papers on biological sequences with the
tensor shape of both windows under each block; panel B traces one primary capsule back to the
input at a scale proportional to sequence positions; panel C follows the per-class computation
diagrams of Wang et al. (2019) and Nguyen et al. (2019); panel D the neuron-versus-capsule
comparison of De Sousa Ribeiro et al. (2022). Every dimension is read from the defaults of
`CapsPromConfig` in src/capsprom/models/capsprom.py, so the figure follows the model code.
Capsule blocks carry a heavier teal outline so they stay distinct from scalar maps in grayscale.

Usage: python capsprom_architecture.py [--check]
"""
import ast
import html
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from schematic_svg import *  # noqa: E402,F403

MATH = re.compile(r"(\$[^$]*\$|[_^]\{[^{}]*\})")


def _plain(s):
    """$x$ italic (scalars); **x** bold upright (vectors and matrices, as mathbf in the text)."""
    def run(t):
        if t.startswith("$"):
            return f'<tspan font-style="italic">{html.escape(t[1:-1])}</tspan>'
        if t.startswith("**"):
            return f'<tspan font-weight="bold">{html.escape(t[2:-2])}</tspan>'
        return html.escape(t)
    return "".join(run(t) for t in re.split(r"(\$[^$]*\$|\*\*[^*]+\*\*)", s) if t)


def mt(x, y, s, size=BODY, color=INK, anchor="start", weight="normal", style="normal"):
    """Text with $italic$ runs and one level of _{sub} / ^{sup}; the baseline is restored after each."""
    parts, back = [], 0.0
    for tok in MATH.split(s):
        if not tok:
            continue
        if tok[0] in "_^" and tok[1] == "{":
            shift = size * 0.28 if tok[0] == "_" else -size * 0.36
            parts.append(f'<tspan dy="{shift - back:g}" font-size="{size * 0.72:g}">{_plain(tok[2:-1])}</tspan>')
            back = shift
        else:
            dy = f' dy="{-back:g}"' if back else ""
            parts.append(f"<tspan{dy}>{_plain(tok)}</tspan>")
            back = 0.0
    add(f'<text x="{x}" y="{y}" font-family="{TEXT}" font-size="{size}" fill="{color}" font-weight="{weight}" '
        f'font-style="{style}" text-anchor="{anchor}">{"".join(parts)}</text>')


SRC = Path(__file__).resolve().parents[3] / "src" / "capsprom" / "models" / "capsprom.py"


def config_defaults():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "CapsPromConfig")
    return {s.target.id: ast.literal_eval(s.value) for s in cls.body
            if isinstance(s, ast.AnnAssign) and s.value is not None}


CFG = config_defaults()


def dims(length):
    """Tensor sizes of the reference architecture for a window of `length` bp."""
    c = CFG
    stem = length - c["convolution_kernel"] + 1  # CapsPromConfig.primary_positions, first step
    positions = (stem - c["primary_kernel"]) // c["primary_stride"] + 1
    n = c["primary_channels"] * positions
    return {
        "L": length, "A": c["input_channels"], "F": c["convolution_filters"], "k": c["convolution_kernel"],
        "stem": stem, "kp": c["primary_kernel"], "s": c["primary_stride"], "C": c["primary_channels"],
        "d_in": c["primary_dim"], "P": positions, "N": n, "J": c["output_capsules"], "d_out": c["output_dim"],
        "r": c["routing_iterations"], "hidden": c["decoder_hidden"], "recon": length * c["input_channels"],
        "votes": n * c["output_capsules"] * c["primary_dim"] * c["output_dim"],
        # bases of the input seen by one primary capsule: (kp - 1) stem steps plus one stem window
        "field": c["primary_kernel"] - 1 + c["convolution_kernel"],
    }


D81, D251 = dims(81), dims(251)


D81, D251 = dims(81), dims(251)
assert (D81["stem"], D81["P"], D81["N"]) == (73, 33, 1056), D81
assert (D251["stem"], D251["P"], D251["N"]) == (243, 118, 3776), D251
if "--check" in sys.argv:
    print(D81, D251, sep=chr(10))
    sys.exit(0)

W, H = 640, 716
PW = 620
CAPS_SW = 1.6  # outline of capsule blocks: second cue besides the teal fill
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
d, e = D81, D251

begin(W, H, "CapsProm reference architecture")


def mbox(x, y, w, h, head, rows, fill="#FFFFFF", stroke=BOX_LINE, dash=None):
    """Box with a bold head and math-aware body lines, vertically centred."""
    rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, sw=CAPS_SW if stroke == TEAL else 1.0)
    y0 = y + (h - (HEAD + 3 + len(rows) * LEAD - 3)) / 2 + HEAD * 0.8
    text(x + w / 2, y0, head, size=HEAD, weight="bold", anchor="middle")
    for i, s in enumerate(rows):
        mt(x + w / 2, y0 + HEAD + 3 + i * LEAD, s, anchor="middle", color=GRAY)


def vec(x, y, n, size, fill, horizontal=False, filled=None):
    """A capsule vector as n cells; `filled` cells (from the start) are shaded."""
    for k in range(n):
        cx, cy = (x + k * size, y) if horizontal else (x, y + k * size)
        shade = fill if filled is None or k < filled else "#FFFFFF"
        rect(cx, cy, size, size, fill=shade, stroke=TEAL, sw=0.6, rx=0)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (40, 20)])
text(46, 24, "data")
add(f'<line x1="92" y1="20" x2="118" y2="20" stroke="{GRAY}" stroke-width="1.2" stroke-dasharray="4 3"/>')
text(124, 24, "training only")
add(f'<path d="M206,24 a7,7 0 1 1 10,0" fill="none" stroke="{PURPLE}" stroke-width="1.2" '
    f'stroke-dasharray="2 2" marker-end="url(#a-purple)"/>')
text(230, 24, "routing iteration")
rect(322, 14, 16, 11, fill=L_GRAY, stroke=BOX_LINE, rx=1)
text(344, 24, "scalar maps")
rect(420, 14, 16, 11, fill=L_TEAL, stroke=TEAL, sw=CAPS_SW, rx=1)
text(442, 24, "capsules (vectors)")

# ---------------------------------------------------------------- panel A
panel(40, 222, "A", "Data flow and tensor shapes", width=PW)
text(620, 59, "shapes: 81 bp, *251 bp*", anchor="end", color=GRAY)
BX, BW, BY, BH = 20, 92, 68, 64
blocks = [
    ("Input", ["one-hot", "A, C, G, T"], "#FFFFFF", BOX_LINE,
     (f"{d['A']} × {d['L']}", f"{e['A']} × {e['L']}")),
    ("Stem", [f"{d['F']} filters", f"width {d['k']}, ReLU"], L_GRAY, BOX_LINE,
     (f"{d['F']} × {d['stem']}", f"{e['F']} × {e['stem']}")),
    ("Primary caps.", [f"{d['C']} types, $d$ = {d['d_in']}", f"width {d['kp']}, stride {d['s']}", "squash"],
     L_TEAL, TEAL, (f"{d['N']:,} × {d['d_in']}", f"{e['N']:,} × {e['d_in']}")),
    ("Votes", ["**W**_{$ij$}**u**_{$i$}", f"{d['d_in']} → {d['d_out']} per pair"], L_TEAL, TEAL,
     (f"{d['J']} × {d['N']:,} × {d['d_out']}", f"{e['J']} × {e['N']:,} × {e['d_out']}")),
    ("Class caps.", [f"{d['r']} routing", "iterations", "squash"], L_TEAL, TEAL,
     (f"{d['J']} × {d['d_out']}", f"{e['J']} × {e['d_out']}")),
    ("Score", ["‖**v**_{1}‖ relative to", "‖**v**_{0}‖ + ‖**v**_{1}‖"], "#FFFFFF", INK, ("1", "1")),
]
xs = [BX + i * (BW + 9.6) for i in range(len(blocks))]
for x, (head, rows, fill, stroke, (s81, s251)) in zip(xs, blocks):
    mbox(x, BY, BW, BH, head, rows, fill=fill, stroke=stroke)
    text(x + BW / 2, BY + BH + 15, s81, anchor="middle")
    text(x + BW / 2, BY + BH + 29, s251, anchor="middle", color=GRAY, style="italic")
for a, b in zip(xs, xs[1:]):
    data_flow([(a + BW + 1, BY + BH / 2), (b - 1, BY + BH / 2)])
add(f'<path d="M{xs[4] + 70},{BY + BH} V196 H{xs[0] + BW / 2} V{BY + BH + 36}" fill="none" stroke="{GRAY}" '
    f'stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#a-ink)"/>')
rect(170, 184, 286, 24, fill="#FFFFFF", stroke=GRAY, dash="4 3", rx=4)
mt(313, 200, f"decoder: masked **v** → {d['hidden'][0]} → {d['hidden'][1]} → reconstructed input",
   anchor="middle", color=GRAY)

# ---------------------------------------------------------------- panel B
# Horizontal extent proportional to sequence positions (U units per position) in every block.
Y0 = 230
panel(Y0, Y0 + 160, "B", f"The {d['field']} bases one primary capsule sees (81-bp window)", width=PW)
U, CH, MID = 2.0, 9, Y0 + 97
x_in, w_in = 46, d["L"] * U
top_in = MID - 2 * CH
random.seed(7)
seq = "".join(random.choice("ACGT") for _ in range(d["L"]))
for q, base in enumerate(seq):
    rect(x_in + q * U, top_in + "ACGT".index(base) * CH, U, CH, fill=NUC[base], stroke="none", rx=0)
rect(x_in, top_in, w_in, 4 * CH, fill="none", stroke=BOX_LINE, sw=0.8, rx=0)
for r, base in enumerate("ACGT"):
    text(x_in - 4, top_in + r * CH + 7, base, anchor="end", color=GRAY)
x_st, w_st, h_bl = x_in + w_in + 40, d["stem"] * U, 76
x_pc, w_pc = x_st + w_st + 50, d["P"] * U
top_bl = MID - h_bl / 2
rect(x_st, top_bl, w_st, h_bl, fill=L_GRAY, stroke=BOX_LINE, rx=0)
rect(x_pc, top_bl, w_pc, h_bl, fill=L_TEAL, stroke=TEAL, sw=CAPS_SW, rx=0)
band = h_bl / 8
for t in range(1, 8):  # 8 of the 32 capsule types drawn as bands
    add(f'<line x1="{x_pc}" y1="{top_bl + t * band}" x2="{x_pc + w_pc}" y2="{top_bl + t * band}" '
        f'stroke="{TEAL}" stroke-width="0.4"/>')
for cx, top, name, sub, n in ((x_in + w_in / 2, top_bl, "Input", "one-hot", d["L"]),
                              (x_st + w_st / 2, top_bl, "Stem", f"width {d['k']}", d["stem"]),
                              (x_pc + w_pc / 2, top_bl, "Primary caps.", f"width {d['kp']}, stride {d['s']}", d["P"])):
    text(cx, top - 18, name, size=HEAD, weight="bold", anchor="middle")
    text(cx, top - 6, sub, anchor="middle", color=GRAY)
    text(cx, top_bl + h_bl + 14, f"{n} positions", anchor="middle", color=GRAY)
data_flow([(x_in + w_in + 6, MID), (x_st - 6, MID)])
data_flow([(x_st + w_st + 6, MID), (x_pc - 6, MID)])
# one capsule at position p of type band 2, its stem window and its input bases, in red
p = 12
cell_y = top_bl + 2 * band
s0 = p * d["s"]
rect(x_pc + p * U, cell_y, U, band, fill=RED, stroke=RED, sw=0.8, rx=0)
rect(x_st + s0 * U, top_bl, d["kp"] * U, h_bl, fill="none", stroke=RED, sw=1.2, rx=0)
rect(x_in + s0 * U, top_in, d["field"] * U, 4 * CH, fill="none", stroke=RED, sw=1.2, rx=0)
for (xa, ya), (xb, yb) in [((x_pc + p * U, cell_y), (x_st + (s0 + d["kp"]) * U, top_bl)),
                           ((x_pc + p * U, cell_y + band), (x_st + (s0 + d["kp"]) * U, top_bl + h_bl)),
                           ((x_st + s0 * U, top_bl), (x_in + (s0 + d["field"]) * U, top_in)),
                           ((x_st + s0 * U, top_bl + h_bl), (x_in + (s0 + d["field"]) * U, top_in + 4 * CH))]:
    add(f'<line x1="{xa}" y1="{ya}" x2="{xb}" y2="{yb}" stroke="{RED}" stroke-width="0.6" stroke-dasharray="2 2"/>')
mt(x_in + (s0 + d["field"] / 2) * U, top_in + 4 * CH + 14, f"{d['field']} bp", anchor="middle", color=GRAY)
# that capsule is a vector of d_in values
vx = x_pc + w_pc + 26
vec(vx, top_bl + 2, d["d_in"], 9, L_TEAL)
add(f'<line x1="{x_pc + (p + 1) * U}" y1="{cell_y + band / 2}" x2="{vx - 2}" y2="{top_bl + 38}" stroke="{RED}" '
    f'stroke-width="0.6" stroke-dasharray="2 2"/>')
mt(vx + 14, top_bl + 30, "**u**_{$i$} ∈ ℝ^{8}")
mt(vx + 14, top_bl + 44, "‖**u**_{$i$}‖ < 1", color=GRAY)

add('<g transform="translate(0,168)">')
# ---------------------------------------------------------------- panel C
panel(230, 420, "C", "Inside the class capsules (one primary capsule shown)", width=PW)
UX, UY, CS = 26, 290, 9
vec(UX, UY, d["d_in"], CS, L_TEAL)
mt(UX + CS / 2, UY - 8, "**u**_{$i$}", anchor="middle")
mt(UX + CS / 2, UY + d["d_in"] * CS + 14, "ℝ^{8}", anchor="middle", color=GRAY)
mt(UX - 2, UY + d["d_in"] * CS + 28, f"$i$ = 1, …, {d['N']:,}", color=GRAY)
ROWS = [(276, 0, "non-promoter", 0.22), (356, 1, "promoter", 0.9)]
for ry, j, name, length in ROWS:
    data_flow([(UX + CS + 2, UY + 36), (104, ry + 14)])
    mt(66 if j == 0 else 78, ry + (2 if j == 0 else 14), f"**W**_{{$i${j}}}", anchor="middle", color=GRAY)
    # votes of all primary capsules for class j
    rect(108, ry, 84, 30, fill=L_TEAL, stroke=TEAL, sw=CAPS_SW, rx=0)
    for k in range(1, 4):
        add(f'<line x1="108" y1="{ry + k * 7.5}" x2="192" y2="{ry + k * 7.5}" stroke="{TEAL}" stroke-width="0.4"/>')
    mt(150, ry + 19, f"**û**_{{{j}|$i$}} ∈ ℝ^{{16}}", anchor="middle")
    mt(150, ry - 5, f"{d['N']:,} votes", anchor="middle", color=GRAY)
    data_flow([(194, ry + 15), (236, ry + 15)])
    mt(215, ry + 9, f"× $c$_{{$i${j}}}", anchor="middle", color=GRAY)
    add(f'<circle cx="248" cy="{ry + 15}" r="11" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
    text(248, ry + 20, "Σ", size=HEAD, anchor="middle")
    data_flow([(260, ry + 15), (290, ry + 15)])
    mt(275, ry + 9, f"**s**_{{{j}}}", anchor="middle", color=GRAY)
    rect(292, ry + 3, 58, 24, fill="#FFFFFF", stroke=INK, rx=12)
    text(321, ry + 19, "squash", anchor="middle")
    data_flow([(351, ry + 15), (378, ry + 15)])
    vec(380, ry + 10, d["d_out"], 6, L_TEAL, horizontal=True)
    mt(380 + 48, ry + 4, f"**v**_{{{j}}} ∈ ℝ^{{16}}", anchor="middle")
    data_flow([(478, ry + 15), (500, ry + 15)])
    rect(504, ry + 10, 70 * length, 10, fill=INK if j else GRAY, stroke="none", rx=1)
    rect(504, ry + 10, 70, 10, fill="none", stroke=BOX_LINE, sw=0.6, rx=1)
    mt(504, ry + 4, f"‖**v**_{{{j}}}‖, {name}", color=GRAY)
    # routing feedback: agreement between votes and output updates the coupling
    add(f'<path d="M428,{ry + 24} C428,{ry + 46} 215,{ry + 46} 215,{ry + 22}" fill="none" stroke="{PURPLE}" '
        f'stroke-width="1.1" stroke-dasharray="2 2" marker-end="url(#a-purple)"/>')
mt(321, 344, f"$b$_{{$ij$}} ← $b$_{{$ij$}} + **û**_{{$j$|$i$}} · **v**_{{$j$}},   $c$_{{$ij$}} = softmax over $j$ of $b$_{{$ij$}},   "
   f"{d['r']} iterations", anchor="middle", color=PURPLE)
mt(612, 408, "lengths are illustrative", anchor="end", color=MUTED, style="italic")

# ---------------------------------------------------------------- panel D
panel(428, 540, "D", "A convolution unit and a capsule", width=PW)
# neuron
for k, lab in enumerate(("$x$_{1}", "⋮", "$x$_{$n$}")):
    mt(30, 470 + k * 20, lab, anchor="middle")
    if k != 1:
        data_flow([(40, 466 + k * 20), (92, 486)])
add(f'<circle cx="104" cy="486" r="12" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
text(104, 491, "Σ", size=HEAD, anchor="middle")
mt(66, 462, "$w$_{$k$}", anchor="middle", color=GRAY)
data_flow([(116, 486), (146, 486)])
rect(148, 474, 48, 24, fill=L_GRAY, stroke=BOX_LINE, rx=12)
text(172, 490, "ReLU", anchor="middle")
data_flow([(197, 486), (224, 486)])
mt(230, 490, "$y$ ∈ ℝ", color=INK)
mt(30, 530, "scalar in, scalar out: presence of a pattern", color=GRAY)
add(f'<line x1="316" y1="448" x2="316" y2="532" stroke="{PANEL_LINE}" stroke-width="1"/>')
# capsule
for k, lab in enumerate(("**u**_{1}", "⋮", "**u**_{$N$}")):
    mt(340, 470 + k * 20, lab, anchor="middle")
    if k != 1:
        data_flow([(352, 466 + k * 20), (398, 486)])
mt(374, 462, "**W**_{$ij$}, $c$_{$ij$}", anchor="middle", color=GRAY)
add(f'<circle cx="410" cy="486" r="12" fill="#FFFFFF" stroke="{INK}" stroke-width="1"/>')
text(410, 491, "Σ", size=HEAD, anchor="middle")
data_flow([(422, 486), (448, 486)])
rect(450, 474, 54, 24, fill=L_TEAL, stroke=TEAL, rx=12)
text(477, 490, "squash", anchor="middle")
data_flow([(505, 486), (530, 486)])
mt(536, 490, "**v**_{$j$} ∈ ℝ^{16}", color=INK)
mt(340, 530, "vectors in, vector out: length = presence, ‖**v**_{$j$}‖ < 1", color=GRAY)

add("</g>")

save(HERE, "capsprom_architecture", W, H, "CapsProm reference architecture")
