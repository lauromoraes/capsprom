"""Generate the CapsProm pretraining, target training and evaluation flow figure.

Writes an editable SVG (text kept as text) sized for a 150 mm text width and, when a
Chromium-based browser is available, a vector PDF of the same page. Labels are in
Portuguese because the figure goes into the thesis; the caption lives in
transfer_protocol_flow_caption.tex.

Usage: python transfer_protocol_flow.py
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEM = "transfer_protocol_flow"

# One user unit = 150 mm / W. With W = 636, 10.5 units print at about 7 pt.
W, H = 640, 950
PRINT_WIDTH_MM = 150

INK, GRAY, MUTED = "#1E2833", "#4E5B68", "#6B7784"
NAVY, ORANGE, PURPLE, RED, TEAL = "#1F3B5C", "#C25E12", "#6A4C93", "#9B2C2C", "#1F7A70"
PANEL_BG, PANEL_LINE, BOX_LINE = "#F5F7F9", "#CDD5DD", "#8C99A6"
L_ORANGE, L_TEAL, L_PURPLE, L_GRAY = "#FBEBDD", "#E0F0EE", "#EEE9F5", "#EDF0F3"
SANS = "Arial, Helvetica, Liberation Sans, sans-serif"
MONO = "Consolas, DejaVu Sans Mono, Liberation Mono, monospace"

BODY, HEAD, TITLE = 10.5, 11.5, 13.0
LEAD = 13.5

out = []


def add(s):
    out.append(s)


TOKEN = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|_\{[^}]+\})")


def rich(s, size):
    """Small inline markup: `code`, **bold**, _{subscript}."""
    parts, back = [], 0.0
    for tok in TOKEN.split(s):
        if not tok:
            continue
        dy = f' dy="{-back:g}"' if back else ""
        back = 0.0
        if tok.startswith("`"):
            parts.append(f'<tspan font-family="{MONO}"{dy}>{html.escape(tok[1:-1])}</tspan>')
        elif tok.startswith("**"):
            parts.append(f'<tspan font-weight="bold"{dy}>{html.escape(tok[2:-2])}</tspan>')
        elif tok.startswith("_{"):
            back = round(size * 0.28, 2)
            parts.append(f'<tspan dy="{back:g}" font-size="{size * 0.72:g}">{html.escape(tok[2:-1])}</tspan>')
        else:
            parts.append(f"<tspan{dy}>{html.escape(tok)}</tspan>" if dy else html.escape(tok))
    return "".join(parts)


def text(x, y, s, size=BODY, color=INK, weight="normal", anchor="start", style="normal", family=SANS, extra=""):
    add(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" font-style="{style}" text-anchor="{anchor}" {extra}>{rich(s, size)}</text>')


def lines(x, y, rows, size=BODY, lead=LEAD, **kw):
    for i, s in enumerate(rows):
        text(x, y + i * lead, s, size=size, **kw)


def rect(x, y, w, h, fill="#FFFFFF", stroke=BOX_LINE, sw=1.0, rx=4, dash=None, extra=""):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{sw}"{da} {extra}/>')


def box(x, y, w, h, head, rows=(), fill="#FFFFFF", stroke=BOX_LINE, dash=None, sw=1.0, head_color=INK,
        row_color=GRAY, top=None):
    """Box with a bold head line and centred body lines, vertically centred unless top is given."""
    rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, sw=sw)
    n = len(rows)
    block = HEAD + 3 + n * LEAD - 3 if head else n * LEAD
    y0 = y + (top if top is not None else (h - block) / 2) + HEAD * 0.8
    cx = x + w / 2
    if head:
        text(cx, y0, head, size=HEAD, weight="bold", anchor="middle", color=head_color)
        y0 += HEAD + 3
    for i, s in enumerate(rows):
        text(cx, y0 + i * LEAD, s, anchor="middle", color=row_color)


MARKERS = {NAVY: "a-navy", ORANGE: "a-orange", PURPLE: "a-purple", RED: "a-red", TEAL: "a-teal", INK: "a-ink"}


def poly(points, color=NAVY, sw=1.3, dash=None, end=True, start=False):
    d = "M" + " L".join(f"{x},{y}" for x, y in points)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    m = MARKERS.get(color)
    me = f' marker-end="url(#{m})"' if end else ""
    ms = f' marker-start="url(#{m})"' if start else ""
    add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round"{da}{me}{ms}/>')


def data_flow(points):
    poly(points, NAVY, 1.3)


def config_flow(points):
    poly(points, PURPLE, 1.3, dash="5 3")


def weight_flow(points, end=True):
    """Weight transfer: a hollow orange pipe, distinct from data flow in colour and in grey scale."""
    poly(points, ORANGE, 3.6, end=end)
    inner = list(points)
    if end:
        (x1, y1), (x2, y2) = inner[-2], inner[-1]
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        k = max(length - 9, 0) / length
        inner[-1] = (round(x1 + (x2 - x1) * k, 2), round(y1 + (y2 - y1) * k, 2))
    poly(inner, "#FFFFFF", 1.2, end=False)


_clip = [0]


def barrier(x, y, w, h):
    """Hatched bar drawn with clipped vector lines (a <pattern> fill is rasterised in the PDF)."""
    _clip[0] += 1
    cid = f"barrier{_clip[0]}"
    add(f'<clipPath id="{cid}"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>')
    rect(x, y, w, h, fill="#F7E4E4", stroke="none", rx=0)
    d = " ".join(f"M{x + k},{y + h} L{x + k + h},{y}" for k in range(-int(h), int(w) + 1, 5))
    add(f'<path d="{d}" stroke="{RED}" stroke-width="1.3" clip-path="url(#{cid})"/>')
    rect(x, y, w, h, fill="none", stroke=RED, sw=1.1, rx=0)


def padlock(x, y, color=RED):
    add(f'<path d="M{x + 2.5},{y + 5} v-2 a3.5,3.5 0 0 1 7,0 v2" fill="none" stroke="{color}" stroke-width="1.4"/>')
    rect(x, y + 5, 12, 8.5, fill=color, stroke=color, sw=1, rx=1.5)


def folds(x, y, prefix, color, fill, hollow=None):
    """Five inner folds numbered from 0, as in the specs; fold `hollow` is drawn dashed."""
    for i in range(5):
        dash = "2 1.5" if i == hollow else None
        rect(x + i * 25, y, 22, 14, fill="#FFFFFF" if i == hollow else fill, stroke=color, sw=0.9, rx=2,
             dash=dash)
        text(x + i * 25 + 11, y + 10.6, f"{prefix}{i}", size=BODY, anchor="middle", color=color,
             weight="bold")


def badge(cx, cy, n, color=INK):
    add(f'<circle cx="{cx}" cy="{cy}" r="7.2" fill="{color}"/>')
    text(cx, cy + 3.8, str(n), size=BODY, anchor="middle", color="#FFFFFF", weight="bold")


def panel(y0, y1, letter, title):
    rect(10, y0, 588, y1 - y0, fill=PANEL_BG, stroke=PANEL_LINE, sw=1, rx=6)
    text(20, y0 + 19, f"{letter}", size=TITLE + 1, weight="bold", color=NAVY)
    text(38, y0 + 19, title, size=TITLE, weight="bold", color=NAVY)


# ---------------------------------------------------------------- document
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{PRINT_WIDTH_MM}mm" height="{PRINT_WIDTH_MM * H / W:.2f}mm" '
    f'viewBox="0 0 {W} {H}">')
add("<title>CapsProm: pré-treino fora do cluster-alvo, treino no alvo e contrastes</title>")
add("<defs>")
for col, mid in MARKERS.items():
    add(f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
        f'markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>')
add("</defs>")
rect(0, 0, W, H, fill="#FFFFFF", stroke="none", rx=0)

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
add(f'<text x="{TRUNK + 11}" y="512" font-family="{SANS}" font-size="{BODY}" fill="{ORANGE}" font-weight="bold" '
    f'text-anchor="middle" transform="rotate(90 {TRUNK + 11} 512)">Zero-shot: sem ajuste de pesos em D</text>')
# Trained models -> main test (C). No arrow ever returns upward.
data_flow([(590, 423), (603, 423), (603, 712), (600, 712)])
data_flow([(572, 550), (572, 686)])

add("</g>")
add("</svg>")

svg_text = "\n".join(out)
svg_path = HERE / f"{STEM}.svg"
svg_path.write_text(svg_text, encoding="utf-8")
print(f"wrote {svg_path}")


def find_browser():
    for name in ("chrome", "msedge", "chromium", "google-chrome"):
        if p := shutil.which(name):
            return p
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if Path(p).exists():
            return p
    return None


browser = find_browser()
if browser is None:
    sys.exit("no Chromium-based browser found; SVG written, PDF skipped")
height_mm = PRINT_WIDTH_MM * H / W
page = ("<!doctype html><meta charset='utf-8'>"
        "<title>CapsProm: fluxo de pré-treino, treino no alvo e contrastes</title>"
        f"<style>@page{{size:{PRINT_WIDTH_MM}mm {height_mm:.2f}mm;margin:0}}"
        f"html,body{{margin:0;padding:0}}svg{{display:block}}</style>{svg_text}")
with tempfile.TemporaryDirectory() as tmp:
    page_path = Path(tmp) / "page.html"
    page_path.write_text(page, encoding="utf-8")
    pdf_path = HERE / f"{STEM}.pdf"
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={Path(tmp) / 'profile'}", f"--print-to-pdf={pdf_path}",
                    page_path.as_uri()], check=True, capture_output=True)
print(f"wrote {pdf_path}")
