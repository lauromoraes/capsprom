# Common errors and their fixes

Check every figure against this list before showing it. The letter in brackets is the
Marshall et al. (2025) guideline the error breaks (A-L, see `sources.md`).

| # | Error | Why it hurts | Fix |
|---|---|---|---|
| 1 | No message: the figure "shows the model" | reader does not know what to look at | write the caption's first sentence first; remove what does not serve it |
| 2 | Overview and detail in one drawing | small text, lost reading order | two figures or two lettered panels at different scales |
| 3 | Input or output of the system missing [D] | reader cannot tell what goes in and out | draw both ends, ideally with one concrete example [E] |
| 4 | Several inconsistent examples [E] | reader tries to reconcile them | one example, used end to end |
| 5 | Unexplained symbol, abbreviation or colour [L] | the most frequent frustration in the interviews (9 of 12) | label directly or explain once in the caption |
| 6 | Several arrow styles with no stated meaning, or one style with two meanings [B] | flow becomes ambiguous | one meaning per style, keyed once; data flow is the plain solid arrow |
| 7 | Colour for decoration [H] | readers search for a meaning that is not there | colour only for a role; otherwise neutral |
| 8 | Colour as the only cue | fails in grayscale and for colour-blind readers | add line style, outline weight, pattern or a label |
| 9 | Text below 7 pt (thesis) or below the venue minimum | illegible in print | split panels, move detail to caption or table; never scale the figure down |
| 10 | Figure scaled with `width=` or `scale` after layout | font size no longer known | lay out at the final width; `\includegraphics` at the native width; no `scale`/`transform shape` in TikZ |
| 11 | 3D slabs or perspective | dimensions unreadable, depth ambiguous | flat blocks, shapes written under them |
| 12 | No dimensions [C, K] | reader cannot check the model | tensor shapes under blocks, read from code |
| 13 | Dimensions typed by hand | drift from the code | compute from the config in the generator, assert known values |
| 14 | Circles for every neuron or vector element in large layers | misleads about size | a box with the count, or a few cells plus an ellipsis and N |
| 15 | Capsules drawn as scalars or circles | hides that they are vectors | columns of cells, ℝ^d, ‖·‖ |
| 16 | Residual merge implied by two arrows touching a box | order of operations unclear | explicit ⊕ or "Add & Norm" node; label the input, the branch and the sum (thesis: **H**, 𝓡(**H**), 𝓡(**H**)+**H**) |
| 17 | Addition and concatenation drawn the same | different operations look equal | ⊕ for addition, "Concat" box for concatenation |
| 18 | Attention without Q, K, V or without saying self vs cross | the core distinction is invisible | three labelled inputs; source of each visible |
| 19 | Routing drawn as a tangle of loops | unreadable | name the procedure and r on the arrow; algorithm in the caption |
| 20 | Arrows crossing labels or boxes | visual noise, misreading | orthogonal routing, feedback loops outside the main row |
| 21 | Legend for 2-3 items | eye travels back and forth | direct labels; legend only for many repeated types |
| 22 | Internal codes, hashes or run ids in a thesis figure | meaningless to the examiner | nomenclature names; codes only in the traceability appendix |
| 23 | Mixed terms between figure, caption and text | reader thinks they are different things | same term, same notation, everywhere |
| 24 | Test set not visibly isolated in a protocol | leakage cannot be checked | barrier/lock and a distinct path style for the test path |
| 25 | Illustrative values not declared | reader takes them as results | mark "illustrative" in the panel and the caption |
| 26 | Third-party figure copied or traced | copyright, and it may not fit the text's terms | original drawing in the project style; cite the source in the caption |
| 27 | Non-embedded fonts; Type 3 fonts in a venue submission | rejected by venues and PDF/A | `pdffonts` check; Template A PDFs are Type 3, which the thesis spec accepts, and its Contingency converts them to outlines if a deposit rejects them |
| 28 | Rendered figure never looked at | overlaps and clipped text survive | render, open at print size, check, fix, render again |
| 29 | Literature symbols copied (Q, K, V, h, x, F) | clash with the thesis notation | symbols from `specs/academic_writing_spec.md` (attention and residual symbols in `attention-residual.md` §6); any other new one listed for approval |
| 30 | Dashed line for a new meaning (projection, mask, optional step) | breaks one meaning per style | a labelled box on a solid arrow |
| 31 | Exact numbers on a generic block | look like the model's real values | symbolic shapes, declared illustrative |
