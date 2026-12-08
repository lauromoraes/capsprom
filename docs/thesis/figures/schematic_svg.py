"""Shared drawing helpers for the thesis schematics (transfer, datasets, clusters).

Each figure script calls begin(), draws with the helpers below, then save(). Output is an
editable SVG sized for the 150 mm text width and, when a Chromium-based browser is
available, a vector PDF of the same page. One user unit = 150 mm / W; with W = 640,
10.5 units print at about 7 pt.
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


PRINT_WIDTH_MM = 150

INK, GRAY, MUTED = "#1E2833", "#4E5B68", "#6B7784"
NAVY, ORANGE, PURPLE, RED, TEAL = "#1F3B5C", "#C25E12", "#6A4C93", "#9B2C2C", "#1F7A70"
PANEL_BG, PANEL_LINE, BOX_LINE = "#F5F7F9", "#CDD5DD", "#8C99A6"
L_ORANGE, L_TEAL, L_PURPLE, L_GRAY = "#FBEBDD", "#E0F0EE", "#EEE9F5", "#EDF0F3"
# Latin Modern, as in the thesis text; LM Math supplies Greek letters and symbols per glyph.
TEXT = "'LM Roman', 'LM Math', serif"
MONO = "'LM Mono', 'LM Math', monospace"
FONT_FILES = [  # (family, weight, style, TeX Live file)
    ("LM Roman", "normal", "normal", "lmroman10-regular.otf"),
    ("LM Roman", "bold", "normal", "lmroman10-bold.otf"),
    ("LM Roman", "normal", "italic", "lmroman10-italic.otf"),
    ("LM Roman", "bold", "italic", "lmroman10-bolditalic.otf"),
    ("LM Mono", "normal", "normal", "lmmono10-regular.otf"),
    ("LM Mono", "bold", "normal", "lmmonolt10-bold.otf"),
    ("LM Mono", "normal", "italic", "lmmono10-italic.otf"),
    ("LM Math", "normal", "normal", "latinmodern-math.otf"),
]

BODY, HEAD, TITLE = 10.5, 11.5, 13.0
LEAD = 13.5

out = []


def add(s):
    out.append(s)


TOKEN = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|[_^]\{[^}]+\})")


def rich(s, size):
    """Small inline markup: `code`, **bold**, *italic*, _{subscript}, ^{superscript}."""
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
        elif tok.startswith("*"):
            parts.append(f'<tspan font-style="italic"{dy}>{html.escape(tok[1:-1])}</tspan>')
        elif tok[0] in "_^" and tok[1] == "{":
            back = round(size * (0.28 if tok[0] == "_" else -0.36), 2)
            parts.append(f'<tspan dy="{back:g}" font-size="{size * 0.72:g}">{html.escape(tok[2:-1])}</tspan>')
        else:
            parts.append(f"<tspan{dy}>{html.escape(tok)}</tspan>" if dy else html.escape(tok))
    return "".join(parts)


def text(x, y, s, size=BODY, color=INK, weight="normal", anchor="start", style="normal", family=TEXT, extra=""):
    add(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" font-style="{style}" text-anchor="{anchor}" {extra}>{rich(s, size)}</text>')


def lines(x, y, rows, size=BODY, lead=LEAD, **kw):
    for i, s in enumerate(rows):
        text(x, y + i * lead, s, size=size, **kw)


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
    """Math-aware text: $italic$ runs, **bold** vectors, one level of _{sub} / ^{sup}; the baseline
    is restored after each script."""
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


def rect(x, y, w, h, fill="#FFFFFF", stroke=BOX_LINE, sw=1.0, rx=4, dash=None, extra=""):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{sw}"{da} {extra}/>')


def box(x, y, w, h, head, rows=(), fill="#FFFFFF", stroke=BOX_LINE, dash=None, sw=1.0, head_color=INK,
        row_color=GRAY, top=None):
    """Box with a bold head and centred body lines, vertically centred unless top is given.

    `head` is one line, or a list of lines for a head that does not fit the box width.
    """
    rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, sw=sw)
    heads = [head] if isinstance(head, str) else list(head or [])
    n = len(rows)
    hblock = HEAD + (len(heads) - 1) * LEAD if heads else 0
    block = hblock + 3 + n * LEAD - 3 if heads else n * LEAD
    y0 = y + (top if top is not None else (h - block) / 2) + HEAD * 0.8
    cx = x + w / 2
    for i, line in enumerate(heads):
        text(cx, y0 + i * LEAD, line, size=HEAD, weight="bold", anchor="middle", color=head_color)
    if heads:
        y0 += hblock + 3
    for i, s in enumerate(rows):
        text(cx, y0 + i * LEAD, s, anchor="middle", color=row_color)


MARKERS = {NAVY: "a-navy", ORANGE: "a-orange", PURPLE: "a-purple", RED: "a-red", TEAL: "a-teal", INK: "a-ink",
           GRAY: "a-gray"}  # gray: training-only paths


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


def vec(x, y, n, size, fill, horizontal=False, filled=None, stroke=TEAL):
    """A capsule vector as n cells; `filled` cells (from the start) are shaded."""
    for k in range(n):
        cx, cy = (x + k * size, y) if horizontal else (x, y + k * size)
        shade = fill if filled is None or k < filled else "#FFFFFF"
        rect(cx, cy, size, size, fill=shade, stroke=stroke, sw=0.6, rx=0)


def panel(y0, y1, letter, title, width=588):
    rect(10, y0, width, y1 - y0, fill=PANEL_BG, stroke=PANEL_LINE, sw=1, rx=6)
    text(20, y0 + 19, f"{letter}", size=TITLE + 1, weight="bold", color=NAVY)
    text(38, y0 + 19, title, size=TITLE, weight="bold", color=NAVY)


def font_faces():
    """@font-face rules pointing at the TeX Live files (located with kpsewhich)."""
    # shortcut: the SVG embeds this machine's file:// paths, so other machines fall back to
    # system serif fonts when viewing the SVG; regenerate the figure there to fix it.
    if shutil.which("kpsewhich") is None:
        sys.exit("kpsewhich not found: a TeX Live installation provides the Latin Modern fonts")
    files = [f for *_, f in FONT_FILES]
    found = subprocess.run(["kpsewhich", *files], capture_output=True, text=True).stdout.split()
    paths = {Path(p).name: Path(p) for p in found}
    if missing := [f for f in files if f not in paths]:
        sys.exit(f"Latin Modern files not found by kpsewhich: {missing}")
    return "".join(f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:{st};"
                   f"src:url('{paths[f].resolve().as_uri()}')}}" for fam, w, st, f in FONT_FILES)


def begin(width, height, title):
    """Start a new figure: SVG header, arrow markers, white page."""
    out.clear()
    _clip[0] = 0
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{PRINT_WIDTH_MM}mm" '
        f'height="{PRINT_WIDTH_MM * height / width:.2f}mm" viewBox="0 0 {width} {height}">')
    add(f"<title>{html.escape(title)}</title>")
    add("<defs>")
    add(f"<style>{font_faces()}</style>")
    for col, mid in MARKERS.items():
        add(f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
            f'markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
            f'fill="{col}"/></marker>')
    add("</defs>")
    rect(0, 0, width, height, fill="#FFFFFF", stroke="none", rx=0)


def find_browser():
    for name in ("chrome", "msedge", "chromium", "google-chrome"):
        if p := shutil.which(name):
            return p
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if Path(p).exists():
            return p
    return None


def _light(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.8


def lint(svg_text, width):
    """Warn on the spec rules a script can check: 7 pt text floor, three box fills, reserved dashes."""
    warnings = []
    floor = BODY * width / 640 - 0.01  # 10.5 units print at 7 pt when W = 640
    small = sorted({float(v) for v in re.findall(r'<text [^>]*font-size="([\d.]+)"', svg_text)
                    if float(v) < floor})
    if small:
        warnings.append(f"text below 7 pt: font-size {small} (floor {floor + 0.01:g})")
    skip = {"#FFFFFF", PANEL_BG.upper(), "#F7E4E4"}  # white, panel, test tag (spec, Rules)
    skip |= {"#CAE7CA", "#C7DDEC", "#FFDFC3", "#F5C9C9"}  # 25 % nucleotide tints of lettered cells (spec, Layer 3)
    fills = {f.upper() for f in re.findall(r'<rect [^>]*fill="(#[0-9A-Fa-f]{6})"', svg_text)}
    fills = sorted(f for f in fills - skip if _light(f))
    if len(fills) > 3:
        warnings.append(f"{len(fills)} light box fills, spec allows 3: {fills}")
    for el in re.findall(r"<[^>]*stroke-dasharray[^>]*>", svg_text):
        m = re.search(r'stroke-dasharray="([\d.]+)', el)
        if not m:  # dash set in a style attribute (matplotlib) or "none": not a schematic dash
            continue
        dash = float(m.group(1))
        stroke = re.search(r'stroke="(#[0-9A-Fa-f]{6})"', el)
        stroke = stroke.group(1).upper() if stroke else "?"
        if dash > 2 and stroke not in (PURPLE.upper(), RED.upper()):  # dots (<= 2): guides, training only, hollow folds
            warnings.append(f"dashed stroke {stroke} is neither purple nor red: dashes mean configuration or the test path")
    for w in dict.fromkeys(warnings):
        print(f"lint: {w}")
    return warnings


def save(directory, stem, width, height, pdf_title):
    """Close the SVG, lint it, write <stem>.svg, and print <stem>.pdf through a headless browser."""
    add("</svg>")
    svg_text = "\n".join(out)
    lint(svg_text, width)
    svg_path = Path(directory) / f"{stem}.svg"
    svg_path.write_text(svg_text, encoding="utf-8")
    print(f"wrote {svg_path}")
    browser = find_browser()
    if browser is None:
        sys.exit("no Chromium-based browser found; SVG written, PDF skipped")
    height_mm = PRINT_WIDTH_MM * height / width
    page = ("<!doctype html><meta charset='utf-8'>"
            f"<title>{html.escape(pdf_title)}</title>"
            f"<style>@page{{size:{PRINT_WIDTH_MM}mm {height_mm:.2f}mm;margin:0}}"
            f"html,body{{margin:0;padding:0}}svg{{display:block}}</style>{svg_text}")
    with tempfile.TemporaryDirectory() as tmp:
        page_path = Path(tmp) / "page.html"
        page_path.write_text(page, encoding="utf-8")
        pdf_path = Path(directory) / f"{stem}.pdf"
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={Path(tmp) / 'profile'}", f"--print-to-pdf={pdf_path}",
                        page_path.as_uri()], check=True, capture_output=True)
    print(f"wrote {pdf_path}")
