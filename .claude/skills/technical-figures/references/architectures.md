# Network architecture figures (CNN, RNN, encoder-decoder)

Read this for an architecture overview or a layer stack. Residual, attention and
capsule details have their own files. Exemplars are cited by short name; full
references are in `sources.md`.

## Contents
1. Overview vs detail
2. Convolutional networks
3. Recurrent networks and sequence-to-sequence
4. Encoder-decoder and U-Net-like symmetry
5. Annotating shapes and hyperparameters
6. In this repository
7. Divergences from the literature

## 1. Overview vs detail

The dominant pattern in top-cited papers is two levels: an **overview** of the whole
model in one row of blocks, and a **separate detail figure** for the one block that is
new (ResNet Fig 2 vs Fig 3; Transformer Fig 1 vs Fig 2; SE-Net Fig 1 vs Figs 2-3;
DeepCaps Fig 1 vs Fig 2). Marshall et al. (2025) found that 8 of 12 interviewed
researchers explicitly want this overview + detail split. Never squeeze both into one
drawing: give them separate figures or lettered panels at different scales.

The overview shows the **input and output of the whole system** (Marshall guideline D)
and, ideally, one concrete example (guideline E): a real input sequence or image at the
left, the prediction at the right. In the 119 ACL diagrams they studied, only 54 %
showed an input example; this is an easy way to stand out.

## 2. Convolutional networks

Observed in ResNet, GoogLeNet, DenseNet, SE-Net, Faster R-CNN:

- **Grammar.** One labelled box per layer or stage, arrows between them. Two families
  exist: flat labelled boxes (ResNet, GoogLeNet, SE-Net detail) and 3D slabs whose depth
  shows channels (AlexNet-style, Faster R-CNN overview). Flat is more precise and is the
  project rule.
- **Direction.** Deep stacks run top to bottom (ResNet Fig 3, GoogLeNet Fig 3, vertical
  because of the page); overviews of a handful of stages run left to right.
- **Labels inside the box.** Operation and its key hyperparameters: "3×3 conv, 64",
  "pool, /2", "fc 1000". Stride or downsampling marked on the box ("/2").
- **Repetition.** A repeated stage is drawn once with "×N" or a bracket, not N times.
- **Colour.** Many papers colour by layer type (conv, pool, fc). Acceptable only as
  meaningful colour (Marshall H) and never as the only cue: the label still names the
  operation.
- **Branches.** Parallel paths (Inception) are drawn side by side and merged into an
  explicit "Filter concatenation" / "Concat" box.

## 3. Recurrent networks and sequence-to-sequence

Observed in LSTM: A Search Space Odyssey Fig 1, seq2seq Fig 1, Bahdanau Fig 1:

- **Unrolled** left to right, one copy of the shared cell per time step; the copies are
  visibly identical so the reader sees weight sharing.
- **Tokens at the ends**, including the special ones (`<EOS>`), drawn as text, not
  boxes.
- A **cell detail** is a separate figure: gates as small circles or boxes, the cell
  state as a horizontal line, a small legend for connection types (recurrent,
  peephole, gated). The cell detail is one of the few places a legend beats direct
  labels, because the same arrow types repeat many times.
- Bidirectional encoders: two rows of cells, arrows in opposite directions, outputs
  joined by an explicit concatenation.

## 4. Encoder-decoder and U-Net-like symmetry

Observed in U-Net Fig 1, SegNet Fig 2, seq2seq, Transformer Fig 1:

- **Symmetric layout**: encoder on the left descending, decoder on the right ascending
  (U-Net's "U"), or encoder and decoder as two columns (Transformer).
- **Skip connections are horizontal** arrows across the symmetry axis, in a different
  colour or style, labelled once ("copy and crop", "pooling indices").
- Input and output examples at the two ends (an image and its segmentation map).
- U-Net keys its arrow colours in a small legend because there are five operation
  types; with two or three types prefer direct labels.

## 5. Annotating shapes and hyperparameters

- 52.5 % of the 40 diagrams in the structuralist study gave no dimensionality at all;
  precision is a guideline (Marshall C, K: be specific) and readers want it.
- Put the **shape under the block** (project rule) or on the edge between blocks
  (Transformer, U-Net put channel counts on the slab). Pick one place per figure.
- Write shapes in the order the code uses and say it once ("channels × positions").
- Show hyperparameters that change the reader's understanding (kernel, stride, number
  of filters); leave the rest to the text or a table.
- Do not draw circles for individual neurons in a layer of hundreds: it misleads about
  size (Marshall et al. 2021b). Use a box with the count.

## 6. In this repository

- Template A with `schematic_svg.py`; the reference is
  `docs/thesis/figures/capsprom_architecture.py`. Copy its idioms instead of inventing
  new ones: blocks left to right, **shapes for both windows under each block** (81 bp in
  ink, 251 bp in gray italics, keyed once), dimensions computed from `CapsPromConfig`
  through `config_defaults()`/`dims()`, capsule blocks with a heavier teal outline, the
  decoder dashed gray.
- 1D sequence models: **channels × positions**; never reshape a sequence into a 2D grid
  to make it look like an image model.
- When a block's width means something (positions), use one shared scale in that panel
  and say so.
- Same block geometry and fills whenever the architecture recurs in other figures, so
  the reader recognises it.
- A small block detail with formulas (≤ ~8 nodes) is often better in TikZ (Template B),
  where math is native.
- `mt()` (italic scalars, bold vectors, sub/superscripts) and `vec()` live inside
  `capsprom_architecture.py`, which draws its whole figure at import time; copy the two
  functions into a new generator rather than importing that module (see the example).

## 7. Divergences from the literature

| Literature | Project rule | Why |
|---|---|---|
| 3D slabs common (AlexNet-style, Faster R-CNN, DeepCaps) | flat blocks only | 3D hides dimensions and fails at 7 pt |
| Deep stacks drawn top to bottom | left to right | thesis page is wide; vertical only for a stacked-layer detail |
| Categorical colour by layer type for looks | one fill per layer type with a meaning, ≤ 3 fills, second cue for grayscale | spec colour layers; Marshall H |
| Legends for arrow types (U-Net) | direct labels, legend only when a type repeats many times | spec Integration with the Text |
