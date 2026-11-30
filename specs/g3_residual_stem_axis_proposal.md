# Residual Stem Axis for the Global G3 Search (proposal)

## Status

Proposal only, drafted 2026-11-30 (log R-371). Nothing here is approved. No contract,
code, screening, or run exists for it, and no approved contract changes because of it.
Every decision below is the project owner's.

## 1. Question

Does adding residual blocks to the CapsProm convolutional stem improve the best global
capsule network, and does the capsule part still add anything over that deeper stem?

The axis stays inside G3. It does not add a model group and does not change the thesis
question of R-149: the best capsule network found under this protocol against the
published CNN. A ResNet as a separate comparator group was considered and set aside,
because it would be a tuned modern CNN and would add test contrasts.

## 2. Architecture

Today the stem is one convolution followed by ReLU (`src/capsprom/models/capsprom.py`,
`CapsProm.forward`):

```
one-hot (4 x L) -> Conv(4 -> F, kernel k) -> ReLU -> primary-capsule convolution -> ...
```

The proposal inserts `B` residual blocks between the stem convolution and the primary
capsules:

```
h0 = ReLU(Conv(4 -> F, kernel k))                      # unchanged
h_{i+1} = ReLU(h_i + Conv_b(ReLU(Conv_a(h_i))))       # i = 0 .. B-1
Conv_a, Conv_b: F -> F, kernel 3, stride 1, padding 1, with bias
```

Design choices, each with its reason:

| Choice | Value | Reason |
| --- | --- | --- |
| Block type | Basic two-convolution block, post-activation | The smallest standard residual block |
| Width | F, the stem's own `convolution_filters` | The identity shortcut needs no projection |
| Kernel | 3, fixed | Keeps the parameter cost low; the stem kernel (9 to 13) already sets the receptive field |
| Padding | Same (1) | Length L' = L - k + 1 is unchanged, so primary-capsule positions and the frozen primary geometry stay valid |
| Normalization | None | CapsProm has none; adding BatchNorm would change two things at once |
| Initialization | PyTorch default, like the other layers | No new initialization rule |
| Values of B | {0, 1, 2} | B = 0 is exactly the current model |

**B = 0 must be bit-identical to today's CapsProm**: same modules, same `state_dict`
keys, and the same random-number stream at construction. That is what lets earlier
results stand.

### Parameter cost

One block adds 6F² + 2F parameters:

| F | One block | Two blocks |
| --- | --- | --- |
| 224 | 301,504 | 603,008 |
| 480 | 1,383,360 | 2,766,720 |

For scale, the screened members of the approved local space range from 624,576 to
2,312,856 parameters (`configs/capsprom_g3_frozen_space_v1.yaml`). A block is expensive at
high F. Rule B of M-17 (the smallest configuration within δ = 0.01 of the best) therefore
favors B = 0 unless the blocks pay for themselves. This is the intended parsimony and needs
no new rule.

## 3. Scope: global setting (E15) only

| Setting | State | Proposal |
| --- | --- | --- |
| Local G3 (E3) | Frozen space v1 approved (R-279) and run | **Out of scope.** Adding the axis would need a frozen space v2 and a rerun of E3 |
| Global G3 (E15) | Stage-1 screening running; stage 2 not started; no frozen global space yet | **In scope.** The axis enters before the global space is frozen |
| Eukaryotic 251 nt G3 | Screening not run | Possible later, under the same rule; not proposed here |

## 4. How the axis enters E15

The stage-1 screening (64 Sobol configurations without residual blocks) is not touched.
That keeps it running and keeps its result valid. Following the pattern of the stride
screening v3 (R-278, F-221), a **targeted residual screening** runs after stage 1 and its
rule-A analysis:

1. **Members.** The lean set that rule A gives on the E15 stage-1 screening
   (`scripts/analyze_e15_screening_rule_a.py`), at the values each member had in
   stage 1.
2. **Arms.** B ∈ {0, 1, 2} for each member. B = 0 is refitted, not reused from stage 1,
   unless scientific equivalence with the stage-1 fits is verified first (AGENTS.md).
3. **Data.** The 30 primary recon datasets, training folds 1 to 4, validation fold 0, seed
   42, full epoch rule (as E15 stage 1). No test partition is read.
4. **Size.** With a lean set of three members: 3 × 3 × 30 = 270 fits, or 180 if B = 0 is
   reused. At the stage-1 rate (about 1,920 fits in 30 to 40 h) that is roughly 4 to 6 h,
   plus the extra cost of the deeper stem.
5. **Admission rule, fixed now.** As for the stride: a value B > 0 joins the frozen global
   space if the median paired difference of its cluster-weighted fold-0 score against
   B = 0, over the member × dataset pairs, is at least −δ (δ = 0.01). Otherwise the axis
   stays fixed at B = 0. The median difference, the share of pairs below B = 0, and the
   parameter ratio are reported whatever the outcome.
6. **Frozen space.** The successor contract of E15 carries `stem_residual_blocks` with the
   admitted values. Trial 0 (the reference configuration, B = 0) remains inside the
   space whatever the outcome.

## 5. Consequences for the other groups

- **G2a, matched CNN.** Rule D3 (`configs/cnn_global_recon_study_v1.yaml`,
  `matched_cnn_rule_d3`) says "Layer 1 is X's stem". If the lock has B > 0, the matched
  CNN must carry the same residual blocks, or the attribution to capsules fails. The text
  of D3 must say so explicitly. That contract is approved, so the change is a new version.
- **G2b, optimized CNN (E16, M-19).** Equal search effort (R-147) suggests that the CNN
  space should offer the same residual axis. Otherwise the capsule model gets a degree of
  freedom the CNN lacks, and E15-1 is tilted. The E16 study contract v2 is approved
  (R-373), but its screening has not run. A targeted residual screening after the E16
  stage-1 screening, as in section 4, can therefore still add the axis through a successor
  contract. **Owner
  decision: symmetric axis in E16 (recommended) or capsule side only, with the asymmetry
  disclosed.**
- **G1 and G0.** Unaffected.
- **Explainability and substitution sensitivity.** Unaffected in method. A deeper stem only
  changes the model being probed.

## 6. Open points

- **Anchor of G2a (reconciled in R-371).** G2a exists in two instances. One is derived
  from the local G3 locks (R-180, E4), and one from the global `recon` lock (E15-3, M-19d).
  An E15-only axis therefore reaches E15-3 but not E4. E4 keeps the stem of the frozen
  local space, without residual blocks.
- **Learning rate.** The learning-rate range was screened without residual blocks. The
  targeted screening holds each member's learning rate. A deeper stem that needs a
  different rate would be under-rated, which biases against the axis (conservative).

## 7. Code needed if approved

All of it is additive and defaults to the current behavior:

- `CapsPromConfig.stem_residual_blocks: int = 0` and the block module in
  `src/capsprom/models/capsprom.py`. Test: for B = 0 the `state_dict`, the parameter count,
  and the outputs for a fixed seed equal today's.
- `CapsPromSearchSpace` in `src/capsprom/search_spaces.py`: the new axis appended **last**,
  with default `(0,)`, so that every existing space decodes the same configurations from
  the same Sobol or TPE points. Test: the screening v1, v2, v3 and frozen v1 decodes are
  unchanged.
- A runner for the targeted residual screening, reusing the stride-screening path, and its
  rule-A analysis.
- The matched-CNN builder of D3 carries the blocks; the E16 CNN space gains the axis if the
  owner chooses symmetry.

## 8. Decisions requested from the owner

1. Whether to adopt the axis at all.
2. Scope: E15 only (proposed), or also the 251 nt G3.
3. Values of B ({0, 1, 2} proposed) and the fixed block design of section 2.
4. The admission rule of section 4, item 5, fixed before the targeted screening runs.
5. Symmetry with E16 (section 5).
