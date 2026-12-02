"""Generate the CapsProm pretraining, target training and evaluation flow figure.

Labels are in Portuguese because the figure goes into the thesis; the caption lives in
transfer_protocol_flow_caption.tex. Drawing helpers: schematic_svg.py.

Usage: python transfer_protocol_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 950
begin(W, H, "CapsProm: pré-treino fora do cluster-alvo, treino no alvo e contrastes")
# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Fluxo de dados ou modelo")
weight_flow([(196, 20), (226, 20)])
text(232, 24, "Transferência de pesos")
config_flow([(366, 20), (396, 20)])
text(402, 24, "Configuração ou regra de exclusão")

barrier(14, 35, 30, 10)
text(50, 44, "Barreira (exclusão ou abertura do teste)")
text(452, 44, "G3 e G1: mesmo protocolo")

text(14, 66, "**D** = dataset-alvo · **C** = cluster de dependência de D · **G3** = CapsProm · "
             "**G1** = CNNProm · **θ**_{0} = checkpoint pré-treinado", color=INK)
text(14, 66 + LEAD + 2, "**s** = semente · **g** = grupo (G3 ou G1) · **ê** = época selecionada nos folds de D",
     color=INK)
add(f'<line x1="10" y1="94" x2="598" y2="94" stroke="{PANEL_LINE}" stroke-width="1"/>')
# Everything below the legend is drawn 16 units lower.
add('<g transform="translate(0,16)">')

# ---------------------------------------------------------------- panel A
A0, A1 = 86, 352
panel(A0, A1, "A", "Pré-treino fora do cluster-alvo")

box(18, 116, 154, 78, "Treino dos doadores",
    ["datasets fora de C (dos 36)", "condição `recon`", "+ controles pareados por GC", "(`genomic_gc_matched`)"])
text(22, 211, "✗", size=BODY + 1, color=RED, weight="bold")
lines(34, 211, ["partições de teste e negativos", "da fonte não entram no pool"], color=GRAY, style="italic")

barrier(182, 118, 11, 88)
text(198, 220, "E(C)", size=HEAD, weight="bold", color=RED)
data_flow([(172, 155), (206, 155)])

box(206, 132, 112, 46, "`pool(C)`", ["doadores − E(C)"], fill=L_TEAL, stroke=TEAL)
lines(262, 192, ["≈ 200 mil registros;", "84–88% do iPro-MP"], color=MUTED, style="italic", anchor="middle")

box(120, 268, 120, 42, "Registros de C", ["treino e teste"], fill=L_GRAY)
config_flow([(187, 268), (187, 209)])
lines(198, 240, ["vizinhança com C: só", "critério de exclusão"], color=PURPLE, style="italic")

data_flow([(318, 155), (332, 155)])
rect(332, 116, 158, 124, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(411, 132, "Pré-treino (G3 ou G1)", size=HEAD, weight="bold", anchor="middle")
text(411, 148, "folds do pool: treino em P1–P4", anchor="middle", color=GRAY)
folds(349, 155, "P", TEAL, L_TEAL, hollow=0)
lines(411, 186, ["validação em P0: melhor MCC", "um ajuste, sem refit", "teto 20 épocas, paciência 5", "desvio declarado da regra A"],
      anchor="middle", color=GRAY)

data_flow([(490, 177), (504, 177)])
box(504, 146, 86, 62, "Checkpoint", ["θ_{0}(D, s, g)", "um por alvo ×", "semente × grupo"],
    fill=L_ORANGE, stroke=ORANGE)

box(262, 270, 214, 74, "Arquitetura por alvo e grupo",
    ["G3: fixada pela busca interna em D", "G1: publicada, aplicável a D",
     "igual no pré-treino e no fine-tuning"], fill=L_PURPLE, stroke=PURPLE, top=6)
config_flow([(411, 270), (411, 242)])
text(404, 260, "só configuração", color=PURPLE, style="italic", anchor="end")
text(369, 340, "nenhuma amostra nem peso de D", color=PURPLE, style="italic", anchor="middle")

lines(500, 228, ["Cada uma das 10", "sementes repete o", "fluxo completo,", "inclusive o", "pré-treino. Alvos", "de C com lock igual", "compartilham θ_{0}."],
      color=MUTED, style="italic")

# ---------------------------------------------------------------- panel B
B0, B1 = 368, 600
panel(B0, B1, "B", "Treino no alvo: local e fine-tuning")

box(18, 440, 112, 70, "`train(D)`", ["`orig-common-v1`", "negativos da fonte"])
data_flow([(74, 440), (74, 423), (138, 423)])
data_flow([(74, 510), (74, 529), (138, 529)])

box(140, 396, 160, 54, "Fine-tuning", ["inicialização: θ_{0}(D, s, g)", "mesmo alvo, semente e grupo"],
    fill=L_ORANGE, stroke=ORANGE)
box(140, 456, 160, 44, None, ["todas as camadas; taxa, lote e", "otimizador do lock, estado novo"],
    fill=L_ORANGE, stroke=ORANGE)
box(140, 508, 160, 42, "Local", ["inicialização aleatória"], fill=L_GRAY)

data_flow([(300, 423), (316, 423)])
data_flow([(300, 529), (316, 529)])
rect(316, 396, 132, 154, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(382, 413, "Mesma receita", size=HEAD, weight="bold", anchor="middle")
text(382, 427, "em cada percurso", anchor="middle", color=GRAY)
text(382, 445, "5 folds internos de D", anchor="middle", color=GRAY)
folds(320, 451, "D", NAVY, L_GRAY)
lines(382, 482, ["teto de 50 épocas", "paciência de 15", "época = mediana inferior", "das melhores épocas", "dos folds"],
      anchor="middle", color=GRAY)

data_flow([(448, 423), (462, 423)])
data_flow([(448, 529), (462, 529)])
box(462, 396, 128, 54, "Refit (estratégia A)", ["todo `train(D)`", "na época ê_{FT}"])
box(462, 496, 128, 54, "Refit (estratégia A)", ["todo `train(D)`", "na época ê_{loc}"])
lines(526, 466, ["ê_{FT} e ê_{loc} podem", "diferir"], anchor="middle", color=MUTED, style="italic")

text(140, 566, "Análise de sensibilidade: ensemble dos checkpoints dos folds (estratégia C).",
     color=MUTED, style="italic")

# ---------------------------------------------------------------- panel C
C0, C1 = 612, 926
panel(C0, C1, "C", "Avaliação e contrastes")

padlock(398, 638)
text(415, 649, "Abertura única após o lock", size=BODY, weight="bold", color=RED)
text(415, 662, "protocolo v6", size=BODY, color=RED)
barrier(398, 668, 226, 10)

box(398, 688, 200, 48, "`test(D)` · `orig-common-v1`", ["negativos da fonte", "modelos local e fine-tuning"])
box(398, 754, 200, 48, "`test(D)` · `recon`", ["zero-shot: θ_{0} sem ajuste", "nenhuma etapa de treino a mais"])

# Matrix: rows G3, G1; columns local, fine-tuning, zero-shot.
MX, MY, CW, RH = 50, 684, 100, 30
cols = [("Local", "`orig-common-v1`"), ("Fine-tuning", "`orig-common-v1`"), ("Zero-shot", "`recon`")]
for j, (c, sub) in enumerate(cols):
    text(MX + j * CW + CW / 2, MY - 19, c, weight="bold", anchor="middle", color=INK)
    text(MX + j * CW + CW / 2, MY - 6, sub, anchor="middle", color=MUTED)
for i, g in enumerate(["G3", "G1"]):
    text(MX - 8, MY + i * RH + RH / 2 + 4, g, size=HEAD, weight="bold", anchor="end")
    for j in range(3):
        fill = L_ORANGE if j == 1 else (L_TEAL if j == 2 else "#FFFFFF")
        rect(MX + j * CW, MY + i * RH, CW, RH, fill=fill, stroke=BOX_LINE, rx=0)
# (1) fine-tuning x local inside each row, badge on the column border
for i in range(2):
    cy = MY + i * RH + RH / 2
    poly([(MX + CW * 0.3, cy), (MX + CW * 1.45, cy)], INK, 1.2, start=True)
    badge(MX + CW, cy, 1, INK)
# (2) primary: G3 x G1 under fine-tuning, badge on the row border
x2 = MX + CW * 1.75
poly([(x2, MY + 4), (x2, MY + 2 * RH - 4)], NAVY, 2.2, start=True)
badge(x2, MY + RH, 2, NAVY)
# (3) secondary: zero-shot column
rect(MX + 2 * CW, MY, CW, 2 * RH, fill="none", stroke=TEAL, sw=2.2, rx=0)
badge(MX + 2.5 * CW, MY + RH, 3, TEAL)

# Contrast table.
TY = 764
add(f'<line x1="18" y1="{TY}" x2="390" y2="{TY}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
text(22, TY - 6, "Contraste", weight="bold")
text(176, TY - 6, "Pergunta científica", weight="bold")
rows = [
    (1, INK, ["**Descritivo:** fine-tuning", "× local, em cada grupo"],
     ["O pré-treino com dados de outros", "organismos acrescenta valor ao", "treino no alvo?"]),
    (2, NAVY, ["**Primário:** G3 × G1,", "ambos com fine-tuning"],
     ["O CapsProm supera o CNNProm", "sob o mesmo protocolo de", "transferência?"]),
    (3, TEAL, ["**Secundário:** G3 × G1", "zero-shot, `recon` de D"],
     ["Até que ponto os pesos pré-treinados", "generalizam para o alvo sem", "ajuste local?"]),
]
y = TY + 16
for n, col, left, right in rows:
    badge(26, y - 4, n, col)
    lines(38, y, left, color=INK)
    lines(176, y, right, color=GRAY)
    y += 3 * LEAD + 7
text(398, 820, "Nenhuma seta volta do teste para", color=MUTED, style="italic")
text(398, 833.5, "decisões de treino ou de seleção.", color=MUTED, style="italic")
lines(398, 856, ["Regras: simetria R-173; doadores R-181;", "controles R-163; exclusão v3 R-219;",
                 "folds do pool R-214; arquitetura R-186;", "sementes R-183; refit A/C R-189;",
                 "zero-shot R-185; M-8 R-232;", "famílias de Holm R-379."], lead=13, color=MUTED)

# ---------------------------------------------------------------- cross-panel routes, drawn last
# Checkpoint -> right lane -> fine-tuning init (B) and zero-shot test (C).
TRUNK = 614
weight_flow([(590, 177), (TRUNK, 177), (TRUNK, 360), (292, 360), (292, 394)])
weight_flow([(TRUNK, 360), (TRUNK, 778), (600, 778)])
add(f'<text x="{TRUNK + 11}" y="512" font-family="{TEXT}" font-size="{BODY}" fill="{ORANGE}" font-weight="bold" '
    f'text-anchor="middle" transform="rotate(90 {TRUNK + 11} 512)">Zero-shot: sem ajuste de pesos em D</text>')
# Trained models -> main test (C). No arrow ever returns upward.
data_flow([(590, 423), (603, 423), (603, 712), (600, 712)])
data_flow([(572, 550), (572, 686)])

add("</g>")

save(HERE, "transfer_protocol_flow", W, H, "CapsProm: fluxo de pré-treino, treino no alvo e contrastes")
