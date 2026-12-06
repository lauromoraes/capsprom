# Capsule network and routing figures

Read this for a capsule layer, squash, votes, routing-by-agreement or a capsule decoder.
This is the family closest to the thesis, so the project's reference figure
(`docs/thesis/figures/capsprom_architecture.py`) is the first source; the papers below
explain where its idioms come from.

## Contents
1. What the exemplars do
2. Drawing capsules
3. Drawing routing
4. Decoder and auxiliary losses
5. In this repository
6. Divergences and unverified points

## 1. What the exemplars do

Seen in CapsNet (Sabour et al. 2017) Figs 1-2, DeepCaps (Rajasegaran et al. 2019)
Figs 1-2, Efficient-CapsNet (Mazzia et al. 2021) Figs 2 and 4:

- The overview is the usual left-to-right chain: input, convolution, primary capsules,
  class capsules, output lengths.
- **A capsule layer is a grid or stack of small vectors**, with the capsule dimension
  written next to it ("8D", "16D", "32 × 6 × 6 × 8").
- **The transformation matrix is written on the arrow** between capsule layers
  ("W_ij = [8 × 16]").
- **The output is explicitly ‖·‖**: the length of each class capsule is the score, and the
  figure says so.
- **The decoder is a separate figure** (CapsNet Fig 2) or a clearly separated branch.
- **Routing iterations are rarely drawn as loops.** The papers name the algorithm in the
  figure ("dynamic routing") and give the iterations in the caption or an algorithm
  box. Efficient-CapsNet Fig 4 draws its self-attention routing as an attention block
  instead.
- DeepCaps and CapsNet use 3D slabs; Efficient-CapsNet is flatter. There is no single
  convention for the slab vs flat choice.

## 2. Drawing capsules

- A capsule is a **vector**, so draw it as a column (or row) of cells, not as a circle
  or a scalar box. Circles-for-vectors is a known source of misreading (Marshall et al.
  2021b).
- Show the dimension once: ℝ^d beside the vector, or "d = 8" in the label.
- Show **‖·‖ < 1** (squash) next to the class capsules, and class scores as **length
  bars** whose length is the norm, so the "length = probability" idea is visual.
- A layer of many capsules: draw a few vectors and an ellipsis with the count (N =
  1056), not hundreds of vectors. Ellipsis is used in 60 % of the diagrams in the
  structuralist study.
- Keep capsule blocks distinct from scalar feature maps by **two cues**: fill and
  outline weight (the project uses a teal fill and a heavier outline), so they stay
  distinct in grayscale.

## 3. Drawing routing

- Name the procedure on the arrow or block ("dynamic routing, r = 3"); write the update
  rule in the caption or the text.
- Votes: û_{j|i} = W_ij u_i on the arrow from layer *i* to layer *j*.
- If a figure must show agreement, draw **one** primary capsule, its votes to two class
  capsules, and couplings c_ij as arrow weights (thicker = larger), declared
  illustrative. One example, not the whole bipartite graph.
- A curved, dashed purple arrow for "routing iteration" is the project's own idiom
  (legend of `capsprom_architecture.py`); use it, do not invent another.

## 4. Decoder and auxiliary losses

- Training-only paths (reconstruction decoder, auxiliary loss) are **dashed gray** in the
  project and are labelled "training only" once.
- Masking: show which class capsule feeds the decoder ("masked by the true class").

## 5. In this repository

- Use `vec(x, y, n, size, fill, horizontal=False, filled=None)` and `mt()` from
  `capsprom_architecture.py` (copied into the new generator, see `examples/`), the teal
  fill `L_TEAL` with `TEAL` outline at `CAPS_SW = 1.6`.
- Dimensions (P, N, d_in, d_out, r) come from `CapsPromConfig` via `config_defaults()`;
  never type 1056 or 8.
- Values that only illustrate (vector contents, bar lengths) are marked "illustrative" in
  the panel.
- Primary capsule receptive field (bases seen by one capsule) is drawn at a scale
  proportional to positions when the panel traces it (panel B of the reference figure).

## 6. Divergences and unverified points

| Literature | Project rule |
|---|---|
| 3D slabs for capsule tensors (CapsNet, DeepCaps) | flat blocks; vectors as cell columns |
| Capsule dimension sometimes only in the text | ℝ^d beside the vector, in the figure |
| Decoder in a separate figure | separate panel or dashed gray branch in the same figure, keyed "training only" |

Not verified: Matrix capsules with EM routing (Hinton et al., ICLR 2018) could not be
opened for this study; its pose-matrix figures may follow other conventions.
