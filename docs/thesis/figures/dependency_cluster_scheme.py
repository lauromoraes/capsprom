"""Generate the dependency-cluster figure: the a-priori rule, record-level exclusion, and the
24 prokaryotic and 3 eukaryotic clusters.

Sister figure of dataset_construction_flow.py. Cluster membership follows
configs/dataset_dependency_manifest_v5.yaml restricted to the 36 datasets of eligibility
manifest v7; the eukaryotic clusters follow specs/eukaryotic_protocol.md. Labels are in
Portuguese because the figure goes into the thesis; the caption lives in
dependency_cluster_scheme_caption.tex. Drawing helpers: schematic_svg.py.

Usage: python dependency_cluster_scheme.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 788
PW = 620  # panel width
SOURCE = {"cnn": NAVY, "cdb": TEAL, "ipro": ORANGE}

# (cluster label, [(species label, source, primary target?)])
CLUSTERS = [
    ("Entéricas", [("*E. coli*", "cnn", True), ("*K. pneumoniae*", "cdb", True),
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

begin(W, H, "CapsProm: clusters de dependência entre datasets")


def dot(cx, cy, color, filled=True):
    add(f'<circle cx="{cx}" cy="{cy}" r="4.3" fill="{color if filled else "#FFFFFF"}" '
        f'stroke="{color}" stroke-width="1.6"/>')


def link(x1, y1, x2, y2):
    add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{PURPLE}" stroke-width="1.3" '
        f'stroke-dasharray="4 2.5"/>')


# ---------------------------------------------------------------- legend
for i, (name, key) in enumerate((("CNNProm", "cnn"), ("CDBProm", "cdb"), ("iPro-MP", "ipro"))):
    dot(20 + i * 86, 20, SOURCE[key])
    text(30 + i * 86, 24, name)
dot(278, 20, GRAY, filled=False)
text(288, 24, "coleção só de sensibilidade (não é alvo)")
link(14, 42, 40, 42)
text(46, 46, "mesmo gênero em clusters diferentes: vínculo tratado por registro, sem fundir clusters")
add(f'<line x1="10" y1="56" x2="630" y2="56" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(64, 272, "A", "Regra de agrupamento e exclusão por registro", width=PW)

box(18, 96, 120, 66, "36 datasets", ["procarióticos", "de 81 nt"], fill=L_TEAL, stroke=TEAL)
data_flow([(138, 129), (166, 129)])
box(166, 96, 236, 66, "Regra declarada a priori", ["mesma cepa ou espécie → mesmo cluster,",
                                                     "fixada antes das contagens de vínculos"])
data_flow([(402, 129), (430, 129)])
box(430, 96, 192, 66, "24 clusters", ["30 alvos primários", "6 coleções de sensibilidade"],
    fill=L_TEAL, stroke=TEAL)

box(18, 180, 262, 82, "Busca de vizinhos entre datasets",
    ["todos contra todos, nas duas identidades", "exato, complemento reverso, Hamming ≤ 16",
     "MMseqs2: identidade e cobertura ≥ 0,80"], fill="#FFFFFF", stroke=PURPLE, dash="5 3")
config_flow([(280, 221), (430, 221)])
text(355, 214, "vínculos observados", anchor="middle", color=PURPLE, style="italic")
text(355, 236, "não fundem clusters", anchor="middle", color=PURPLE, style="italic")
data_flow([(526, 162), (526, 180)])
text(532, 175, "define C", color=GRAY, style="italic")
box(430, 180, 192, 82, "Exclusão E(C) por registro", ["110.038 arestas entre datasets,",
                                                       "7.471 entre clusters;", "cada pool(C) perde ≤ 0,23%"])
barrier(430, 180, 6, 82)

# ---------------------------------------------------------------- panel B
panel(284, 676, "B", "Os 24 clusters dos 36 datasets de 81 nt", width=PW)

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
        dot(x + 14, yy - 3.6, SOURCE[src], filled=primary)
        text(x + 24, yy, label, color=INK)

SW, SH, SG, SY = 143.5, 22, 10, 500
chip_pos = []
# Label sits in the empty end of the last chip row, clear of the same-genus links.
text(18 + 2 * (SW + SG) + 8, SY + 4 * 30 + 16, "← clusters de um único dataset · 18", size=HEAD, weight="bold")
for i, (label, src) in enumerate(SINGLETONS):
    col, row = i % 4, i // 4
    x, y = 18 + col * (SW + SG), SY + row * 30
    chip_pos.append((x, y))
    rect(x, y, SW, SH, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
    dot(x + 12, y + SH / 2, SOURCE[src])
    text(x + 22, y + 15, label, color=INK)

# Same-genus pairs across clusters (R-214 §3.4): Corynebacterium, Pseudomonas, Staphylococcus.
cx, cy, ch = card_pos[3]
link(18 + SW / 2, cy + ch, 18 + SW / 2, SY)
(x1, y1), (x2, _) = chip_pos[1], chip_pos[2]
link(x1 + SW, y1 + SH / 2, x2, y1 + SH / 2)
(x3, y3), (_, y4) = chip_pos[3], chip_pos[7]
link(x3 + SW / 2, y3 + SH, x3 + SW / 2, y4)

text(18, 668, "Clusters: manifesto de dependência v5 (R-157, R-158). Exclusão: contrato v3 (R-214, R-219), "
              "F-207.", color=MUTED)

# ---------------------------------------------------------------- panel C
panel(688, 780, "C", "Eucariotos, 251 nt: 3 clusters, apenas descritivos", width=PW)
EUK = [("Humano", ["sem TATA"]), ("Camundongo", ["TATA", "sem TATA"]), ("*Arabidopsis*", ["TATA", "sem TATA"])]
for k, (name, members) in enumerate(EUK):
    x = 18 + k * 124
    rect(x, 718, 116, 52, fill="#FFFFFF", stroke=BOX_LINE, rx=5)
    text(x + 10, 734, f"{name} · {len(members)}", size=HEAD, weight="bold")
    for i, m in enumerate(members):
        dot(x + 14, 746.4 + i * 13.5, SOURCE["cnn"])
        text(x + 24, 750 + i * 13.5, m, color=INK)
lines(392, 730, ["Abaixo do mínimo de 10 clusters (R-121):", "sem inferência confirmatória. O pré-treino",
                 "de cada alvo usa os outros dois clusters (R-260)."], color=GRAY)

save(HERE, "dependency_cluster_scheme", W, H, "CapsProm: clusters de dependência")
