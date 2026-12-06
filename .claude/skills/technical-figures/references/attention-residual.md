# Residual, shortcut and attention figures

Read this for a residual or dense block, a squeeze-and-excitation gate, an attention
mechanism, multi-head attention or a Transformer layer.

## Contents
1. Residual and shortcut blocks
2. Dense connections and concatenation
3. Gating (squeeze-and-excitation)
4. Attention mechanisms
5. Transformer layers and stacks
6. In this repository
7. Divergences

## 1. Residual and shortcut blocks

Seen in ResNet Figs 2 and 5, SE-ResNet Fig 3, Transformer Fig 1, ViT Fig 1:

- **Main path** as a vertical (or horizontal) chain of operation boxes: "weight layer",
  "ReLU", "3×3 conv, 64", "BN".
- **Shortcut** as a curved or orthogonal arrow that bypasses the chain, **labelled
  "identity"** (or "x").
- **An explicit merge node**: a circled plus ⊕ (ResNet, SE-ResNet) or an "Add & Norm"
  box (Transformer). The merge is never implied by two arrows touching a box.
- **Branch labels**: F(x) on the main path output, F(x) + x after the merge, x at the
  input. This lets the figure state the equation without the text. In the thesis the
  labels are $\mathbf{H}$, $\mathcal{R}(\mathbf{H})$ and $\mathcal{R}(\mathbf{H})+\mathbf{H}$ (§6).
- **Activation after the merge** drawn after ⊕ when the model does so (ResNet's final
  ReLU), so the order of operations is visible.
- **Projection shortcuts** (dimension change): ResNet draws them dotted (Fig 3). In this
  project dashes are reserved (purple = configuration, red = test path; training only is
  dotted gray), so draw the projection as a **solid data arrow through an explicit projection
  box** ("convolution, kernel 1, stride 2"), labelled with its symbol, and explain it in
  the caption.
- **Bottleneck widths** on the boxes or beside them ("256-d" in, "64-d" inside, ResNet
  Fig 5), so the narrowing is readable.
- Two variants side by side (basic vs bottleneck, plain vs SE) as panels with the same
  geometry, so differences pop out.

## 2. Dense connections and concatenation

DenseNet Fig 1, GoogLeNet Fig 3:

- Concatenation is a different operation from addition: draw a "Concat" box or a
  distinct symbol, never ⊕.
- Dense blocks: each layer's output arrow fans out to every later layer; draw it for a
  small block (4-5 layers) and say "growth rate k" once. For larger blocks show one
  block and "×N".

## 3. Gating (squeeze-and-excitation)

SE-Net Figs 1-3:

- Show the squeeze (global pooling to 1×1×C), the excitation (two fc layers with the
  reduction ratio r), and the **scale** as an explicit multiplication ⊗ back onto the
  feature map.
- Annotate shapes at each step (H×W×C → 1×1×C → 1×1×C/r → 1×1×C); the shape change
  is the message.
- A gate is a form of attention; the same drawing serves channel attention in 1D models
  (C × L instead of H × W × C).

## 4. Attention mechanisms

Transformer Fig 2, Bahdanau Fig 1, ViT Fig 1:

- **Notation.** The papers write Q, K, V, d_k and h; the thesis writes
  $\mathbf{Q}_{\mathrm{att}}, \mathbf{K}_{\mathrm{att}}, \mathbf{V}_{\mathrm{att}}$,
  $d_{\mathrm{key}}$ and $n_{\mathrm{heads}}$ ($h$ is the classifier), with the head
  index, projections and weights in the approved table of §6.
- **Q, K, V as three labelled arrows** entering the attention block (from the same source
  for self-attention, from encoder and decoder for cross-attention, and the figure
  makes that difference visible).
- **Scaled dot-product attention detail**: a short vertical chain MatMul → Scale →
  Mask (opt.) → SoftMax → MatMul. Show the mask as a labelled box ("causal mask") when
  the model uses one; otherwise leave it out and say "unmasked" in the panel title.
  Never dash it: dashes carry other meanings here.
- **Multi-head**: the per-head block drawn as stacked copies (offset shadows) with "h"
  beside it, then Concat → Linear.
- **Attention weights as edge weights** when the point is *what* attends to *what*:
  α_{t,i} on arrows into a ⊕ (Bahdanau), with the formula in the caption.
- For a sequence model, a small heat map of weights (query positions × key positions)
  helps. The spec allows one engine per figure: draw it as cells in the schematic's
  engine (declared illustrative) or as its own Template C figure.
- Mark masked attention (causal) explicitly; readers do not infer it.

## 5. Transformer layers and stacks

Transformer Fig 1, ViT Fig 1:

- **One rounded box per sublayer**, coloured by sublayer type (attention vs feed-forward
  vs norm), each followed by its "Add & Norm".
- The repeated layer inside a **gray container labelled "N×" / "L×"**.
- Embeddings and positional encodings at the bottom, joined by ⊕; the output head at the
  top. Reading is bottom-up in the original papers.
- Overview (stack) and detail (attention internals) are separate figures.

## 6. In this repository

- A single residual or attention block with formulas is a good Template B (TikZ) figure:
  `fig box` for operations, `fig data` arrows, `fig op` nodes with `$+$` / `$\times$`
  for sums and products, `fig emph` for the box that differs between variants, math
  labels in `$…$`. Do not define new colours or font sizes.
- In a Template A figure, draw ⊕ as a small circle with `rect`-matching stroke
  (`BOX_LINE`) and the text "+" or the glyph "⊕" (LM Math has it).
- Direction: left to right in the thesis. A Transformer-style stack may be drawn
  vertically inside one panel when it is a detail, but then the whole panel reads bottom
  to top consistently and the caption says so.
- Use the nomenclature's names for blocks (e.g. the thesis' term for the residual stem,
  not a run code).
- Dashed lines keep the spec's meanings only (configuration, test path); training-only paths are dotted;
  projections and masks are boxes on solid data arrows.
- Drawing this repository's block: follow the code (e.g. whether it has batch
  normalisation, where the activation sits); a textbook block says "generic" in the
  caption.
- Side-by-side variants: one TikZ macro or `pic` draws both panels, so geometry is
  identical and only the differing box changes; mark that box with `fig emph` and say so in the caption. A vertical chain is fine for a single
  block detail; the overview stays left to right.
- A heat map of attention weights uses the spec's sequential scale (one hue, light to
  dark, e.g. `fignavy!<v>!white`), labelled "illustrative".
- "Unmasked" goes in the panel title; a causal mask is a labelled box.

### Approved symbols for these figures (2026-12-06)

Fixed in `specs/academic_writing_spec.md` (Models) and `docs/thesis/notation_audit.md`;
use them as they are:

| Object | Symbol |
|---|---|
| feature map entering a block | $\mathbf{H}$ (channels × positions) |
| channels; positions after the stem | $C$ ($C_{\mathrm{in}}, C_{\mathrm{out}}$ when they change); $L'$ |
| residual branch | $\mathcal{R}(\cdot)$, not He et al.'s $\mathcal{F}$ (folds use $\mathcal{F}_{\ell j}$) |
| projection shortcut | $\operatorname{proj}(\cdot)$ |
| head index | $a = 1, \dots, n_{\mathrm{heads}}$ |
| attention projections | $\mathbf{W}^{\mathrm{Q}}_a, \mathbf{W}^{\mathrm{K}}_a, \mathbf{W}^{\mathrm{V}}_a$; output $\mathbf{W}^{\mathrm{O}}$ |
| attention weights | $\mathbf{A}_{\mathrm{att}}$ (bold upright; italic $A$ is a compared model) |
| model width | $d_{\mathrm{model}}$ |

So a residual block reads $\mathcal{R}(\mathbf{H}) + \mathbf{H}$ (identity) or
$\mathcal{R}(\mathbf{H}) + \operatorname{proj}(\mathbf{H})$ (projection). A symbol not in
this table or in the spec still goes to the user for approval.

## 7. Divergences

| Literature | Project rule |
|---|---|
| Dotted projection shortcut (ResNet) | solid arrow through a labelled projection box |
| Mask drawn dashed or "(opt.)" | labelled box, or omitted and "unmasked" stated |
| ⊕ (ResNet) vs "Add & Norm" box (Transformer) | either is fine; pick one per figure, and use ⊕ when normalisation is not part of the merge |
| Bottom-up reading (Transformer, ViT) | left to right, vertical only inside a detail panel, consistently |
| Pastel colour per sublayer type for looks | colour only with a meaning, ≤ 3 fills, and every box still labelled |
