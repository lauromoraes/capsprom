# Venue constraints: IEEE, NeurIPS, ICML, ICLR, CVPR and the thesis

Read this when sizing a figure for a target. Rules change per year: check the current
author kit before submission; the values below were read in December 2026 from the
sources listed in `sources.md`.

## Contents
1. Thesis (this repository)
2. IEEE
3. NeurIPS, ICML, ICLR
4. CVPR
5. Cross-venue rules
6. Moving a figure between targets

## 1. Thesis (this repository)

Fixed by `specs/thesis_figure_spec.md`; summary only, the spec prevails:

- Width 150 mm (full) or 72 mm (half); text block height 237 mm; never rescale.
- Latin Modern; nothing below 7 pt printed; box heads 8 pt bold; panel letters 10 pt bold.
- In Template A, 640 SVG units = 150 mm, so 10.5 units = 7 pt (`BODY`).
- Caption below the figure, in a `<stem>.tex` float file; `\ContinuedFloat` for long
  captions; "Figure~\ref{…}" in the text.
- Embedded fonts (`pdffonts`), vector PDF.

## 2. IEEE

IEEE Author Center graphics guidelines; IEEE Computer Society Transactions art guide;
`IEEEtran.cls` (TeX Live 2026):

| Item | Value |
|---|---|
| Widths | 1 column 88.9 mm (3.5 in; CS: max 3.39 in); 2 columns 182 mm (7.16 in; CS: 6.9 in) |
| Max size | 182 × 220 mm (CS: height 8 in) |
| `IEEEtran` geometry | `\textwidth` 43 pc, columns 21 pc, `\columnsep` 1 pc |
| Text in figures | about 9-10 pt at final size (Author Center); CS art guide: Helvetica 8 pt for labels and multi-part letters |
| Fonts | Helvetica, Times, Arial, Cambria, Symbol; embedded or outlined |
| Lines | ≥ 1 pt; grays > 30 % (CS art guide) |
| Formats | PS, EPS, PDF, PNG, TIFF; no GIF, BMP, VSD; raster > 300 dpi, line art > 600 dpi |
| Colour | many journals print in grayscale; check a grayscale printout; colour plus line style or shape; label lines directly |
| Captions | "Fig. 1." (IEEEtran; compsoc conference mode prints "Figure"); caption **below** the figure, table caption **above** ("TABLE I") |
| Multi-part | one file per figure, parts lettered (a), (b) in the figure; avoid `subfigure` captions in IEEEtran |

## 3. NeurIPS, ICML, ICLR

| Item | NeurIPS 2025 | ICML 2024/25 | ICLR (2027 template) |
|---|---|---|---|
| Layout | 1 column, text width 5.5 in | 2 columns, 6.75 in total, 0.25 in gap (column ≈ 3.25 in) | 1 column, 5.5 in |
| Caption | below figure, lower case after first word | below figure, 9 pt; no title inside the figure | below figure; table title above |
| Fonts | Type 1 or embedded TrueType only | embedded | embedded |
| Colour | legible in black-and-white or colour | colour-blind accessible; no text on gray backgrounds | makes sense in black-and-white |
| Lines | - | ≥ 0.5 pt | - |
| Other | width as a fraction of `\linewidth` | label all components; vector EPS/PDF for plots | PDF figures |

## 4. CVPR

CVPR author kit: text 6 7/8 in, columns 3 1/4 in with a 5/16 in gap; captions 9 pt;
callouts Helvetica 9 pt recommended; figure caption below, table caption above; figures
must be resolvable in print and must not rely on colour alone (red-green).

## 5. Cross-venue rules

Seen in every source above, so treat them as universal:

- Caption below the figure; table caption above.
- Vector output with embedded fonts.
- Legible in grayscale; colour never the only cue.
- Text size set for the **final printed width**, not for the screen.

## 6. Moving a figure between targets

- **Redraw, never shrink.** A 150 mm thesis figure shrunk to 88.9 mm prints its 7 pt text
  at about 4 pt. Re-lay out for the new width.
- **Font**: the thesis uses Latin Modern; IEEE prefers Helvetica/Times and venues accept
  any embedded font, but a submission should match the paper's body or the venue
  callout font. Change the font family in one place (the `TEXT` constant or the TikZ
  `font`), not per label.
- **Size**: venue minima (IEEE 8-10 pt, CVPR 9 pt) are above the thesis floor of 7 pt;
  a figure that passes the thesis check may fail a venue check.
- **Caption style**: "Fig. 1." for IEEE, "Figure 1:" for the ML conferences, "Figure 1"
  for the thesis; the class file does it, never type it.
- **Internal codes**: never in a submission either.
