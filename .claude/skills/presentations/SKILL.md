---
name: presentations
description: Plan, write and build visual presentations of research results - slide decks for a thesis defense or qualification exam, seminars, conference talks, lab and advisor meetings, progress updates - from the storyline and slide titles down to the charts, tables and step builds on each slide, and the questions to rehearse. Use this skill whenever the user asks for slides, a deck, a talk, a presentation, a defense or seminar, "apresentação", "slides", "banca", "defesa", "seminário", "reunião com o orientador", or wants a result, chart or figure turned into something to present, even if they only ask for one slide. Schematic drawings on a slide also follow the technical-figures skill; chart colours and marks also follow the dataviz skill.
---

# Visual presentations

A slide is seen for seconds, from far away, while someone talks. A deck works when the
room knows within the first slide what problem it is looking at, every slide has one job
the audience can name, and each chart shows the one thing the speaker says about it.
This skill turns that into a procedure; most rules come from the *Present with Data*
playbook (`references/sources.md`), adapted to a scientific audience and to this
repository's figure system.

## The project standard comes first

A deck about this project reuses the thesis vocabulary, symbols, colours and numbers;
the audience may have read the thesis, and any mismatch costs credibility.

| Source | What it fixes for a deck |
|---|---|
| `docs/nomenclature.md`, `docs/glossary.md` | words: readable names only, no internal codes (R-nnn, arm codes, run ids) on a slide; codes go to a backup slide if a committee may ask |
| `specs/academic_writing_spec.md` (notation) | symbols; a slide never introduces a symbol the thesis does not use |
| `specs/thesis_figure_spec.md` (Color) | role colours, model colours (Layer 3) and reserved colours (red = test / barrier); the spec's sizes govern the thesis, not slides |
| `docs/thesis/preamble/figure_styles.tex`, `docs/thesis/figures/schematic_svg.py`, `docs/thesis/figures/plot_style.py` | the drawing styles and palette to enlarge for slides (`references/figure-to-slide.md`) |
| versioned result files and the thesis tables | every number on a slide, read from the same files, never retyped from memory |

The chat may be in Portuguese; the deck's language is the one the user asks for (ask if
unclear: a UFOP committee may want Portuguese, a conference English). Keep the thesis
terms' fixed translations when they exist.

## Procedure

Do the steps in order; the first three produce text, not slides.

1. **Audience, context, tone.** Who is in the room (committee, advisor, lab, conference
   session, mixed), how long, what decision or judgement they make at the end, and how
   familiar they are with the method. A scientific room checks axes, uncertainty and
   method; a mixed room needs the outcome before the method. Set tone to the stakes.
   (`references/storyline.md`, Audience)
2. **Storyboard.** Fill the storyboard (`references/storyline.md`): the question, the
   one-sentence key message, the insight hierarchy (primary, supporting, context,
   cut), the arc (hook → conflict → insight → resolution) and what the audience should do
   or conclude. If the key message does not fit in one sentence, stop and ask.
3. **Opening frame.** Choose one framing structure for the first content slide(s)
   (Problem → Question → Goal for a new analysis, Recap → What's new → Today's focus
   for a progress meeting, ...; `references/storyline.md`). The first slide states the
   problem and what to listen for, not background.
4. **Slide list.** Write every slide as one line: its **job** (Point, Context, Proof,
   Risk, Decision, Progress, Impact), its **sentence title** (the claim, not the topic)
   and its **layout** (`references/layouts.md`). A slide whose job you cannot name is
   cut or moved to backup. Show the list to the user before building; when the user
   asked for the finished deck, build it and deliver the list with it (keep both in a
   `storyboard.md` next to the deck).
5. **Visuals.** For each Proof or Impact slide pick the chart or table from the message
   (`references/charts-and-tables.md`), then make the point visible: highlight the
   focal series and grey the rest, label directly, annotate the spike, show the
   baseline or benchmark. Schematics follow technical-figures; redraw thesis figures at
   slide size (`references/figure-to-slide.md`). A result that does not exist yet gets
   its planned chart drawn **empty** (axis, reference line, what each mark will be) under
   a bracketed grey title; never invent values to fill it.
6. **Words.** Titles and on-slide text follow `references/language-and-qa.md`: insight
   first, hard news before the resolution, no hedging pile-ups, no hype, plain terms
   before technical ones. Speaker notes carry what the slide leaves out.
7. **Build.** Default engine: Beamer 16:9 from `templates/deck.tex` (thesis typeface,
   thesis colours, step builds). Charts come from `plot_style.py` at slide size or from
   the dataviz rules; schematics from the thesis generators with slide styles. Keep the
   deck outside `docs/thesis/` (e.g. `docs/talks/<event>/`; spec: slide versions live
   with the talk), build into a scratch directory (`latexmk -outdir=`), and never commit
   generated PDFs or result outputs. Cite thesis sections and tables by the numbers in
   `docs/thesis/main.aux` (tables are numbered through the whole thesis, not per
   chapter), never by guess. Fit rules: `references/figure-to-slide.md`, Slide width.
8. **Check.** Fix every `Overfull` warning in the log that shows on the page. For an
   overview, tile the PDF on a contact sheet (a small LaTeX file with
   `\includepdf[pages=-,nup=3x3,frame]{deck.pdf}` from `pdfpages`, then
   `pdftoppm -r 45`); open single overlay steps at `-r 80` for detail. Look at every
   step, run the checklist below, and send the user the PDF.
9. **Rehearse the questions.** List the likely credibility, priority and scope
   questions for this audience with a short evidence-based answer each, and put the
   detail they need on backup slides (`references/language-and-qa.md`).

## Non-negotiables

- One message per slide, stated in a **sentence title** (5-12 words) a reader could
  repeat; the body proves it.
- The first content slide frames the problem; results never come before the room knows
  the question.
- Every slide has one of the seven jobs; Proof slides show the one or two signals that
  carry belief, never the whole model output.
- Charts: bars start at zero, no dual axes, no 3D or gradients, no smoothed lines, at
  most 2-3 colours plus grey, uncertainty shown where the claim depends on it, the data
  source on or under the chart, the full range unless the cut is stated.
- Text ≥ 18 pt on a 254 mm slide (≥ 11 pt on a 160 mm Beamer frame); lines thick
  enough to survive a projector.
- Numbers match the thesis and result files, rounded to what the argument needs, with
  consistent decimals.
- Colour follows the entity (thesis Layer 3); reserved colours keep their role; never
  colour alone - pair it with a label, marker or position. From the spec's Color
  section: orange is tuned CapsProm (charts) or weight transfer, never an input or a
  highlight; red is the held-out test, a barrier or the TSS; no text in orange; a
  traced element is an ink outline with dotted guides; neutral highlights use
  `figlgray`.
- Nothing appears on a slide that the speaker will not mention.

## Final checklist

- [ ] Opening frame: problem, question in scope, what to listen for.
- [ ] Each slide: job named, sentence title, one message, layout matches the job.
- [ ] The titles alone, read in order, tell the whole argument.
- [ ] Charts: right type for the message, focal element highlighted, direct labels,
      annotated events or outliers, baseline or benchmark shown, honest axes and ranges,
      source and units stated, sorted by what matters.
- [ ] Tables only where exact values or lookup matter; key row highlighted, light rules,
      zebra or heat cells for long or numeric tables.
- [ ] Every symbol and abbreviation on the slide is labelled or said; thesis terms only.
- [ ] Legible at 25 % zoom; grayscale and colour-vision check passed
      (dataviz validator for any new categorical palette).
- [ ] Step builds: one idea per step, earlier steps dimmed, last step complete.
- [ ] Closing slide: the decision, conclusion or next step - not "Thank you" alone.
- [ ] Backup slides answer the rehearsed questions (method details, full tables,
      sensitivity checks, codes for traceability).

## Reference files

| File | Read when |
|---|---|
| `references/storyline.md` | always: audience forces, storyboard, framing structures, slide jobs, deck arcs |
| `references/layouts.md` | choosing a slide layout, slide design, titles |
| `references/charts-and-tables.md` | any slide with data: chart choice, credibility killers, emphasis techniques, small multiples, tables |
| `references/language-and-qa.md` | writing titles, text and notes; rehearsing questions; keeping the room's attention |
| `references/figure-to-slide.md` | putting a thesis schematic or chart on a slide; Beamer step builds |
| `references/sources.md` | where the rules come from, and where this skill departs from them |

## Template

`templates/deck.tex` is a minimal, compiling Beamer 16:9 deck: thesis typeface and
colours, slide-sized styles, a step-build helper, and one frame per layout (framing,
chart centre, chart + text, annotated chart, two-chart comparison, decision, pending
result, backup). `docs/talks/defense/deck.tex` is a complete deck built with this skill.
Copy it next to the talk and build with:

```
latexmk -pdf -cd <talk folder>/deck.tex
```

It inputs `figure_styles.tex` by a path relative to the repository root; adjust the
`\input` path when the deck lives elsewhere.
