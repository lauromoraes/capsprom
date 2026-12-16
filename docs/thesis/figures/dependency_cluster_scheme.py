"""Generate the dependency-cluster figure: the a-priori rule, record-level exclusion, and the
24 prokaryotic and 3 eukaryotic clusters.

Sister figure of dataset_construction_flow.py. Cluster membership follows
configs/dataset_dependency_manifest_v5.yaml restricted to the 36 datasets of eligibility
manifest v7; the eukaryotic clusters follow specs/eukaryotic_protocol.md. Labels are in
English, like the thesis text; the caption lives in
dependency_cluster_scheme.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python dependency_cluster_scheme.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 764
PW = 620  # panel width
SHAPE = {"cnn": "circle", "cdb": "square", "ipro": "triangle"}  # sources by marker, not hue (spec, Layer 3)

# (cluster label, [(species label, source, primary target?)])
CLUSTERS = [
    ("Enterobacteria", [("*E. coli*", "cnn", True), ("*K. pneumoniae*", "cdb", True),
                   ("*S.* Typhimurium", "cdb", True), ("*E. coli* K-12 MG1655", "ipro", False),
                   ("*S. flexneri* 5a M90T", "ipro", False)]),
    ("*Campylobacter*", [("*C. jejuni* RM1221", "ipro", True), ("*C. jejuni* 81116", "ipro", True),
                         ("*C. jejuni* 81-176", "ipro", True), ("*C. jejuni* NCTC 11168", "ipro", True)]),
    ("*Bacillus*", [("*B. subtilis*", "cnn", True), ("*B. amyloliquefaciens*", "cdb", True),
                    ("*B. subtilis* 168", "ipro", False)]),
    ("*Corynebacterium*", [("*C. glutamicum*", "cdb", True), ("*C. glutamicum* ATCC 13032", "ipro", False)]),
    ("*Helicobacter*", [("*H. pylori*", "cdb", True), ("*H. pylori* 26695", "ipro", False)]),
    ("*Anabaena* / *Nostoc*", [("*Anabaena* sp.", "cdb", True), ("*Nostoc* sp. PCC 7120", "ipro", False)]),
]
# 18 one-dataset clusters; order puts the same-genus pairs next to each other.
SINGLETONS = [
    ("*C. diphtheriae*", "ipro"), ("*P. aeruginosa*", "cdb"), ("*P. putida*", "ipro"), ("*S. aureus*", "ipro"),
    ("*C. pneumoniae*", "cdb"), ("*M. tuberculosis*", "cdb"), ("*S. coelicolor*", "cdb"), ("*S. epidermidis*", "ipro"),
    ("*Synechocystis* sp.", "cdb"), ("*A. baumannii*", "ipro"), ("*B. japonicum*", "ipro"),
    ("*B. cenocepacia*", "ipro"), ("*H. volcanii*", "ipro"), ("*P. riograndensis*", "ipro"),
    ("*S. meliloti*", "ipro"), ("*S. elongatus*", "ipro"), ("*T. kodakarensis*", "ipro"), ("*X. campestris*", "ipro"),
]
assert sum(len(m) for _, m in CLUSTERS) + len(SINGLETONS) == 36
assert len(CLUSTERS) + len(SINGLETONS) == 24
assert sum(p for _, m in CLUSTERS for *_, p in m) + len(SINGLETONS) == 30

begin(W, H, "CapsProm: dependency clusters between datasets")


def dot(cx, cy, src, filled=True, color=INK):
    """Source marker of about equal area: circle CNNProm, square CDBProm, triangle iPro-MP."""
    paint = f'fill="{color if filled else "#FFFFFF"}" stroke="{color}" stroke-width="1.4"'
    if SHAPE[src] == "circle":
        add(f'<circle cx="{cx}" cy="{cy}" r="4.3" {paint}/>')
    elif SHAPE[src] == "square":
        add(f'<rect x="{cx - 3.8}" y="{cy - 3.8}" width="7.6" height="7.6" {paint}/>')
    else:
        add(f'<path d="M{cx},{cy - 5} L{cx + 4.8},{cy + 3.6} L{cx - 4.8},{cy + 3.6} Z" '
            f'stroke-linejoin="round" {paint}/>')


def genus_mark(x, y, letter):
    """Shared letter on datasets of one genus in different clusters (no line: dashes are reserved)."""
    text(x, y, letter, size=BODY, weight="bold", color=INK, style="italic", anchor="end")


# ---------------------------------------------------------------- legend
for i, (name, key) in enumerate((("CNNProm", "cnn"), ("CDBProm", "cdb"), ("iPro-MP", "ipro"))):
    dot(20 + i * 86, 20, key)
    text(30 + i * 86, 24, name)
dot(278, 20, "ipro", filled=False)
text(288, 24, "hollow: sensitivity-only collection (not a target)")
text(14, 46, "*a*, *b*, *c*", weight="bold", color=INK)
text(54, 46, "same genus in different clusters: link handled per record, clusters not merged")
config_flow([(452, 42), (482, 42)])
text(488, 46, "exclusion rule")
add(f'<line x1="10" y1="56" x2="630" y2="56" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(64, 272, "A", "Grouping rule and record-level exclusion", width=PW)

box(18, 96, 120, 66, "36 datasets", ["prokaryotic", "81 bp"], fill=L_TEAL, stroke=TEAL)
data_flow([(138, 129), (166, 129)])
box(166, 96, 236, 66, "Grouping rule", ["CNNProm, CDBProm: shared pool or overlap",
                                          "iPro-MP: joins only by strain or species",
                                          "declared before counting links"])
data_flow([(402, 129), (430, 129)])
box(430, 96, 192, 66, "24 clusters", ["30 primary targets", "6 sensitivity collections"],
    fill=L_TEAL, stroke=TEAL)

box(18, 180, 262, 82, "Neighbor search across datasets",
    ["all pairs, in both dataset variants", "exact, reverse complement, Hamming ≤ 16",
     "MMseqs2: identity and coverage ≥ 0.80"], fill="#FFFFFF", stroke=BOX_LINE)  # an analysis, so solid: dashes mean configuration
config_flow([(280, 221), (430, 221)])
text(355, 214, "observed links", anchor="middle", color=PURPLE, style="italic")
text(355, 236, "do not merge clusters", anchor="middle", color=PURPLE, style="italic")
data_flow([(526, 162), (526, 180)])
text(532, 175, "defines C", color=GRAY, style="italic")
box(430, 180, 192, 82, "Record-level exclusion *E*(*C*)", ["110,038 cross-dataset edges,",
                                                         "7,471 across clusters;", "each `pool(C)` loses ≤ 0.23%"])
barrier(430, 180, 6, 82)

# ---------------------------------------------------------------- panel B
panel(284, 652, "B", "The 24 clusters of the 36 datasets of 81 bp", width=PW)

CW, GAP = 192, 14
card_pos = {}
for k, (name, members) in enumerate(CLUSTERS):
    col, row = k % 3, k // 3
    x = 18 + col * (CW + GAP)
    y = 316 if row == 0 else 420
    h = 92 if row == 0 else 64
    card_pos[k] = (x, y, h)
    rect(x, y, CW, h, fill="#FFFFFF", stroke=BOX_LINE, rx=5)
    text(x + 10, y + 17, f"{name} · {len(members)}", size=HEAD, weight="bold")
    for i, (label, src, primary) in enumerate(members):
        yy = y + 32 + i * 13.5 if row == 0 else y + 34 + i * 14
        dot(x + 14, yy - 3.6, src, filled=primary)
        text(x + 24, yy, label, color=INK)

SW, SH, SG, SY = 143.5, 22, 10, 500
chip_pos = []
# Label sits in the empty end of the last chip row.
text(18 + 2 * (SW + SG) + 8, SY + 4 * 30 + 16, "← one-dataset clusters · 18", size=HEAD, weight="bold")
for i, (label, src) in enumerate(SINGLETONS):
    col, row = i % 4, i // 4
    x, y = 18 + col * (SW + SG), SY + row * 30
    chip_pos.append((x, y))
    rect(x, y, SW, SH, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
    dot(x + 12, y + SH / 2, src)
    text(x + 22, y + 15, label, color=INK)

# Same-genus pairs across clusters (R-214 §3.4): Corynebacterium, Pseudomonas, Staphylococcus.
cx, cy, ch = card_pos[3]
genus_mark(cx + CW - 10, cy + 17, "a")
for i, letter in ((0, "a"), (1, "b"), (2, "b"), (3, "c"), (7, "c")):
    x, y = chip_pos[i]
    genus_mark(x + SW - 8, y + 15, letter)


# ---------------------------------------------------------------- panel C
add('<g transform="translate(0,-24)">')  # panel B ends 24 units early
panel(688, 780, "C", "Eukaryotes, 251 bp: 3 clusters, descriptive only", width=PW)
EUK = [("Human", ["non-TATA"]), ("Mouse", ["TATA", "non-TATA"]), ("*Arabidopsis*", ["TATA", "non-TATA"])]
for k, (name, members) in enumerate(EUK):
    x = 18 + k * 124
    rect(x, 718, 116, 52, fill="#FFFFFF", stroke=BOX_LINE, rx=5)
    text(x + 10, 734, f"{name} · {len(members)}", size=HEAD, weight="bold")
    for i, m in enumerate(members):
        dot(x + 14, 746.4 + i * 13.5, "cnn")
        text(x + 24, 750 + i * 13.5, m, color=INK)
lines(392, 730, ["Below the minimum of 10 clusters:", "no confirmatory inference. Pre-training for",
                 "each target uses the other two clusters."], color=GRAY)
add("</g>")

save(HERE, "dependency_cluster_scheme", W, H, "CapsProm: dependency clusters")
