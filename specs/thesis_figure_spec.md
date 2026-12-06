# Thesis Figure Specification

Canonical rules and templates for every figure, schematic, and chart in the
thesis (`docs/thesis/`). It complements the figure/table reference rule and the
feature-diagram rules in `specs/academic_writing_spec.md`.

## Precedence

The thesis text fixes notation, terms, and legibility; figures adapt to it.
A figure never introduces a symbol, term, or abbreviation the text does not
use, and labels follow `docs/nomenclature.md` and the notation of
`specs/academic_writing_spec.md`. When a figure cannot show something legibly,
the figure changes, not the text (see Contingency).

## Figure Nomenclature

Figures and captions use the thesis terms of `docs/nomenclature.md`. Internal codes
(`docs/glossary.md`) never appear in a figure or caption; the traceability appendix maps
them. The table fixes the label for each code that the schematics use; when space is short,
a figure may use the short form if the caption or a legend spells it out once.

| Code | Figure label | Short form |
|---|---|---|
| G0 | classical baselines | — |
| G1 | CNNProm | — |
| G2a | parameter-matched CNN | matched CNN |
| G2b | tuned CNN | — |
| G3 | tuned CapsProm | — |
| E-number (E3, E6, …) | "Experiment n" with the thesis number (glossary: thesis numbering) | Exp. n |
| `orig-common-v1`, orig | published datasets | published |
| `recon` | reconstructed datasets | reconstructed |
| `genomic_gc_matched`, genomic controls | genomic GC-matched negatives | GC-matched negatives |
| source negatives | source-provided negatives | — |
| lock, locked configuration | selected configuration | selection |
| frozen space | fixed search space | — |
| screening (Sobol) | preliminary screening | — |
| zero-shot | leave-one-cluster-out evaluation | leave-one-cluster-out |
| canonicalization | harmonization | — |
| reference coordinate mapping, B1–B4, B2/B3 | coordinate mapping | mapping |
| build audit, `audit_*` scripts | independent audit | audit |
| strict-DNA | ACGT-only | — |
| group-safe split, partition by group | grouped split | — |
| exclusion ledger | cross-dataset exclusion list | exclusion list |
| final fit | final refit | refit |
| rule A, rule B, strategy A/C, rule C1 | the rule itself, in words (e.g. "fewest parameters within δ of the best") | — |
| protocol v6, contract v3, manifest v5 | preregistered protocol; otherwise omit | — |
| R-nnn, M-n, F-nnn | omitted (traceability appendix) | — |
| nt | bp (81-bp window when used as an adjective) | — |

A code that is missing here gets its row before it is drawn, with the term taken from
`docs/nomenclature.md` or proposed there first.

## Language

Figure labels, legends, and captions are in English, like the thesis text.
Internal codes (R-nnn, F-nnn, M-n, config versions, hashes) do not appear in
figures or captions; they belong in the traceability appendix.

## Engines

Each figure type has one engine. Do not mix engines inside one figure, except
for the TikZ math overlay described under Contingency.

| Figure type | Examples | Engine | Template |
|---|---|---|---|
| Dense schematic: multi-panel protocol, data flow, architecture | transfer protocol, dataset construction, model construction | SVG via `docs/thesis/figures/schematic_svg.py` | Template A |
| Small diagram with mathematical labels | feature encodings, k-mer tokenization, single-path flowcharts | TikZ inside the chapter, styles from `preamble/figure_styles.tex` | Template B |
| Data chart: metrics, curves, distributions, sequence logos | results, EDA | matplotlib with `docs/thesis/figures/plot_style.py` | Template C |

Hand-drawn styles (matplotlib xkcd mode) are not used in thesis figures.
Raster images (PNG, JPG) are allowed only for inherently raster content, at
300 dpi or more at printed size.

## Page Geometry

- Text block: 150 mm wide, 237 mm tall (A4, 3 cm margins, 12 pt body).
- Design every figure at its printed width: full width 150 mm, or half width
  72 mm for side-by-side panels. Include it at that width (`width=\textwidth`
  or `width=0.48\textwidth`); never rescale it by another factor.
- A full-page figure plus its short caption must fit in 237 mm. When the
  figure is taller than about 190 mm, the long caption goes to the facing page
  or to the text, and the figure keeps a short caption.
- `sidewaysfigure` only when the content is inherently wide; its printed
  sizes follow the same minimums.

## Legibility

- Minimum printed text size: 7 pt, including the base symbol of a subscripted
  label, axis tick labels, and legend entries. First-level sub- and superscripts
  print at the engine's script size (6 pt on the 8 pt `\scriptsize` of TikZ; 72 %
  of the base in `mt()` and `rich()`); second-level scripts are not used. Body
  labels 7–9 pt; panel titles 9–10 pt; nothing larger than the 12 pt caption
  text.
- TikZ: never use `transform shape` or `scale` on figures that contain text.
  When a diagram does not fit, split it into panels or simplify it.
- SVG: one user unit is `150 mm / viewBox width`. With the helper's 640-unit
  width, 10.5 units print at 7 pt, the floor. Wider viewBoxes need larger font
  sizes in proportion.
- Minimum line width: 0.5 pt printed. Arrows and connectors 0.8–1.2 pt.
- Labels never overlap other labels or marks; check the compiled PDF at 100 %.

## Typography

- Text font: Latin Modern, matching `lmodern` in the thesis preamble.
  - TikZ: inherited from the document.
  - matplotlib: `text.usetex` with `lmodern` (Type 1 fonts, identical math).
  - SVG: Latin Modern through `@font-face` on the TeX Live `.otf` files in the
    page that `schematic_svg.save()` prints; Greek letters and math symbols
    come from `latinmodern-math.otf`. Chrome embeds them as Type 3 fonts (see
    Contingency).
- Monospace (identifiers such as `train(D)`): Latin Modern Mono in TikZ and
  SVG; `\texttt` in matplotlib.
- Math notation follows the text exactly: italic scalar variables, bold
  upright vectors and matrices (as `\mathbf`: **u**, **v**, **W**), upright
  nucleotides and operators, the same sub- and superscripts. In SVG,
  `mt()` of `schematic_svg.py` writes `$x$` italic, `**x**` bold, and
  `_{...}` / `^{...}`; `rich()` handles `**bold**`, `*italic*`, `` `code` ``,
  `_{...}` and `^{...}` but cannot nest them.
- Sentence case for labels and panel titles; no terminal periods in labels.

## Color

Color works in three layers that never share a meaning. Most of every figure is
neutral; color appears only where it carries information. Layers 1 and 2 are
defined in `schematic_svg.py`; all three layers in `preamble/figure_styles.tex` and
`figures/plot_style.py`.

### Layer 1: structure (neutral)

| Name | Hex | Use |
|---|---|---|
| ink | `#1E2833` | text, neutral outlines, axes |
| gray | `#4E5B68` | secondary text |
| muted | `#6B7784` | annotations, de-emphasized elements |
| panel fill / line | `#F5F7F9` / `#CDD5DD` | panel backgrounds |
| box line | `#8C99A6` | neutral box outlines |
| grid | `#DDE3E8` | chart grid lines |

### Layer 2: flow (schematics)

Line style carries the meaning first; the color repeats it.

| Flow | Line style | Color | Light fill |
|---|---|---|---|
| data or trained models | solid arrow | navy `#1F3B5C` | `#EDF0F3` |
| configuration or rule | dashed arrow | purple `#6A4C93` | `#EEE9F5` |
| weight transfer | hollow thick arrow | orange `#C25E12` | `#FBEBDD` |
| held-out test, barrier, TSS | hatching, padlock (only here), tick | red `#9B2C2C` | `#F7E4E4` |
| path into the test set (TikZ `fig test`) | densely dashed arrow, the one dash outside purple | red `#9B2C2C` | — |
| training-only path (reconstruction decoder, auxiliary loss) | dotted arrow (dots ≤ 2), keyed "training only" once; or a separate panel | gray `#4E5B68` | — |
| secondary category of a schematic (e.g. prokaryotic windows, reconstructed datasets) | box fill | teal `#1F7A70` | `#E0F0EE` |
| capsule layers in architecture figures | box fill and a 1.6 outline (1.0 elsewhere), the grayscale cue | teal `#1F7A70` | `#E0F0EE` |
| scalar feature maps in architecture figures | box fill, 1.0 outline | box line `#8C99A6` | `#EDF0F3` |
| routing iteration | dotted curved arrow | purple `#6A4C93` | — |
| one element traced through the layers (e.g. a receptive field) | 1.2 outline and dotted guides, no hatching; never red, which is the test role and lies on the T cells | ink `#1E2833` | — |
| highlighted cell or row of a neutral table or lookup | box fill, outline unchanged | — | `#EDF0F3` |
| score used only for decisions ("not reported") | rounded tag, solid 0.8 outline, italic text; never dashed | muted `#6B7784` | — |
| same genus or entity in separate groups, without a link | shared italic letter beside each member, keyed in the legend | ink `#1E2833` | — |

Layer 2 is not a categorical palette, so the `dataviz` validator does not gate
it; line style does. Its run on 2026-12-06 explains two limits: navy is nearly
ink (chroma 0.07), so a navy element is always an arrow, never the only cue
for a box; and red against orange is ΔE 14.4, below the normal-vision floor of
15, so the two meet only with their own line styles (hatching or padlock,
hollow thick arrow). In one figure teal takes one role only; in an
architecture figure that role is the capsule layers.

### Layer 3: entities (charts and any figure that names models)

Hue marks the model family and lightness marks the variant. The six colors were
checked together with the `dataviz` validator on all pairs: lightness band,
chroma, and normal-vision ΔE ≥ 15 pass; CVD ΔE is ≥ 8 except rose against light
blue (7.7, deutan); the light blue and the light orange are below 3:1 contrast.
Those series therefore always carry a distinct marker or a direct label.

| Entity | Hex | Variants |
|---|---|---|
| tuned CapsProm | `#C25E12` | CapsProm reference architecture and ablations: `#E59A5C` |
| CNNProm | `#1F5F9E` | — |
| parameter-matched CNN, tuned CNN | `#5AA3D6` | — |
| classical baselines | `#2E8B57` | logistic regression and XGBoost by marker, not hue |
| A-CapsProm, SparseCapsProm | `#D46FA8` | rose; CVD ΔE 7.7 against the light blue (deutan), legal only with distinct markers or direct labels |

- **Data sources** (CNNProm, CDBProm, iPro-MP, GraphPro, Bhandari) are told
  apart by marker shape, not hue: ● CNNProm, ■ CDBProm, ▲ iPro-MP,
  ◆ GraphPro, ▼ Bhandari; a hollow marker is a sensitivity-only collection.
  Model colors stay free in charts that cross sources and models.
- **Nucleotides**, only in sequence glyphs, one-hot cells, and logos: A
  `#2CA02C`, C `#1F77B4`, G `#FF7F0E`, T `#D62728` (the logo convention of
  `scripts/generate_graphpro_dataset_logos.py`). T and G sit next to the red
  and orange roles, so no red or orange mark of Layer 2 lies on nucleotide
  cells; the TSS tick stands above them. A cell that carries its letter uses a
  25 % tint of the color with ink text (TikZ `fig nuc`), so the letter keeps
  its contrast; full color only on cells without a letter.
- **Class enrichment** (a feature more frequent in promoters or in
  non-promoters): promoter `#00897B`, non-promoter `#8E5FC2`. Checked with the
  `dataviz` validator in light mode on 2026-12-06: all checks pass (CVD ΔE 11.3
  deutan, normal-vision ΔE 22.3). Bars always carry direct count labels.

### Scales

- **Sequential** (MCC, counts, densities): one hue, navy, light to dark; never
  a rainbow.
- **Diverging** (paired differences such as ΔMCC = CapsProm − CNNProm): orange
  `#C25E12` ↔ gray `#E6E8EB` at zero ↔ blue `#1F5F9E`, so the sign shows which
  model wins. The poles follow the two models of the difference; the midpoint
  is always the neutral gray.

### Rules

- A role or entity keeps its color in every figure and every chapter; a new
  one gets a row here, validated with `node scripts/validate_palette.js` of
  the `dataviz` skill, before it is drawn.
- Color never carries meaning alone: pair it with line style, marker shape,
  hatching, or a direct label, so the figure reads in grayscale.
- Text is ink, gray, or muted, never the series color; a colored mark next to
  it carries the identity. Two exceptions: panel letters and titles are navy,
  and in a schematic a short label that names a role's mark ("TSS", "test",
  the routing update) may take that role's color, except orange, whose 4.3:1
  contrast is below the 4.5:1 that text needs.
- At most three box fills per schematic, not counting white, the panel fill,
  and the red hatching of barriers; more categories go to direct labels or
  small multiples, never to extra hues.

## Styles by Figure Type

- **Flowcharts and protocols.** Read left to right or top to bottom; lettered
  panels on the panel fill; boxes with 4-pt corners and a bold head line;
  orthogonal arrows that never cross a label; numbered circles that tie a
  figure element to the caption (contrasts, steps).
- **Architectures.** Layer blocks left to right, the tensor shape printed under
  each block, one fill per layer type (convolution, primary capsules, routing,
  class capsules) shared by every architecture figure, and the same block
  geometry when a figure recurs with parts highlighted. The reference is
  `capsprom_architecture.py`:
  - Shapes for both windows under each block: 81 bp in ink, 251 bp in gray
    italics, keyed once in the panel ("shapes: 81 bp, *251 bp*").
  - Dimensions are read from the model configuration defaults by the
    generator, never typed, so the figure follows the code.
  - Channels × positions for 1D maps; a sequence is never reshaped into a 2D
    grid. When a panel traces an element through the layers, block widths are
    proportional to sequence positions at one shared scale.
  - Capsules as vectors of cells (`vec()` of `schematic_svg.py`), with ℝ^d and ‖·‖ < 1 next to them;
    class scores as length bars; values that only illustrate are marked
    "illustrative" in the panel.
  - The reconstruction decoder and any training-only path dotted gray, or in a
    separate panel; dashes stay purple (configuration) and red (test path).
  - Flat blocks only; no 3D perspective.
- **Data charts.** No top or right spine; light horizontal grid only; one y
  axis; direct labels for up to four series, legend beyond; confidence
  intervals as capped error bars or a translucent band; per-dataset or
  per-cluster dots behind the summary when they fit; small multiples instead of
  crowded panels; the dataset or cluster order fixed across charts.
- **Sequence diagrams.** Nucleotide cells in the nucleotide colors, positions
  relative to the TSS on the axis (−60 … +20), the TSS marked in red.

### Type and line hierarchy (printed sizes)

| Element | Size and weight |
|---|---|
| panel letter | 10 pt bold |
| panel or chart title | 9 pt bold |
| box head, axis label | 8 pt (bold for box heads) |
| body label, tick label, legend | 7–8 pt |
| annotation | 7 pt italic, muted |
| arrows and connectors | 0.8–1.2 pt; weight transfer 2.5 pt hollow |
| box outlines | 0.6 pt |
| chart lines | 1.0 pt; grid 0.4 pt |

## Structure

- Panels are lettered A, B, C… in bold at the top left, in reading order, and
  the caption describes each by its letter.
- Arrows carry one meaning per style, explained once in the caption or a
  legend.
- Illustrative content (example sequences, schematic curves) is declared
  illustrative in the caption.
- Figures based on another author's method are original drawings; the caption
  or the text cites the source (`specs/academic_writing_spec.md`).

## Files

For a figure with stem `<stem>`, in `docs/thesis/figures/`:

| File | Purpose | Tracked |
|---|---|---|
| `<stem>.py` | generator (Templates A and C) | yes |
| `<stem>.svg` | editable source (Template A) | yes |
| `<stem>.pdf` | vector output included by LaTeX | yes, so the thesis compiles without the generator toolchain |
| `<stem>.tex` | the complete float: placement, width, short and long caption, label | yes |

TikZ figures (Template B) live in the chapter source; a draft may be a standalone
file outside the repository until the figure is accepted. Slide versions of a
figure live with the talk, not in `docs/thesis/figures/`, and this specification
does not govern their sizes. Chart generators read
their inputs from versioned result files, never from MLflow directly, and the
caption states which result set the chart shows. Generated data files and
reports stay out of git (`AGENTS.md`).

## Integration with the Text

A figure is designed for its place in the thesis, never as a standalone image.
Its visual content, caption, LaTeX attributes, and the text that cites it are
planned together and change together.

- **One float file.** `<stem>.tex` holds the whole `figure` environment, so a
  chapter only writes `\input{figures/<stem>}`. Order: placement specifier,
  `\centering`, `\includegraphics[width=...]`, `\caption[short]{long}`,
  `\label{fig:<kebab-name>}`. The short caption is the list-of-figures entry,
  one line, and names what the figure shows.
- **Placement.** `[tbp]` by default; `[p]` for a figure taller than about
  190 mm; `[H]` only when a float would land far from its first reference.
  Width as in Page Geometry, never rescaled.
- **Caption budget.** Figure plus caption must fit the 237 mm text block.
  When they do not, the figure page keeps a one-line caption ending in
  "(continued on the next page)", and the full caption follows in a second
  float with `\ContinuedFloat` and an empty short caption (caption package),
  so the number and the list-of-figures entry stay single. A continued float
  is placed `[tbp]`, even after a `[p]` figure: a caption-only `[p]` float
  rarely fills a float page and holds back every later float. It also
  sets `\captionsetup{singlelinecheck=false}` (a very long caption overflows
  the caption package's one-line width test), and a caption longer than one
  page splits at a panel boundary into further continued floats.
- **Caption content.** In this order: what the figure shows and why; the
  notation and the meaning of each line style, color role, and marker; then one
  paragraph per panel, in panel order, opened by the bold panel letter. Every
  symbol, term, and number in the figure is explained once, either in the
  caption or in the citing text, and uses the same form as there.
- **Text side.** Before the float, the text cites it with
  `Figure~\ref{fig:...}` (and `Figure~\ref{fig:...}(B)` for a panel), says what
  to look at, and draws the conclusion the figure supports; it does not repeat
  the caption. Numbers in the figure that the text also states must be equal.
- **Visual side.** Labels use the text's terms (Figure Nomenclature), panel
  letters match the caption, and anything the caption or the text names (a
  fold, a contrast, a barrier) is visible and labeled in the figure. Prefer
  direct labels to legends, and put in the figure only what the text needs.
- **Explore the medium.** For each figure, consider what serves the reader
  best: splitting into subfigures referenced separately, moving a dense table
  out of the figure into a LaTeX table, a TikZ overlay for math, or a figure
  that recurs across chapters with the same layout and highlighted parts.
- **Check.** Compile the chapter, open the PDF page, and confirm the float
  position, the caption fit, the list-of-figures entry, and every
  cross-reference.

## Templates

### Template A: SVG schematic

```python
"""Generate the <what it shows> figure for the thesis.

Usage: python <stem>.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 400  # 640 units = 150 mm; 10.5 units = 7 pt

begin(W, H, "<figure title>")
panel(10, 190, "A", "<panel title>")
box(30, 40, 160, 60, "<head>", ["<line>"], fill=L_TEAL, stroke=TEAL)
data_flow([(190, 70), (260, 70)])
panel(200, 390, "B", "<panel title>")
save(HERE, "<stem>", W, H, "<figure title>")
```

Run with any Python 3 (standard library only) on a machine with Chrome or Edge.

### Template B: TikZ diagram

```latex
\begin{figure}[tbp]
\centering
\begin{tikzpicture}[node distance=6mm]
\node[fig box] (in) {Input sequence $x_i$};
\node[fig box, below=of in] (enc) {Encoding $\phi(x_i)$};
\node[fig output, below=of enc] (out) {Representation};
\draw[fig data] (in) -- (enc);
\draw[fig data] (enc) -- (out);
\end{tikzpicture}
\caption{<What the reader should understand.>}
\label{fig:<kebab-name>}
\end{figure}
```

Styles and colors come from `docs/thesis/preamble/figure_styles.tex` (`fig box`,
`fig output`, `fig cell`, `fig label`, `fig nuc`, `fig data`, `fig config`, …; all
text at `\scriptsize`, 8 pt, except `fig panel letter` (10 pt bold) and
`fig panel title` (9 pt bold)); `fig op` draws a sum or product node and
`fig emph` the one box that differs between side-by-side variants. Do not define
local colors or font-size overrides.
Wrap computed coordinates in braces, `({-4-5*(\t-1)}, 0)`, because a parenthesis
inside a coordinate ends it early.

### Template C: data chart

```python
import matplotlib.pyplot as plt

from plot_style import FULL_WIDTH_IN, apply_style, save

apply_style()
fig, ax = plt.subplots(figsize=(FULL_WIDTH_IN, 2.4))
ax.plot(x, y, color="#1F3B5C", label="CapsProm")
ax.set_xlabel(r"Epoch")
ax.set_ylabel(r"MCC")
save(fig, "<stem>")
```

Run in the project environment (WSL venv), which has matplotlib and a LaTeX
installation for `text.usetex`.

## Contingency

| Problem | Response, in order |
|---|---|
| A formula does not fit the figure's text engine | 1. short symbol in the figure, formula in the caption or text; 2. TikZ overlay on the figure PDF (below); 3. migrate the figure to TikZ |
| Text falls below 7 pt | split into panels; move detail to the caption or a table; never scale down |
| Deposit requires PDF/A | post-process the final thesis PDF to PDF/A-2b with Ghostscript (`rungs -dPDFA=2 -dPDFACompatibilityPolicy=1 -sColorConversionStrategy=RGB`) and validate with veraPDF |
| Type 3 fonts in SVG figures are rejected | convert the figure PDF text to outlines (`rungs -dNoOutputFonts`); the source SVG keeps live text |
| Chrome or Edge is unavailable | the tracked PDFs keep the thesis compiling; to regenerate, install Inkscape and convert the SVG |

TikZ overlay for math on an SVG-generated figure:

```latex
\begin{tikzpicture}
\node[anchor=south west, inner sep=0] (img) {\includegraphics[width=\textwidth]{figures/<stem>.pdf}};
\begin{scope}[x={(img.south east)}, y={(img.north west)}]
\node at (0.62, 0.41) {$\dfrac{F_i^{(k)}}{1+w\sum_{\delta}\gamma_{i,\delta}^{(k)}}$};
\end{scope}
\end{tikzpicture}
```

Coordinates are fractions of the figure width and height; the generator leaves
the corresponding area blank.

Open item: whether the UFOP deposit requires PDF/A is unconfirmed; ask SISBIN or
the PPGCC secretariat before the final deposit.

## Migration of Existing Figures

Figures that predate this specification and need changes before they enter
the thesis:

| Figure | Change needed |
|---|---|
| `promoter_dl_pipeline` | removed from chapter 7, where the model construction figure replaces it (it showed stratified folds and the fixed benchmark split, and printed at about 3.5 pt); rebuild on `schematic_svg.py` only if a generic overview is wanted again |
| `dependency_clusters*.py` | replace xkcd mode with Template C if they enter the thesis |

## Quality Check

Before a figure enters the thesis, verify in the compiled PDF that:

- the figure follows the reference rule (text reference first, caption, label);
- no text prints below 7 pt and nothing overlaps;
- labels use the text's notation and the nomenclature terms, in English;
- color roles match the table above and the figure reads in grayscale
  (render it with `pdftoppm -gray -r 110 -png` and look);
- `save()` of `schematic_svg.py` printed no `lint:` line (text below 7 pt,
  more than three light box fills, a dashed stroke that is neither purple nor red);
- `pdffonts` on the figure PDF shows only embedded Latin Modern fonts (LM Roman, LM Mono, Latin Modern Math); a symbol they lack, such as ✗, is drawn, not typed;
- the generator, SVG (if any), and PDF are committed together.
