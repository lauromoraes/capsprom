"""Generate the model construction figure: configuration per group, final fit, test and inference.

Local setting only (one dataset D); the transfer setting has its own figure
(transfer_protocol_flow.py). Labels are in Portuguese because the figure goes into the
thesis; the caption lives in model_construction_flow_caption.tex. Drawing helpers:
schematic_svg.py.

Usage: python model_construction_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 968
X0, X1 = 10, 630  # panel edges
PW = X1 - X0

begin(W, H, "CapsProm: construção, teste e avaliação dos modelos")


def pill(x, y, label, reported=False):
    """Status tag: dashed grey for scores never reported, solid teal for the reported test."""
    w = round(len(label) * 5.25 + 14)
    if reported:
        rect(x, y, w, 14, fill=L_TEAL, stroke=TEAL, sw=1, rx=7)
    else:
        rect(x, y, w, 14, fill="#FFFFFF", stroke=MUTED, sw=1, rx=7, dash="3 2")
    text(x + w / 2, y + 10.5, label, anchor="middle", color=TEAL if reported else MUTED,
         style="normal" if reported else "italic", weight="bold" if reported else "normal")
    return w


def stripe(y0, y1, label, note):
    rect(160, y0, X1 - 168, y1 - y0, fill="#FFFFFF", stroke=PANEL_LINE, sw=1, rx=4)
    text(168, y0 + 15, f"**{label}**  ·  *{note}*", color=NAVY)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Fluxo de dados ou modelo")
config_flow([(196, 20), (226, 20)])
text(232, 24, "Configuração derivada ou fixada")
pill(410, 13, "não reportado")
pill(510, 13, "reportado", reported=True)
barrier(14, 37, 30, 10)
text(50, 46, "Barreira do teste")
text(160, 46, "**D** = dataset-alvo · **lock** = configuração travada antes do teste · "
              "**ê** = época selecionada")
add(f'<line x1="{X0}" y1="58" x2="{X1}" y2="58" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(66, 458, "A", "Seleção da configuração em train(D), por grupo", width=PW)

rect(18, 120, 132, 244, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(84, 146, "`train(D)`", size=HEAD, weight="bold", anchor="middle")
lines(84, 164, ["`orig-common-v1`", "negativos da fonte"], anchor="middle", color=GRAY)
lines(84, 214, ["5 folds internos", "agrupados por", "homologia"], anchor="middle", color=GRAY)
folds(23, 256, "D", NAVY, L_GRAY)
lines(84, 296, ["os mesmos folds", "servem a todos", "os grupos"], anchor="middle", color=MUTED, style="italic")

# G3 and the controls derived from its lock
stripe(96, 276, "G3 · CapsProm", "busca em duas etapas")
data_flow([(150, 163), (168, 163)])
box(168, 120, 150, 88, "Screening", ["Sobol, 64 configurações", "fold 0, semente 42", "regra A (δ = 0,01)"],
    top=4)
pill(204, 190, "não reportado")
data_flow([(318, 163), (332, 163)])
box(332, 120, 134, 88, "Busca TPE", ["espaço congelado", "K = 50, S = 10, poda", "MCC interno médio"], top=4)
pill(362, 190, "não reportado")
data_flow([(466, 163), (480, 163)])
box(480, 120, 142, 88, "Lock (regra B)", ["menos parâmetros", "dentro de δ = 0,01", "do melhor trial"],
    fill=L_TEAL, stroke=TEAL, top=10)
padlock(600, 126, color=TEAL)

config_flow([(492, 208), (492, 214), (399, 214), (399, 222)])
config_flow([(551, 208), (551, 222)])
box(332, 222, 134, 48, "Ablações E8–E10", ["roteamento, repre-", "sentação e fusão"])
box(480, 222, 142, 48, "G2a · CNN pareada", ["mesmo stem, sem cápsulas,", "parâmetros pareados"])

# G0
stripe(284, 372, "G0 · Clássicos", "grade exaustiva")
data_flow([(150, 334), (168, 334)])
rect(168, 306, 298, 58, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
lines(176, 321, ["regressão logística: C ∈ {0,01; 0,1; 1; 10}", "XGBoost: 3 × 2 × 2 = 12 configurações",
                 "atributos k = 3 + R4b; MCC interno médio"], color=GRAY)
pill(390, 346, "não reportado")
data_flow([(466, 334), (480, 334)])
box(480, 306, 142, 58, "Lock por família", ["≤ 0,005, o mais barato;", "melhor membro por", "MCC interno"],
    fill=L_TEAL, stroke=TEAL)

# G1
stripe(380, 450, "G1 · CNNProm publicado", "sem busca")
box(168, 402, 298, 40, None, ["`cnnprom_table2` se o artigo traz a linha de D;",
                              "senão `cnnprom_usual` (regra C1)"], fill=L_PURPLE, stroke=PURPLE)
config_flow([(466, 422), (480, 422)])
box(480, 402, 142, 40, "Configuração fixa", ["do artigo"], fill=L_TEAL, stroke=TEAL)

# ---------------------------------------------------------------- panel B
panel(468, 610, "B", "Ajuste final de cada lock", width=PW)
text(X1 - 8, 487, "G0, G1, G2a, G3 e ablações; 10 sementes", anchor="end", color=MUTED, style="italic")

box(18, 500, 190, 82, "Seleção de épocas", ["5 folds × 10 sementes", "teto 50, paciência 15",
                                              "ê = mediana inferior"], top=4)
pill(66, 564, "não reportado")
data_flow([(208, 541), (222, 541)])
box(222, 500, 190, 82, "Refit (estratégia A)", ["todo `train(D)`, época ê,", "pesos da última época",
                                                  "G0: refit direto", "*sensibilidade: estratégia C*"], top=2)
box(428, 500, 194, 82, "Predições OOF de treino", ["dos modelos dos folds:", "calibrador e limiar",
                                                     "secundário, nunca do teste"], top=4)

# ---------------------------------------------------------------- panel C
panel(620, 960, "C", "Teste e inferência", width=PW)
padlock(330, 628)
text(347, 639, "Abertura única após o lock", weight="bold", color=RED)
text(347, 652, "protocolo v6", color=RED)
barrier(222, 660, 400, 10)

data_flow([(317, 582), (317, 680)])
data_flow([(525, 582), (525, 680)])
box(222, 680, 400, 52, "`test(D)` · `orig-common-v1`",
    ["limiar 0,5 (primário); limiar e calibrador OOF (secundários)", "predições por registro e semente"])
data_flow([(222, 706), (208, 706)])
box(18, 674, 190, 70, "Métricas por semente", ["MCC (primária), AUROC,", "Brier, log-loss, ECE"], top=4)
pill(78, 726, "reportado", reported=True)

data_flow([(113, 744), (113, 760)])
chain = [("Efeito do dataset", ["mediana das diferenças", "de MCC pareadas", "por semente"]),
         ("Efeito do cluster", ["mediana dos datasets", "do mesmo cluster", "de dependência"]),
         ("Teste entre clusters", ["Wilcoxon bilateral", "(≥ 10 clusters) e IC", "bootstrap por cluster"]),
         ("Correção de Holm", ["α = 0,05 dentro", "de cada família", "predeclarada"])]
bw, gap = 140, 12
for i, (head, rows) in enumerate(chain):
    x = 18 + i * (bw + gap)
    box(x, 760, bw, 70, head, rows, fill=L_GRAY)
    if i:
        data_flow([(x - gap, 795), (x, 795)])

# Families of contrasts (M-16, R-379)
TY = 852
add(f'<line x1="18" y1="{TY}" x2="622" y2="{TY}" stroke="{BOX_LINE}" stroke-width="0.8"/>')
text(22, TY - 6, "Família", weight="bold")
text(150, TY - 6, "Contrastes nesta figura", weight="bold")
text(424, TY - 6, "Em outra figura ou regra", weight="bold")
fams = [(NAVY, "Primária · Holm", "E3: G3 × G1, locais", "E6: transferência"),
        (TEAL, "Secundária · Holm", "E4: G3 × G2a; E5: G3 × melhor G0", "E7: zero-shot"),
        (MUTED, "Descritiva", "E5: G3 × referência; E8–E10: ablações", "efeito com IC; sem p-valor")]
for i, (col, fam, here, there) in enumerate(fams):
    y = TY + 17 + i * 19
    rect(18, y - 11, 4, 14, fill=col, stroke=col, rx=0)
    text(28, y, fam, weight="bold", color=col)
    text(150, y, here, color=INK)
    text(424, y, there, color=GRAY)
lines(18, 926, ["Um E3 positivo indica que o CapsProm buscado supera a arquitetura publicada; a atribuição às",
                "cápsulas vem de E4 (G2a). Regras: M-17/R-205, R-376, R-189, M-16/R-379, protocolo v6."],
      color=MUTED, style="italic")

save(HERE, "model_construction_flow", W, H, "CapsProm: construção, teste e avaliação dos modelos")
