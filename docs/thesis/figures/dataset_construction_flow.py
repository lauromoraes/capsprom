"""Generate the dataset construction figure: from published sources to grouped partitions.

Sister figure of dependency_cluster_scheme.py. Labels are in Portuguese because the figure
goes into the thesis; the caption lives in dataset_construction_flow_caption.tex.
Drawing helpers: schematic_svg.py.

Usage: python dataset_construction_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 664
PW = 620  # panel width
L_NAVY = "#E4EAF2"

begin(W, H, "CapsProm: construção dos datasets, das fontes às partições")


def window_glyph(x, y, w, tss_frac, left, right, color):
    """A window bar with the TSS tick at its declared index."""
    rect(x, y, w, 8, fill="#FFFFFF", stroke=color, sw=1.1, rx=1)
    tx = round(x + w * tss_frac, 1)
    add(f'<line x1="{tx}" y1="{y - 5}" x2="{tx}" y2="{y + 13}" stroke="{RED}" stroke-width="1.6"/>')
    text(tx, y - 8, "TSS", size=BODY, anchor="middle", color=RED, weight="bold")
    text(x, y + 23, left, anchor="start", color=GRAY)
    text(x + w, y + 23, right, anchor="end", color=GRAY)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Fluxo de registros")
rect(164, 13, 14, 14, fill=L_TEAL, stroke=TEAL, rx=2)
text(184, 24, "Procariotos, 81 nt")
rect(304, 13, 14, 14, fill=L_NAVY, stroke=NAVY, rx=2)
text(324, 24, "Eucariotos, 251 nt")
rect(446, 13, 30, 14, fill="#FFFFFF", stroke=PURPLE, dash="5 3", rx=2)
text(482, 24, "Critério ou auditoria")
add(f'<line x1="10" y1="36" x2="630" y2="36" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(44, 334, "A", "Das fontes publicadas aos registros", width=PW)
Y81, Y251 = 126, 228  # lane centres

box(18, 76, 130, 100, "Procariotos", ["CNNProm: 2", "CDBProm: 11", "iPro-MP: 23", "**36 datasets**"],
    fill=L_TEAL, stroke=TEAL)
box(18, 188, 130, 80, "Eucariotos", ["CNNProm: 5", "humano, camundongo (2),", "*Arabidopsis* (2)"],
    fill=L_NAVY, stroke=NAVY)

box(162, 76, 106, 192, "Aquisição", ["arquivos publicados", "SHA-256 conferido", "", "**Canonicalização**",
                                      "tabela por coleção", "rótulo literal", "da fonte"])
box(282, 76, 106, 192, "Limpeza", ["comprimento", "declarado (E8)", "colisões de rótulo", "duplicatas na classe",
                                    "só A, C, G e T", "", "registro removido,", "nunca cortado"])
box(402, 76, 106, 192, "Mapeamento", ["busca exata nas", "duas fitas da", "montagem de", "referência", "", "âncora do TSS",
                                       "verificada (E9)"])

rect(522, 76, 100, 100, fill=L_TEAL, stroke=TEAL, rx=4)
text(572, 94, "Janela 81 nt", size=HEAD, weight="bold", anchor="middle")
window_glyph(534, 136, 76, 60 / 80, "−60", "+20", TEAL)
rect(522, 188, 100, 80, fill=L_NAVY, stroke=NAVY, rx=4)
text(572, 206, "Janela 251 nt", size=HEAD, weight="bold", anchor="middle")
window_glyph(534, 238, 76, 200 / 250, "−200", "+50", NAVY)

for y in (Y81, Y251):
    for x1, x2 in ((148, 162), (268, 282), (388, 402), (508, 522)):
        data_flow([(x1, y), (x2, y)])

rect(18, 282, 604, 42, fill="#FFFFFF", stroke=PURPLE, dash="5 3", rx=4)
text(28, 299, "**Elegibilidade E1–E12**, auditada por dataset: alfabeto, colisões, duplicatas, "
              "sobreposição treino/teste,", color=INK)
text(28, 315, "semântica das classes (E6), organismo pela acessão (E7), âncora do TSS (E9) e "
              "recursos externos (E12).", color=INK)

# ---------------------------------------------------------------- panel B
panel(346, 656, "B", "Grupos de homologia, partições e identidades", width=PW)

box(18, 386, 100, 56, "Registros", ["elegíveis", "por dataset"])
data_flow([(118, 414), (132, 414)])

rect(132, 380, 180, 152, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(222, 397, "Grupos de homologia", size=HEAD, weight="bold", anchor="middle")
lines(222, 413, ["arestas dentro do dataset:", "MMseqs2: id. e cob. ≥ 0,80", "Hamming ≤ ⌊0,20·L⌋, duas fitas",
                 "sobreposição no genoma"], anchor="middle", color=GRAY)
# Toy graph: three connected components, one colour each.
nodes = {"a": (170, 478), "b": (186, 466), "c": (190, 488), "d": (222, 470), "e": (238, 484),
         "f": (226, 490), "g": (262, 472), "h": (276, 488)}
edges = [("a", "b"), ("b", "c"), ("a", "c"), ("d", "e"), ("e", "f"), ("g", "h")]
for u, v in edges:
    (x1, y1), (x2, y2) = nodes[u], nodes[v]
    add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{GRAY}" stroke-width="1"/>')
for k, (x, y) in nodes.items():
    col = TEAL if k in "abc" else (ORANGE if k in "def" else PURPLE)
    add(f'<circle cx="{x}" cy="{y}" r="4.2" fill="{col}"/>')
lines(222, 510, ["grupo = componente conexo", "(no máximo 20% do dataset)"], anchor="middle", color=GRAY)

data_flow([(312, 456), (326, 456)])
rect(326, 380, 150, 152, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(401, 397, "Partição por grupo", size=HEAD, weight="bold", anchor="middle")
rect(339, 406, 124, 16, fill="#F7E4E4", stroke=RED, sw=0.9, rx=2)
text(401, 418, "teste: 20% dos grupos", anchor="middle", color=RED, weight="bold")
text(401, 440, "treino: 5 folds internos", anchor="middle", color=GRAY)
folds(339, 448, "D", NAVY, L_GRAY)
lines(401, 482, ["semente 42; nenhuma aresta", "liga partições ou folds", "diferentes"], anchor="middle",
      color=GRAY)

data_flow([(476, 418), (490, 418)])
data_flow([(476, 494), (490, 494)])
box(490, 380, 132, 70, "`orig-common-v1`", ["negativos da fonte", "treino local,", "fine-tuning e teste"])
box(490, 458, 132, 74, "`recon`", ["positivos + controle", "genômico pareado", "por GC"],
    fill=L_TEAL, stroke=TEAL)

lines(18, 552, ["**Controle** `genomic_gc_matched` (81 nt): mesma montagem, contig e fita do positivo; "
                "|ΔGC| ≤ 4 bases; a mais de",
                "100 nt de qualquer TSS conhecido e fora dos negativos nativos. Herda o grupo e a partição "
                "do positivo e é trocado",
                "até não restar aresta entre partições. Usos: pré-treino, teste zero-shot e configuração "
                "global em `recon`."],
      color=GRAY)
lines(18, 606, ["**251 nt:** leitura primária `reconstructed-v3`, com as duas classes relidas de hg38, mm10 e "
                "TAIR10; `orig-common-v1`",
                "ao lado, nos registros comuns; o controle GC de 251 nt está planejado. Os dois domínios "
                "nunca são combinados."],
      color=GRAY)
text(18, 642, "Regras: elegibilidade E1–E12; agrupamento por homologia v2; controles genômicos R-199 e R-210; "
              "protocolo eucariótico R-260.", color=MUTED)

save(HERE, "dataset_construction_flow", W, H, "CapsProm: construção dos datasets")
