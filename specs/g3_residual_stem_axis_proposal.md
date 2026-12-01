# Residual Stem Axis for the Global G3 Search (proposal)

## Status

Drafted 2026-11-30 (log R-371). **Approved by the project owner on 2026-12-01 (R-416)**,
with the decisions recorded in section 8. No contract, code, screening, or run exists for
it yet. No approved contract changes because of it: each setting gets it through a
successor contract.

**State on 2026-12-01.** The E15 global space is now frozen without this axis
(`configs/capsprom_global_recon_study_v2.yaml`, R-406), and its pending list says that
adding the axis needs a successor. The E15 stage-2 search has no release yet. So the axis
can still enter E15, but only through a study contract v3 written before that release. Once
the stage-2 search runs on v2, the axis is out of E15.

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
| Global G3 (E15) | Stage 1 and the stride screening done; space frozen without the axis (v2, R-406); stage-2 search not released | **In scope.** The axis enters through a contract v3, before the stage-2 release |
| Eukaryotic 251 nt G3 | Screening not run | **In scope (R-416).** Under the same rule, before its space is frozen |

## 4. How the axis enters E15

The stage-1 screening (64 Sobol configurations without residual blocks) is not touched.
That keeps it running and keeps its result valid. Following the pattern of the stride
screening v3 (R-278, F-221), a **targeted residual screening** runs after stage 1 and its
rule-A analysis:

1. **Members.** The lean set that rule A gives on the E15 stage-1 screening
   (`scripts/analyze_e15_screening_rule_a.py`), at the values each member had in
   stage 1. The readout (R-383) gives two members, `s20` and `s47`, both at primary
   stride 1.
2. **Arms.** B ∈ {0, 1, 2} for each member. B = 0 is refitted, not reused from stage 1,
   unless scientific equivalence with the stage-1 fits is verified first (AGENTS.md).
3. **Data.** The 30 primary recon datasets, training folds 1 to 4, validation fold 0, seed
   42, full epoch rule (as E15 stage 1). No test partition is read.
4. **Size.** With the two members of R-383: 2 × 3 × 30 = 180 fits, or 120 if B = 0 is
   reused. At the stage-1 rate (about 1,920 fits in 30 to 40 h) that is roughly 3 to 4 h,
   plus the extra cost of the deeper stem.
   - As with the stride screening (R-406, `frozen_space_source`), this screening would be
     chosen with the stage-1 scores known. That must be disclosed the same way.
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
  freedom the CNN lacks, and E15-1 is tilted. The E16 stage-1 screening release is
  authorized and queued on bioserver03 behind the E8 routing ablation (R-407); it has not
  run. Its stage-2 search has no release. A targeted residual screening after the E16
  stage-1 screening, as in section 4, can therefore still add the axis through a successor
  contract. **Owner decision (R-416): symmetric. The E16 CNN space gets the same axis,
  with the same block design, values, and admission rule.**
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

## 7. Code (written 2026-12-01, R-417)

All of it is additive, and B = 0 keeps the current behavior:

- **Block.** `StemResidualBlock` in `src/capsprom/models/residual.py`, the block of section 2.
- **CapsProm.** `CapsPromConfig.stem_residual_blocks: int = 0`. The blocks are built only when
  B > 0, so a B = 0 model has the same modules, `state_dict` keys, parameter count, and
  random-number stream as before.
- **CNN (E16, D3).** `CnnPromLayeredConfig.stem_residual_blocks: int = 0`. The blocks sit
  after the first layer's ReLU and before its pooling, the CNN position closest to "between
  the stem and the next layer". This placement is an implementation choice, not an owner
  decision.
- **Models that run the stem themselves** (pilot P variants, pilot Q arms, the RC-equivariant
  model) refuse B > 0.
- **Search spaces.** `CapsPromSearchSpace` and `CnnSearchSpace` have a field
  `stem_residual_blocks` with default `(0,)`. The axis exists only when its values differ from
  `(0,)`, and it is the last coordinate. A space without it keeps its dimensions, decodes, and
  plan identity (`SearchSettings.identity` leaves the default out).
- **Runner.** `recon_global.model_contract` passes the axis when a configuration has it, and
  `_canonical_training_config` builds both models with it. The state payload leaves B = 0
  out, so earlier state hashes stay valid. A targeted screening needs no new runner: like
  the stride screening, its contract lists its configurations, now with
  `stem_residual_blocks`.
- **Written later.** The targeted-screening contracts for E15 (R-419, R-420) and E16 (R-423),
  and the E15 readout `scripts/analyze_e15_residual_screening.py` (R-428).
- **D3 builder.** `src/capsprom/models/matched_cnn.py` (R-432) builds the matched CNN of a lock.
  It copies `stem_residual_blocks` from the lock and matches the dense width to the lock's
  parameter count.

## 8. Owner decisions (2026-12-01, R-416)

1. **Adopt:** yes.
2. **Scope:** E15 and the 251 nt G3. The local G3 (E3) stays out.
3. **Values and design:** B ∈ {0, 1, 2}, with the fixed block design of section 2.
4. **Admission rule:** as written in section 4, item 5 (median paired difference against
   B = 0 at least −δ, δ = 0.01), fixed before any targeted screening runs.
5. **Symmetry:** the E16 CNN space gets the same axis (section 5). The same holds at 251 nt: any optimized CNN search space compared with the 251 nt G3 gets the same axis, design, and admission rule (owner, 2026-12-01).

Order this sets: the E15 stage-2 release waits for the E15 contract v3, and the E16 lock
waits for the E16 residual screening and its successor contract.
