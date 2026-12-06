# Charts and tables on slides

Colours, marks and palette validation follow the dataviz skill; thesis charts use
`docs/thesis/figures/plot_style.py` (model colours, sequential and diverging maps). This
file covers choosing the form and making the slide's point visible.

## Choosing the form

Start from the comparison the title states.

| Message | Form | Notes |
|---|---|---|
| rank or compare categories | horizontal bar (long names) or column (few, short names) | sorted by value unless the order is natural |
| total and its composition | stacked bar | few segments, one clearly larger |
| change over time or epochs | line | raw line, no smoothing |
| composition over time | stacked area | few components |
| before vs after, two conditions per item | slope chart or dumbbell | ranks items by change, not level |
| only the difference matters | variance bars from zero, colour = direction | drop the levels |
| levels and the change both matter | dumbbell | both values visible, the connector is the focus |
| gap to a benchmark (plan, chance, baseline model) | bars of the deviation from the benchmark, or the gap shaded | the benchmark becomes the axis, not a faint reference line |
| distribution, spread, outliers | histogram (shape), box plot (median and quartiles), beeswarm or strip (every point, few points) | never a bar of means alone: two groups with the same mean can differ completely |
| per-fold or per-seed results | strip or box per model, points visible | the spread is the evidence |
| relationship between two measures | scatter; bubble for a third | fit line or LOESS, not smoothed series |
| flow between states (records kept and excluded, class transitions) | Sankey or a flowchart with counts | "where did it go" questions |
| parts of a whole | pie or donut only for ≤ 4 parts with one dominant; treemap for many or nested | otherwise bars |
| many comparisons with the same structure | small multiples | see below |
| exact values, lookup, several dimensions | table | see Tables |

## Credibility killers

A single visible error makes the audience doubt everything else.

| Error | Fix |
|---|---|
| bright colours, gradients, 3D | 2-3 colours plus grey, flat marks |
| truncated bar axis | bars start at zero; a line may be cropped only with the break marked |
| cherry-picked range or categories | full range; any filter stated on the slide with its reason |
| bad histogram bins | start near √n bins, adjust to what shows the real shape, keep the same bins across compared panels |
| missing labels, units, source, legend | axis titles with units, source line, direct labels |
| dual axis | two panels or an index to a common base |
| smoothed lines | raw values; trend via a fitted line on a scatter |
| inconsistent decimals | one precision per quantity |
| arbitrary order | sort by value, time or a natural sequence |

## Making the point visible

Apply only what the title needs; each technique is a sentence the chart says.

1. **Direct labels** instead of a legend: names at the line ends or on the bars.
2. **Highlight and grey out**: the focal series or bar in its colour, the rest in light
   grey; context stays, volume drops.
3. **Annotations**: a short note on the spike, the drop or the surprising point, where
   the eye already is. Build them in steps when there are several.
4. **Anchors**: a shaded band for a period, a line for a target or chance level, a dot
   on the peak. Subtle, never decorative.
5. **Context for every number**: previous value, baseline model, chance level, spread
   across folds.
6. **Split at the event**: a vertical dashed line at the change (new dataset version,
   protocol fix) and the segment after it in a second shade. Only when the link is
   established; otherwise annotate without recolouring, since colour implies cause.
7. **Spotlight the outlier**: one point in colour with a label, the cloud in grey; use
   when the exception is the story; never a coloured dot without a label.
8. **Show who leads**: on overlapping lines, colour only the segments where each series
   is ahead, keep values visible.
9. **Show the difference**: when only the change matters, plot the change.
10. **Show the distribution**: when means hide bimodal or skewed data.

## Small multiples

Use them when one chart would hold several comparisons: tangled lines, many
categories, one event affecting several metrics, or a story told in steps.

- Same axes, scales and size in every panel; only the focal data changes.
- In each panel, all series in faint grey with the panel's focal series in colour.
- A short headline per panel naming its takeaway turns the grid into a narrative.
- For a sequence, read left to right, top to bottom: scene, surprise, cause,
  conclusion, each panel keeping the previous context and adding one layer.
- Skip them when one chart already carries the point.

## Tables

Use a table when exact values drive the decision, people will look up their own row,
or the comparison runs across rows and columns.

- Highlight the row or column the slide is about with a soft fill.
- Light horizontal rules only (booktabs style), no vertical lines, generous spacing.
- Zebra shading for long tables; heat-cell shading (sequential, light to dark) for a
  numeric column where highs and lows matter, digits always legible.
- Sort by what the decision needs: alphabetical for lookup, time for trends, metric
  for outliers.
- In-cell bars or sparklines next to the number, never instead of it.
- On a slide, keep it to what fits at ≥ 18 pt equivalent; the full table goes to backup.
