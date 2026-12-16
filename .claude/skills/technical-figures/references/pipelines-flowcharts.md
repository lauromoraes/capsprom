# Pipelines, systems, protocols and flowcharts

Read this for a data or training pipeline, an ML system diagram, a cross-validation or
experimental protocol, or a decision / inclusion flowchart.

## Contents
1. Workflows and pipelines
2. System architecture
3. Cross-validation and experimental protocols
4. Decision and inclusion flowcharts
5. In this repository
6. Divergences

## 1. Workflows and pipelines

Amershi et al. (2019) Fig 1, Sculley et al. (2015) Fig 1, Faster R-CNN Fig 2:

- **Linear stages left to right**, one box per stage with a short verb-noun name
  ("Data collection", "Model training").
- **Feedback loops outside the main line**: arcs above or below the row, never crossing
  the stage boxes (Amershi's feedback arrows).
- **Stage categories by colour**, explained in the caption (Amershi: data-oriented vs
  model-oriented stages). One categorical colour per category, still with a label.
- **Size can be the message**: Sculley's small "ML code" box among large infrastructure
  boxes says "the model is a small part". Use area only when it means something, and
  say so.
- Inputs and outputs of each stage as data artefacts (files, tables) between boxes when
  the reader must know what flows; otherwise arrows suffice.
- Number the stages (circled numbers) when the text walks through them.

## 2. System architecture

- Components as boxes, interfaces as labelled arrows; one arrow style per kind of flow
  (data, configuration, control).
- Group components by machine or trust boundary with a panel fill and a title, not
  with colour alone.
- No UML/SysML symbols: none of the 40 diagrams in the structuralist study used them,
  and ML readers do not expect them.

## 3. Cross-validation and experimental protocols

Raschka (2018) Figs 12, 13, 16, 22; Varoquaux et al. (2017/2018) Fig A2:

- **Data as a horizontal bar** split into segments; **one row per fold**.
- **One accent colour for the held-out part** (validation or test), everything else
  neutral. The accent must survive grayscale: use fill + outline or hatch.
- **Outer vs inner loops** with brackets at the side, labelled ("outer: model
  assessment", "inner: model selection").
- **Aggregation arrow** from the per-fold results to the summary formula (mean ± sd,
  or the statistic used).
- **Numbered circled steps** that the caption follows.
- The test set is visibly separate and touched once: a barrier or lock, not just a
  colour.
- Repeated CV (5×2, repeated k-fold): show one repetition fully and "× R" for the rest.

## 4. Decision and inclusion flowcharts

PRISMA 2020 Fig 1 (PLOS Medicine copy), Raschka Fig 23:

- **Phases top to bottom** with phase labels in a column at the left (Identification,
  Screening, Included).
- **Main column** of boxes carrying counts ("n = 1 234"); **exclusion boxes to the
  right**, each with its count and reason.
- Optional or alternative paths in gray boxes.
- Decision trees for method choice: left-to-right tree, colour per outcome category,
  with the leaf labels as the message.
- **No diamond decision symbols** were seen in any of the sources consulted; a decision
  is a box whose outgoing arrows are labelled with the condition. Prefer that.
- Counts must add up; check them in the generator with an assert.

## 5. In this repository

- Dense multi-panel protocols and pipelines are Template A (`schematic_svg.py`): use
  `panel()` for lettered panels, `box()` for stages, `data_flow` (navy solid) for data,
  `config_flow` (purple dashed) for configuration, `weight_flow` (hollow orange) for
  weight transfer, `barrier()` + `padlock()` for leakage barriers and the locked test
  set, `folds()` for the five inner folds, `badge()` for numbered steps.
- Small single-path flowcharts are Template B with `fig box`, `fig data`, `fig config`,
  `fig test` (red densely dashed = test-set path).
- Existing references to imitate: `transfer_protocol_flow.py`,
  `dataset_construction_flow.py`, `model_construction_flow.py` in
  `docs/thesis/figures/`.
- The project data pipeline, in thesis terms: acquisition → **harmonization** (the
  code and file names say "canonicalization") → coordinate mapping → **grouped build**
  (cropping, collision, deduplication and ACGT-only filters, then homology grouping,
  then the group-safe split and inner folds; `specs/homology_grouping_protocol.md`, §2)
  → **reconstruction** of GC-matched genomic negatives that inherit their positive's
  partition (`specs/negative_control_protocol_v2.md`) → independent audits, plus the
  **cross-dataset exclusion** for transfer (`specs/cross_dataset_neighbor_exclusion_v2.md`).
  This list is a pointer, not the source: read the specs and scripts, and cite where
  each stage came from.
- `docs/thesis/figures/dataset_construction_flow.py` already draws much of this
  pipeline; complement or change it rather than duplicate it.
- Artefacts between stages are described in plain words in thesis figures ("verified
  files and manifest"); file names belong only in the appendices (nomenclature).
- Leakage controls: `barrier()` or `padlock()` in red (the spec's role for the test set
  and barriers) beside a short statement of the guarantee ("0 edges across test and
  training") in ink, since the spec keeps text in ink, gray or muted. Stage numbers stay
  in ink `badge()`s.
- More than about five stages, each with an output and a control, do not fit left to
  right at 150 mm above 7 pt. Use a matrix read top to bottom: one row per stage,
  columns "Stage", "Produces", "Leakage control" (the spec allows top to bottom for
  flowcharts).
- Counts and fold numbers come from manifests or configs, read by the generator. The
  manifests live under `data/`, which may be absent on the workstation, and the Windows
  Python has no PyYAML (the WSL venv has it): if the numbers cannot be read, leave them
  out and say so; never type them.

## 6. Divergences

| Literature | Project rule |
|---|---|
| Colour per stage category, explained in a legend | colour only for a role (spec layer 2/3), direct labels or caption keys |
| Top-to-bottom flowcharts (PRISMA) | top to bottom is allowed for flowcharts by the spec ("left to right or top to bottom") |
| Generic "build" box | the grouped build broken down when leakage is the message |
| Folds numbered from 1 in most tutorials | folds numbered from 0 as in the specs (`folds()` does it) |
