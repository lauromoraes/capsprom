"""Minimal Template A example: an architecture overview with shapes read from the model code.

Shows the idioms of the technical-figures skill on the project's own helpers
(docs/thesis/figures/schematic_svg.py): one concrete input example at the left, flat blocks
left to right, the tensor shape under each block (computed, never typed), capsules as
columns of cells with a heavier teal outline, length bars for class scores, a dashed gray
training-only decoder, and one lettered panel.

Usage: python svg_conv_capsule_overview.py [absolute outdir]   (default: <temp>/technical-figures)
Needs a TeX Live (kpsewhich, for Latin Modern) and Chrome or Edge for the PDF.
"""
import ast
import sys

sys.dont_write_bytecode = True  # do not leave __pycache__ in docs/thesis/figures
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "docs" / "thesis" / "figures"))
from schematic_svg import *  # noqa: E402,F403  (helpers and palette, unchanged)

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "technical-figures"
OUT.mkdir(parents=True, exist_ok=True)


def config_defaults():
    """Defaults of CapsPromConfig, read from the source as capsprom_architecture.py does."""
    src = REPO / "src" / "capsprom" / "models" / "capsprom.py"
    cls = next(n for n in ast.parse(src.read_text(encoding="utf-8")).body
               if isinstance(n, ast.ClassDef) and n.name == "CapsPromConfig")
    return {s.target.id: ast.literal_eval(s.value) for s in cls.body
            if isinstance(s, ast.AnnAssign) and s.value is not None}


c = config_defaults()
L = 81
stem = L - c["convolution_kernel"] + 1
P = (stem - c["primary_kernel"]) // c["primary_stride"] + 1
N = c["primary_channels"] * P
assert (stem, P, N) == (73, 33, 1056), (stem, P, N)  # fails loudly if the model changes


def vec(x, y, n, size, fill, filled=None):
    """Copied from capsprom_architecture.py (importing it would draw that whole figure)."""
    for k in range(n):
        shade = fill if filled is None or k < filled else "#FFFFFF"
        rect(x, y + k * size, size, size, fill=shade, stroke=TEAL, sw=0.6, rx=0)


W, H = 640, 250
begin(W, H, "Convolution-to-capsule overview (example)")
panel(8, 242, "A", "Overview: one 81-nt window to a class score", width=624)

# input example: a few nucleotide cells and an ellipsis, labelled with the length
NUC = {"A": "#2CA02C", "C": "#1F77B4", "G": "#FF7F0E", "T": "#D62728"}
for i, b in enumerate("TATAAT"):
    rect(22 + i * 11, 92, 11, 14, fill=NUC[b], stroke="#FFFFFF", sw=0.6, rx=0)
    text(27.5 + i * 11, 103, b, anchor="middle", color="#FFFFFF", weight="bold")
text(92, 103, "…")
text(22, 84, "input window", color=GRAY)
text(22, 124, f"4 × {L}", color=GRAY)

y, h = 64, 72
blocks = [  # x, width, head, body, fill, stroke, shape under the block
    (120, 96, "Convolution", ["kernel " + str(c["convolution_kernel"])], L_GRAY, BOX_LINE,
     f"{c['convolution_filters']} × {stem}"),
    (250, 110, "Primary capsules", [f"{c['primary_channels']} types"], L_TEAL, TEAL, (N, c["primary_dim"])),
    (394, 110, "Class capsules", ["dynamic routing,", f"r = {c['routing_iterations']}"], L_TEAL, TEAL,
     (c["output_capsules"], c["output_dim"])),
]
for x, w, head, rows, fill, stroke, shape in blocks:
    rect(x, y, w, h, fill=fill, stroke=stroke, sw=1.6 if stroke == TEAL else 1.0)
    text(x + w / 2, y + 18, head, size=HEAD, weight="bold", anchor="middle")
    lines(x + w / 2, y + 34, rows, anchor="middle", color=GRAY)
    if isinstance(shape, tuple):  # count × R^d: schematic_svg's text() has no superscript
        add(f'<text x="{x + w / 2}" y="{y + h + 16}" font-family="{TEXT}" font-size="{BODY}" fill="{GRAY}" '
            f'text-anchor="middle">{shape[0]} × ℝ<tspan dy="-4" font-size="{BODY * 0.72:g}">{shape[1]}</tspan></text>')
    else:
        text(x + w / 2, y + h + 16, shape, anchor="middle", color=GRAY)

vec(268, 108, 8, 3.2, TEAL)          # a few primary capsules as vectors
vec(276, 108, 8, 3.2, TEAL, filled=5)
text(290, 133, "…", color=GRAY)
vec(420, 106, 8, 3.2, TEAL)
text(430, 133, "…", color=GRAY)

data_flow([(100, 100), (120, 100)])
data_flow([(216, 100), (250, 100)])
data_flow([(360, 100), (394, 100)])
text(377, 92, "**W**_{ij}", anchor="middle", size=BODY)

# output: class scores as length bars (illustrative)
data_flow([(504, 100), (526, 100)])
text(530, 74, "‖**v**_{j}‖ < 1", color=GRAY)
for k, (name, frac) in enumerate([("promoter", 0.86), ("non-promoter", 0.21)]):
    rect(530, 84 + k * 32, 80 * frac, 9, fill=TEAL if k == 0 else L_TEAL, stroke=TEAL, sw=0.8, rx=0)
    text(530, 105 + k * 32, name, color=GRAY)
text(530, 158, "illustrative lengths", style="italic", color=MUTED)

# training-only decoder: dashed gray, keyed once in the panel
add(f'<path d="M449,{y + h + 26} L449,206 L306,206" fill="none" stroke="{GRAY}" stroke-width="1.2" '
    f'stroke-dasharray="4 3"/>')
add(f'<path d="M300,206 l8,-4 v8 z" fill="{GRAY}"/>')  # arrowhead: schematic_svg has no gray marker
rect(196, 194, 104, 24, fill="#FFFFFF", stroke=GRAY, dash="4 3")
text(248, 210, "Reconstruction", anchor="middle", color=GRAY)
text(310, 222, "training only", style="italic", color=MUTED)

save(OUT, "example_conv_capsule_overview", W, H, "Convolution-to-capsule overview (example)")
