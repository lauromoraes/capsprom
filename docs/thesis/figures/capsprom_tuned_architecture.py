"""Tuned CapsProm as trained (dynamic routing, vote sum over sqrt(N), class bias, no decoder).

Second figure of the architecture series. Row 1 repeats the CNNProm figure up to the stem map,
so a slide build can swap only the head. Panel B lists the frozen search space of the local
tuned-CapsProm study next to the reference architecture; ranges are read from
configs/capsprom_g3_frozen_space_v1.yaml and reference values from the CapsPromConfig defaults.

Usage: python capsprom_tuned_architecture.py [talk figure folder]
Writes capsprom_tuned_architecture.{svg,pdf} (A and B) here and, given a talk folder, capsprom_tuned_architecture_slide.{svg,pdf} (A) there.
"""
import ast
import re
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SLIDES = Path(sys.argv[1]) if len(sys.argv) > 1 else None  # talk folder: also write the slide version there
sys.path.insert(0, str(HERE))
from architecture_series import *  # noqa: E402,F403

# ---------------------------------------------------------------- values from the code and the contract
src = REPO / "src" / "capsprom" / "models" / "capsprom.py"
cls = next(n for n in ast.parse(src.read_text(encoding="utf-8")).body
           if isinstance(n, ast.ClassDef) and n.name == "CapsPromConfig")
REF = {s.target.id: ast.literal_eval(s.value) for s in cls.body if isinstance(s, ast.AnnAssign) and s.value is not None}
stem_pos = 81 - REF["convolution_kernel"] + 1
P = (stem_pos - REF["primary_kernel"]) // REF["primary_stride"] + 1
N_REF = REF["primary_channels"] * P
assert (stem_pos, P, N_REF, REF["output_dim"], REF["routing_iterations"]) == (73, 33, 1056, 16, 3)

space_text = (REPO / "configs" / "capsprom_g3_frozen_space_v1.yaml").read_text(encoding="utf-8")
block = space_text.split("frozen_space:\n", 1)[1].split("\n\n", 1)[0]
SPACE = {k: v.strip() for k, v in re.findall(r"^\s+(\w+): (.+)$", block, re.M)}
fixed = space_text.split("fixed_axes:\n", 1)[1].split("\n\n", 1)[0]
FIXED = dict(re.findall(r"^\s+(\w+): (.+)$", fixed, re.M))
assert FIXED["output_dim"] == "16" and FIXED["decoder_mode"] == "disabled", FIXED
assert SPACE["routing_iterations"] == "[2, 3, 4]", SPACE


def span(key, sep="–"):
    vals = [v.strip() for v in SPACE[key].strip("[]").split(",")]
    return sep.join(vals) if sep == "–" else ", ".join(vals)


ROWS = [  # axis, symbol, tuned (search space), reference
    ("stem filters", "$C$", span("convolution_filters") + "¹", REF["convolution_filters"]),
    ("stem kernel width", "", span("convolution_kernels", ","), REF["convolution_kernel"]),
    ("primary capsule types", "", span("primary_channels"), REF["primary_channels"]),
    ("primary dimension", "$d$_{in}", span("primary_dims", ","), REF["primary_dim"]),
    ("primary kernel width", "", span("primary_kernels", ","), REF["primary_kernel"]),
    ("primary stride", "", span("primary_strides", ","), REF["primary_stride"]),
    ("primary capsules", "$N$", "types × positions", f"{N_REF:,} (81 bp)"),
    ("routing iterations", "$n$_{iter}", span("routing_iterations", ","), REF["routing_iterations"]),
    ("class dimension", "$d$_{out}", FIXED["output_dim"] + " (fixed)", REF["output_dim"]),
    ("vote sum over √$N$, bias **η**_{$j$}", "", "yes", "no"),
    ("reconstruction decoder", "", "no", "no"),
]

SCORE = "$f$ = ‖**v**_{1}‖ / (‖**v**_{0}‖ + ‖**v**_{1}‖)"
VOTES = "**û**_{$j$|$i$} = **W**_{$ij$}**u**_{$i$}"
SUM = "Σ_{$i$} $c$_{$ij$}**û**_{$j$|$i$} / √$N$ + **η**_{$j$}"


def overview(top, highlight=False):
    cy1, cy2 = top + 44, top + 150
    xr, _ = dna_input(14, cy1 - 30)
    shape(46, cy1 + 40, "$x$: 4 × $L$")
    chip(xr, cy1, 66, ["conv, ReLU"])
    cells(xr + 72, cy1 - 24, 5, 8)
    shape(xr + 87, cy1 + 40, "$C$ × $L$′")
    x = xr + 102
    chip(x + 6, cy1, 44, ["conv", "squash"])
    for i in range(4):
        caps(x + 56 + i * 9, cy1 - 20, 1, 8, 5)
    text(x + 92, cy1 + 4, "…", size=T, color=GRAY)
    mt(x + 64, cy1 + 40, "$N$ × $d$_{in}", size=T, anchor="end", color=GRAY)  # clear of the connector
    arrows(cy1, (xr - 4, xr), (xr + 66, xr + 72), (x, x + 6), (x + 50, x + 56))
    poly([(x + 74, cy1 + 22), (x + 74, cy1 + 50), (16, cy1 + 50), (16, cy2), (28, cy2)], NAVY, 1.3)
    # row 2: votes, coupled sum, class capsules, lengths
    chip(28, cy2, 84, ["votes", VOTES], math=True)
    for j in range(2):
        caps(118 + j * 8, cy2 - 20, 1, 8, 5)
    shape(125, cy2 + 40, "2 × $N$ × $d$_{out}")
    h = chip(138, cy2, 104, [SUM, "squash"], math=True)
    if highlight:  # slide: the refit's change to the class capsules, traced in ink (spec, Layer 2)
        rect(135, cy2 - h / 2 - 3, 110, h + 6, fill="none", stroke=INK, sw=1.2, rx=11)
    mt(28, cy2 + 58, "**η**_{$j$}: last iteration only", size=T, anchor="start", color=GRAY, style="italic")
    caps(266, cy2 - 12, 8, 1, 5)
    caps(266, cy2 + 7, 8, 1, 5)
    mt(263, cy2 - 7.5, "**v**_{0}", size=T, anchor="end")
    mt(263, cy2 + 11.5, "**v**_{1}", size=T, anchor="end")
    shape(286, cy2 + 40, "2 × $d$_{out}")
    score_bars(314, cy2, 64)
    mt(388, cy2 + 58, "score " + SCORE, size=T, anchor="end", color=GRAY)
    arrows(cy2, (112, 118), (132, 138), (242, 248), (306, 312))
    routing_loop(286, 206, cy2 - 14, "$n$_{iter} iterations", up=True)
    return cy2 + 64


def table(y0):
    cols = [(20, "start", "Axis"), (170, "start", "Symbol"), (300, "end", "Tuned (search)"),
            (384, "end", "Reference")]
    for x, anchor, head in cols:
        text(x, y0, head, size=TB, anchor=anchor, weight="bold")
    add(f'<line x1="18" y1="{y0 + 5}" x2="386" y2="{y0 + 5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
    for i, (axis, sym, tuned, ref) in enumerate(ROWS):
        y = y0 + 17 + i * 13
        mt(20, y, axis, size=TB)
        mt(170, y, sym, size=TB, color=GRAY)
        mt(300, y, tuned, size=TB, anchor="end", color=GRAY)
        text(384, y, str(ref), size=TB, anchor="end", color=GRAY)
    return y0 + 17 + len(ROWS) * 13


if __name__ == "__main__":
    if SLIDES:
        H = 228
        begin(W, H, "Tuned CapsProm architecture")
        overview(10, highlight=True)
        save(SLIDES, "capsprom_tuned_architecture_slide", W, H, "Tuned CapsProm architecture")

    H = 476
    begin(W, H, "Tuned CapsProm architecture")
    panel(6, 248, "A", "Architecture, tuned per dataset", width=W - 20)
    overview(26)
    panel(256, 470, "B", "Search space and reference architecture", width=W - 20)
    end = table(288)
    text(20, end + 4, "¹ log-uniform in multiples of 32; each dataset keeps the configuration its search selected",
         size=TB, color=MUTED, style="italic")
    save(HERE, "capsprom_tuned_architecture", W, H, "Tuned CapsProm architecture")
