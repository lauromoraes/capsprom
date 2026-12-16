# From paper figure to slide

Read this when a figure goes on a slide (defense, seminar, conference talk). A paper
figure is read at the reader's pace, with the caption; a slide is seen for seconds, from
far away, while someone talks. Redraw for the slide; do not paste the thesis PDF.
The drawing itself still follows the technical-figures skill; `templates/deck.tex`
already contains the slide styles and step-build helpers below.

## What changes

| Aspect | Paper / thesis | Slide |
|---|---|---|
| Messages | one per figure, details allowed | **one per slide**; the slide title states it as a sentence |
| Density | overview + detail as panels | one panel per slide; the overview first, the detail on the next slide |
| Text size | 7-10 pt at print size | **≥ 18 pt** on a 254 mm-wide slide (PowerPoint 16:9), which is **≥ 11 pt** on a Beamer 16:9 frame (`aspectratio=169`, 160 × 90 mm, about 140 mm usable); never `\scriptsize` |
| Caption | carries notation and panel descriptions | gone; the speaker says it, so every symbol on the slide is labelled directly or removed |
| Labels | full terms from the nomenclature | short forms of the same terms; no new abbreviations |
| Lines | 0.6-1.2 pt | 2-3 pt on a 254 mm slide, about 1.2-1.8 pt on a Beamer 160 mm frame (projectors wash out thin gray lines) |
| Colour | role colours, grayscale-safe | same role colours (the audience may know the thesis), more contrast; check on a projector or at reduced brightness |
| Build | static | **step-by-step build**: reveal stages in reading order, one idea per step; dim (do not hide) what was already explained |
| Numbers | full precision | rounded to what the argument needs |
| Equations | in the figure or caption | one key equation at most, large; the rest goes to backup slides |

## In this repository

- The thesis spec governs the thesis only. A slide file may enlarge the thesis styles in
  one place, at its top, with `.append style` (e.g. `fig box/.append style={font=\normalsize, line width=1pt}`),
  keeping every colour from `figure_styles.tex`.
- Use `\usefonttheme{serif}` and `\usefonttheme{professionalfonts}` (with `lmodern`) so
  the slides keep the thesis typeface and math.
- Keep slide sources apart from the thesis figure files (e.g. next to the talk), and the
  same symbols and terms as the thesis.

## Slide width

A Beamer 16:9 frame leaves about **140 mm** of text width and about 65 mm of height
under a one-line title (a two-line title takes about 10 mm more).

- Boxes in a row: n × (text width + 2 inner sep) + (n − 1) × node distance ≤ 140 mm.
  At 11 pt, the longest word sets the minimum box width: "partitioning",
  "Harmonization" need about 24 mm, so five boxes in a row is the limit.
- Grey notes under boxes use `align=flush center` (the template sets it); `center`
  hyphenates words such as "CapsProm" in narrow boxes.
- Labels to the left of a bar chart extend into the margin; leave room in the column
  split (about 0.62 / 0.36 for a chart and a text column).
- A note drawn over a reference line needs `fill` with the background colour.
- Ordinary TikZ pitfalls (braces around computed coordinates, no `\ifdim` inside an
  option, the `decorations.pathreplacing` library for braces) are as in
  technical-figures.

## Step builds in Beamer/TikZ

Rule: at step *n*, elements of steps < n are dimmed, step *n* is at full strength, later
steps are hidden; the **last step shows everything at full strength**, so it equals the
complete figure.

Tested with `\documentclass[aspectratio=169]{beamer}`, `lmodern` and
`figure_styles.tex`:

```latex
\tikzset{
  invisible/.style={opacity=0},
  visible on/.style={alt={#1{}{invisible}}},        % hidden outside the overlay range
  dim on/.style={alt={#1{opacity=0.3}{}}},          % dimmed inside the overlay range
  alt/.code args={<#1>#2#3}{\alt<#1>{\pgfkeysalso{#2}}{\pgfkeysalso{#3}}},
  fig box/.append style={font=\normalsize, line width=1pt},   % slide sizes, same colours
  fig label/.append style={font=\normalsize},  fig note/.append style={font=\normalsize},
  fig cell/.append style={font=\normalsize},   fig nuc/.append style={font=\normalsize},
  fig data/.append style={line width=1.6pt},   fig config/.append style={line width=1.6pt},
  fig test/.append style={line width=1.6pt},
}
% step 2 appears at 2, is dimmed at 3, and is at full strength again at 4 (the last step)
\node[fig box, right=of a, visible on=<2->, dim on=<3>] (b) {Harmonization};
\draw[fig data, visible on=<2->, dim on=<3>] (a) -- (b);
```

Enlarge every style the slide uses, or its labels stay at `\scriptsize`. Beamer's
default 11 pt class makes `\normalsize` exactly the 11 pt floor, so subscripts print
below it; keep subscripted labels few and large. Elements revealed together share one
step. Keep only the tensor shapes the slide's message mentions; the rest stay in the
thesis figure.

`opacity` on overlapping shapes shows what lies beneath: draw an opaque white copy of
the shape first, or redraw the earlier part in `figmuted` with `\only<n>` instead.

## Procedure

1. Write the slide title as the message ("Capsules keep the orientation that pooling
   discards"), not as a topic ("Architecture").
2. Take the paper figure's sketch, keep only what that message needs, and split the
   rest into following slides.
3. Plan the build: list the steps (e.g. input → convolution → capsules → output), each
   step adding one group of elements. The final step equals the complete slide figure.
4. Render each build step as its own file from the same generator, with a parameter
   for the step, so the geometry is identical across steps (Template A: one SVG per
   step; Beamer/TikZ: `\only<n>` / `\visible<n>` or `\uncover<n>` on the same picture).
5. Check from 3 m (or at 25 % zoom): every label legible, the message findable in 3 s.

## Common slide errors

| Error | Fix |
|---|---|
| Thesis PDF pasted on the slide, 7 pt text at projection | redraw at slide size; split into several slides |
| Topic title ("Methods") | sentence title with the claim |
| Everything appears at once | build in steps; dim earlier parts |
| Legend on the side, audience looks back and forth | direct labels |
| Red/green held-out vs training | one accent plus a pattern or outline |
| Numbers that differ from the thesis | read them from the same result files |
