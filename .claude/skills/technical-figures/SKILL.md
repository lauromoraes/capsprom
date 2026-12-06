---
name: technical-figures
description: Design and draw publication-quality technical figures for deep learning and research workflows - network architecture diagrams (CNN, residual, attention/Transformer, capsule networks and routing, RNN, encoder-decoder), data and training pipelines, system architectures, flowcharts, cross-validation and experimental protocol diagrams, and slides built from them. Use this skill whenever the user asks for a figure, scheme, schematic, diagram, flowchart, pipeline drawing, architecture drawing, block diagram, overview figure, "esquema", "figura", "diagrama", "fluxograma", or a slide that shows any of these, even if they do not say "publication quality", and before editing any file under docs/thesis/figures/ or a TikZ figure in the thesis. Not for data charts alone (metrics, curves) - those follow the dataviz skill and plot_style.py - though this skill still covers how a chart sits in a multi-panel figure.
---

# Technical figures for deep learning

A technical figure is an argument in pictures: it must say one thing a reader can verify
without the surrounding text, in the conventions that reader already knows. This skill
turns the conventions of IEEE, NeurIPS, ICML, ICLR and CVPR papers, and the empirical
guidelines of Marshall et al. (2025), into a procedure that works with this repository's
own figure system.

## The project standard comes first

This repository already fixes figure geometry, fonts, colours, notation, file layout,
captions and templates. Never restate or override it. **Always read** the spec before
drawing, and the notation files whenever the figure prints a symbol; open the others
when the step needs them:

| Source | What it fixes |
|---|---|
| `specs/thesis_figure_spec.md` | precedence, nomenclature, engines (Templates A/B/C), geometry, 7 pt floor, colour layers and reserved colours, styles by figure type, files, captions, quality check |
| `specs/academic_writing_spec.md` (notation section) and `docs/thesis/notation_audit.md` | **the thesis symbols**, which replace the literature's (e.g. attention is $\mathbf{Q}_{\mathrm{att}}$, $d_{\mathrm{key}}$, $n_{\mathrm{heads}}$; $x$ is a DNA sequence, $h$ the classifier, $L$ the window length) |
| `docs/nomenclature.md`, `docs/glossary.md` | the words a figure may use (e.g. "harmonization", not the code's "canonicalization"; no internal codes in the thesis) |
| `docs/thesis/figures/schematic_svg.py` | Template A helpers: `begin`, `box`, `rect`, `text`, `lines`, `data_flow`, `config_flow`, `weight_flow`, `panel`, `badge`, `folds`, `barrier`, `padlock`, `save`; palette constants |
| `docs/thesis/figures/capsprom_architecture.py` | the reference architecture figure: `mt()` math labels, `vec()` capsule cells, `mbox()`, shapes read from `CapsPromConfig` |
| `docs/thesis/preamble/figure_styles.tex` | Template B TikZ styles (`fig box`, `fig output`, `fig cell`, `fig label`, `fig note`, `fig panel`, `fig data`, `fig config`, `fig test`) |
| `docs/thesis/figures/plot_style.py` | Template C charts |
| `docs/thesis/figures/*.py`, `docs/thesis/chapters/*.tex` | figures that already exist - check them first |

The thesis text fixes notation: a figure never introduces a symbol the text does not use.
When the text does not exist yet, use the notation files above and **list any new symbol
for the user to approve** in your report. Where the literature and the project disagree,
the project wins in this repository; a venue submission follows the venue
(`references/venues.md`). Each reference file ends with its divergences.

## Decision guide: which figure for which message

Start from the sentence the reader should be able to say after looking. Then:

| Message | Figure type | Engine | Read |
|---|---|---|---|
| "The model is these stages, with these tensor shapes" | architecture overview, left to right, shapes under blocks | A (or B if small) | `references/architectures.md` |
| "Inside one block, this is what happens" | block detail, separate from the overview | B for ≤ ~8 nodes per panel with math, else A | the family file below |
| Skip connection, residual, dense block, gating | residual / shortcut detail | B or A | `references/attention-residual.md` |
| Attention, self-attention, multi-head, Transformer layer | attention detail + stacked-layer overview | B or A | `references/attention-residual.md` |
| Capsules, squash, votes, dynamic routing, agreement | capsule layer detail; routing in the caption | A (use `vec()`), B for a single formula | `references/capsules-routing.md` |
| Recurrence, sequence-to-sequence, U-Net-like symmetry | unrolled cells / symmetric encoder-decoder | A or B | `references/architectures.md` |
| "Data goes through these steps and nothing leaks" | pipeline / workflow, stages left to right, barriers visible | A | `references/pipelines-flowcharts.md` |
| Folds, nested CV, held-out test, repeated splits | protocol bar diagram, one row per fold | A (`folds()`) or B | `references/pipelines-flowcharts.md` |
| Inclusion / exclusion counts, decisions | flowchart with counts per box (PRISMA style) | A or B | `references/pipelines-flowcharts.md` |
| A number changes across conditions | a chart, not a schematic | C | dataviz skill + `plot_style.py` |
| The same idea on a slide | redraw for the slide, never reuse the page PDF unchanged | same engine | `references/presentations.md` |

Two strong conventions cut across all types: an **overview and a detail** are two
figures (or two lettered panels), never one crowded drawing; and the **input and the
output of the whole system** appear in an architecture overview, preferably with one
concrete, consistent example (e.g. an 81-nt window and its class score). One engine per
figure (spec, Engines): a heat map next to a TikZ schematic is drawn in TikZ cells or
goes to its own figure.

## Procedure

1. **Message and reader.** Write the one-sentence message and who reads it (thesis
   examiner, venue reviewer, slide audience). Write the caption's first sentence now; if
   you cannot, the figure has no message yet. Check whether an existing figure already
   shows it; if so, propose changing or complementing that one instead of a duplicate
   (a subagent that cannot ask makes the complement and reports the overlap, and any
   error it found in the existing figure).
2. **Scope and notation.** Decide whether the figure shows **this repository's model or
   pipeline** (then it must match the code: layers, normalisation, kernel sizes) or a
   **generic textbook block** (then say so in the caption). If the request does not say
   and the repository has an implementation, draw the repository's and state it. When
   panels mix both (the repository's block beside a variant it lacks), the caption says
   which panel matches the code; keep shapes symbolic in both and give the code's values
   in the caption. Pick every symbol from the notation files and every word from the
   nomenclature; the family reference files propose symbols the notation lacks, which
   still need the user's approval.
3. **Type, engine and size.** Pick from the decision guide. Fix the width (thesis:
   150 mm full, 72 mm half, two side-by-side panels 72 + 6 + 72 mm; venue:
   `references/venues.md`) before drawing, because the 7 pt floor is set at that width.
   Height: at most about 190 mm for a `[tbp]` float, and figure plus caption within the
   237 mm text block (spec, Integration with the Text).
4. **Sketch.** List boxes, arrows and labels as text first: reading direction, what each
   arrow style means (one meaning per style, using only the spec's styles), which panel
   holds what, which values are illustrative. Read the family reference file for that
   type's conventions.
5. **Render.** Start from the closest example in `examples/` or the spec's template; keep
   the helpers and styles unchanged. Dimensions:
   - repository model → computed from its config or code in the generator, with an
     `assert` on known values;
   - generic block, or no code exists → symbolic shapes in thesis notation (C × L),
     declared illustrative in the caption; never invented numbers.
   Write outputs outside `docs/thesis/figures/` until the user accepts the figure, and do
   not edit existing figures unless asked. Practicalities are in "Rendering" below.
6. **Check.** Render a PNG (`pdftoppm -r 200 -png -singlefile`; for slides drop
   `-singlefile` and look at every build step), look at it, run the checklist and
   `references/common-errors.md`, fix, render again. Show the rendered figure to the
   user (a subagent returns the PNG path and the open questions instead).

## Rendering

- **Write sources with the Write/Edit tools**, not shell heredocs or Python string
  literals: in this environment both can turn `\\`, `\t`, `\n` into other characters and
  silently break LaTeX.
- **Template A**: Windows Python, standard library only; Chrome or Edge prints the PDF.
  `python` is not on PATH on the workstation; use
  `C:/Users/lauro/AppData/Local/Programs/Python/Python314/python.exe`. A generator kept
  outside the repository finds the repository with
  `git -C <its folder or a given path> rev-parse --show-toplevel` or takes it as an
  argument; never a hard-coded drive path in a file meant to be committed. Configs are
  YAML and this Python has no PyYAML: read flat keys with a small regex and an `assert`,
  or run the generator in the WSL venv.
  Pass `save()` an **absolute** directory (a relative one breaks the browser step). Set
  `sys.dont_write_bytecode = True` before importing `schematic_svg` from another folder.
  `panel()` defaults to `width=588`; pass the width your layout uses. There is no
  multi-line box head and no overflow warning: about 4.7 units per character at
  `BODY` (10.5) is a fair estimate; break long heads by hand and check the render. The
  PDF fonts are Type 3, which the spec accepts; its Contingency section covers rejection.
- **Template B, where it lives**: in the thesis, a TikZ figure lives in the chapter
  source (spec Template B). While drafting, keep it in a standalone file outside the
  repository; once accepted, its `tikzpicture` moves into the chapter's float.
- **Template B outside a chapter**: a standalone file with
  `\documentclass[12pt,border=0pt]{standalone}` (12 pt makes `\scriptsize` 8 pt, as in
  the thesis; a border makes the PDF wider than its nominal width), the packages and
  TikZ libraries of `docs/thesis/preamble/packages.tex` that TikZ needs, and
  `\input` of `figure_styles.tex` by a path valid from where `latexmk` runs (the example
  uses `latexmk -cd` and a relative path; a draft outside the repository uses the
  absolute path of the checkout).
- **TikZ pitfalls**: `grid` with `step=` snaps to the origin (shift it to align cells);
  strokes on the outer edge widen a standalone PDF beyond its nominal width (end with
  `\pgfresetboundingbox` and an explicit `\path` of the intended size); `\def` inside a
  `scope` is local; a parenthesis inside a coordinate ends it (wrap in braces).
- **Panels in TikZ**: `fig panel` for the background, the letter as a node in
  `\footnotesize\bfseries` with `text=fignavy`, the title beside it in
  `\scriptsize\bfseries`. A single-panel figure has no letter.
- Fixed-width boxes (`text width=…`) with manual line breaks keep side-by-side variants
  identical; check for a single word alone on a line.
- Inline options built only from existing colours are allowed for what the styles
  lack: operator nodes (`circle, draw=figink, fill=white, inner sep=0pt,
  minimum size=4mm, font=\scriptsize` with `$+$` or `$\times$`), and one emphasis for
  the box that differs between variants (`line width=1pt, draw=figink`), explained in
  the caption.
- Sizes: panel letter `\footnotesize\bfseries` (10 pt), panel title
  `\scriptsize\bfseries` (8 pt) in TikZ until the spec says how to reach its 9 pt.
  Math subscripts at `\scriptsize` print at 6 pt; whether the spec's "including
  subscripts' base text" allows that is an open point of the spec. Until it is decided:
  keep every base symbol at ≥ 7 pt, avoid second-level scripts (≈ 5 pt), and list the
  6 pt subscripts in your report.
- `pdffonts` must show every font embedded.

## Final checklist

- [ ] The message sentence is visible: a reader who sees only the figure and caption can say it.
- [ ] Architecture overviews show the system's input and output, with one example used consistently.
- [ ] Every symbol, abbreviation and colour is explained once (caption or direct label) and comes from the thesis notation.
- [ ] One arrow style per meaning, only the spec's styles; arrows never cross labels.
- [ ] Colour encodes a role, reserved colours keep their role, and the figure reads in grayscale.
- [ ] No text below 7 pt at the final width (or below the venue minimum); nothing rescaled after layout.
- [ ] Flat 2D blocks, one reading direction per panel, no 3D, no decoration.
- [ ] Shapes where the reader needs them: computed from code, or symbolic and declared illustrative.
- [ ] Labels use nomenclature terms; no internal codes, hashes, run ids or file names in thesis figures.
- [ ] Panels lettered A, B, C in reading order and described by letter in the caption.
- [ ] Borrowed designs are original drawings and the caption cites the source (key from `docs/thesis/references.bib`; if missing, say so - never invent a key).
- [ ] Fonts embedded, vector output; when it enters the thesis, files as in the spec's Files section.
- [ ] For a slide: one message, slide-sized type, built in steps (`references/presentations.md`).

## Reference files

`references/common-errors.md` applies to every figure. Read the others only when the
figure needs them:

| File | Read when |
|---|---|
| `references/architectures.md` | CNN overviews, layer stacks, RNN / seq2seq, encoder-decoder, shape annotation |
| `references/capsules-routing.md` | capsule layers, squash, votes, routing, capsule decoders |
| `references/attention-residual.md` | residual / shortcut / dense blocks, attention, multi-head, Transformer layers, SE gating |
| `references/pipelines-flowcharts.md` | data and training pipelines, system diagrams, CV and protocol diagrams, decision flowcharts |
| `references/venues.md` | sizing and format rules for IEEE, NeurIPS, ICML, ICLR, CVPR and the thesis |
| `references/presentations.md` | turning a paper figure into slides (Beamer sizes, step builds) |
| `references/common-errors.md` | what goes wrong, each with its fix |
| `references/sources.md` | the papers, guides and exemplar figures behind every rule here |

## Examples

Minimal, runnable, no new dependencies; each writes where you tell it, never into
`docs/thesis/figures/`.

| File | Engine | Shows |
|---|---|---|
| `examples/svg_conv_capsule_overview.py` | A | architecture overview: input example, shapes computed from `CapsPromConfig` under the blocks, capsule cells, length bars, a training-only dashed decoder |
| `examples/tikz_kfold_protocol.tex` | B | k-fold protocol: one row per fold, one accent for the held-out part, a separate test path |

```
python .claude/skills/technical-figures/examples/svg_conv_capsule_overview.py <absolute outdir>
latexmk -pdf -cd -outdir=<absolute outdir> .claude/skills/technical-figures/examples/tikz_kfold_protocol.tex
```
