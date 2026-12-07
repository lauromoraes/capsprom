# Primary-Capsule Scale Control for the Residual Stem (proposal)

## Status

Drafted 2026-12-06 (log R-706) at the owner's request, after the residual block pilot v2
readout (R-647). The questions of section 6 are answered (R-727, R-731), and the code of
the two levers is written (R-731). The contract was approved (R-735) and the pilot ran on
homegpu01 under release v2 (R-743, R-745) instead of bioserver03, after the owner reopened
homegpu01. Readout R-754, owner decision R-756: see section 7.

## 1. Why

No residual block variant was eligible in the residual block pilot v2 (R-647). Every arm
fell below B = 0. The capsule diagnostics of that pilot (R-604) place the problem after the
stem, at the input of the primary-capsule squash. They do not place it in the class capsules.

- **Class capsules stay in range in every arm.** The median of the larger class pre-squash
  norm is 1.3 to 1.5, so F1 (R-485) works there.
- **Primary capsules saturate.** The median mean pre-squash norm of a primary capsule is:

  | Arm | s20 | s47 |
  | --- | --- | --- |
  | b0 | 4.3 | 3.2 |
  | `bn_branch` B = 1 / B = 2 | 23 / 26 | 12 / 17 |
  | `bottleneck` B = 1 / B = 2 | 958 / 3.1e5 | 4.6 / 172 |
  | `identity_start`, `dilated`, `post_add` B = 2 | 4e4 to 2e5 | 1e5 to 3e5 |

  At these norms every primary capsule has length 1. Length then says nothing about whether
  a feature is present, and only the direction carries information.
  - The primary mean length rises from 0.87 to 0.89 (b0) to 0.99 or more.
  - The share of primary capsules with a near-duplicate (cosine above 0.95) rises from 0.36
    to between 0.5 and 0.9.
- **The loss follows the scale, with a moderate association.** Over the 180 residual fits, the
  log10 primary pre-squash norm and the MCC difference against the same seed's b0 have a
  Spearman correlation of −0.34 (p = 3e-6).
  - Fits with a norm below about 30 lose a median of 0.013.
  - Fits with a norm above about 30 lose a median of 0.06 to 0.11.
  - The only arm that tied b0, s47 `bottleneck` B = 1, is also the only arm whose norm
    equals b0's (4.6).
- **The norm grows during training.** `identity_start` starts as b0 exactly, so its large
  norms are learned at twice the E15 rate (R-541). The stem's mean square also grows (stem
  RMS from 0.11 to 0.15 at b0 against 5 to 3,900 with blocks).

Earlier lines suggest where a scale control can sit:

- Normalizing the stem to unit variance (N0) raised the scale and failed (R-485, R-496).
- Dividing the class-capsule vote sum by sqrt(N) (F1) removed class saturation and collapse.
- Saturation goes with collapse in the stem normalization pilot and in pilot Y (R-636).
- The primary-capsule squash has had no control of its own. In the R-657 references,
  inverted dot-product attention routing normalizes capsule poses with LayerNorm instead of a
  squash.

## 2. Lever

A new field, `primary_normalization`, in `CapsPromConfig`, applied to the primary
convolution output before the reshape into capsules and the squash:

| Value | Operation | Parameters |
| --- | --- | --- |
| `none` (default) | as today | 0 |
| `batch` | `BatchNorm2d(C * d_in)` with affine scale and shift at their defaults (1, 0) | 2 C d_in, plus running statistics |

- **Expected scale.** Each component has about unit variance after the normalization, so a
  capsule's pre-squash norm starts near sqrt(d_in): 2.8 for s20 (d_in 8) and 3.3 for s47
  (d_in 11). That is the b0 range (3.2 to 4.3), whatever the stem scale. The learned affine
  scale can still move it.
- **Difference from N0.** N0 normalized the 480 or 224 stem filters without an affine
  scale, and the primary convolution then amplified the result. This lever normalizes the
  quantity that enters the squash.
- **Not proposed.** A learned temperature `squash(u / tau)`. tau would start at 1 and would
  have to grow by a factor of 10^3 to 10^5 at the Adam rate, so it would arrive late. A
  fixed divisor needs a value per base and per B.
- **Code.** The default is dropped from the training payload, so every existing contract
  and state hash stays valid (the R-417 pattern). B = 0 with `none` stays bit-identical.
  Tests cover the scale at initialization and the payload. The CNN models have no primary
  capsules and refuse the field.

## 3. Pilot (primary-scale pilot)

Same design as the residual block pilot v2, so that the readouts compare:

- recon pilot trio, fold 0, seeds 42 to 44;
- s20 and s47;
- F1, twice the E15 rate (R-541), Adam without decay, fixed rate, patience 15;
- the same epoch rule and collapse threshold (best validation MCC below 0.05);
- no test file.

| Arm | Block | `primary_normalization` | Question it answers |
| --- | --- | --- | --- |
| `b0` | none | `none` | control, rerun on bioserver03 |
| `b0-pn` | none | `batch` | does the lever cost anything without blocks |
| `bn_branch-b2-pn` | `bn_branch`, B = 2 | `batch` | does it rescue the variant closest to eligible (−0.015, no collapse) |
| `identity_start-b2-pn` | `identity_start`, B = 2 | `batch` | mechanism check: is saturation the cause of the plain block's loss |
| `bottleneck-b2-pn` | `bottleneck`, B = 2 | `batch` | does it carry the cheap block's s47 B = 1 result to B = 2 and to s20 |
| `identity_start-b2` | `identity_start`, B = 2 | `none` | F3 anchor; same-host control of `identity_start-b2-pn` |
| `identity_start-b2-f3` | `identity_start`, B = 2 | `none` | F3 twin: the anchor with `patience_floor_mcc` 0.05 (R-713) |

- **Fits.** 7 arms × 2 bases × 3 datasets × 3 seeds = 126.
- **Cost.** About 1.5 h on the RTX 3060, rough, from the v2 run (198 fits in about 2.5 h on
  the GTX 1080). The F3 twin can run longer, up to the 50-epoch cap. The pilot queues
  behind the chains already on bioserver03.
- **F3 twin (owner answers of R-713 and of 2026-12-06).** The anchor had 4 collapses in v2,
  so the twin tests F3 where collapses are expected. The two arms share seeds, folds and
  initial weights. Only the stale counter differs: it does not run while the best
  validation MCC is below 0.05. The engine field `patience_floor_mcc` is absent from the
  payload when off, so every other arm's training payload is unchanged.
- **Controls.** The other no-normalization residual arms are not rerun. Their v2 scores on
  homegpu01 are read only descriptively, because the two hosts differ by up to 0.014 (R-462).
- **Diagnostics.** The v2 capsule diagnostics (R-604) on every best checkpoint, on the host
  CPU.

### Readout and decision rule, fixed before any score

Paired differences are taken against `b0`, by seed, then meaned over seeds per base and
dataset. The noise floor is the median over the six cells of b0's standard deviation across
seeds.

1. **The lever is admissible** if `b0-pn` has no collapse and its median seed-mean
   difference is at least −0.01. If it is not admissible, the residual arms are reported
   only descriptively, and the owner is told.
2. **A residual arm with the lever is eligible** if it has no collapse and its median
   seed-mean difference is at least −0.01. These are the v2 eligibility thresholds.
3. **A residual arm is a gain** if it is eligible and its median exceeds `b0-pn` by more
   than the noise floor. If more than one arm is a gain, the higher median is named. In every
   case the owner decides what enters the E15 successor.
4. **If an arm is eligible but is not a gain,** the residual axis is neutral under the lever.
   The owner is told that blocks add cost without a measured gain on the trio.
5. **If no residual arm is eligible,** the owner is told. The residual axis is then not
   pursued further for capsule stems without new evidence.
6. **Mechanism reading (descriptive).**
   - Primary pre-squash norm and near-duplicate share per arm, against b0 and against the
     v2 arms without the lever, and the class-capsule saturation share per arm (the
     bottleneck moved to the class layer in the PGCaps synthetic stage v3, R-719).
   - If `identity_start-b2-pn` closes most of the loss of `identity_start-b2` while its
     norm returns to the b0 range, primary saturation is supported as the main cause.
7. **F3 (rule of the collapse proposal, R-713), read on the anchor and its twin only.**
   - F3 is adopted for its scope if it turns at least a quarter of the anchor's collapses
     into fits with best validation MCC ≥ 0.05, and the paired median MCC of the fits that
     did not collapse in the anchor moves by no more than 0.01.
   - F3 is dropped if no collapse escapes by epoch 50.
   - If the anchor has no collapse, F3 is not tested here, and the owner is told.
   - Rules 1 to 5 do not read these two arms; the F3 reading does not change them.

## 4. What changes after the pilot

- Nothing changes in the G3 refit v3 (R-635), the dynamic-routing capsule dimension pilot
  (R-699), or the T0 search. Those contracts are never edited.
- If rule 3 names an arm, the E15 residual screening successor (proposal of R-465, section 5)
  takes that block with the lever, by a separate owner decision and contract. The lever
  then becomes part of that axis, not a new axis of the G3 space.
- If the lever is admissible, the owner may also consider it on its own for B = 0 models.
  That needs its own contract.

## 5. Risks

- **One fold, three datasets, three seeds.** Differences under the noise floor (0.0118 in
  v2) are not read.
- **Batch statistics.** BatchNorm uses batch statistics in training and running statistics
  at evaluation. With batch 32 and the small C. pneumoniae folds, that gap is the known risk
  of `bn_branch` too. That variant did not collapse in v2.
- **Saturation is close to necessary for collapse but not sufficient (R-636).** The
  association in section 1 is moderate, so the lever may remove the saturation and still
  leave a loss. Rule 5 covers that case.
- **Rate interaction.** All arms keep twice the E15 rate. A residual arm that needs its own
  rate is not separated here (question 2).
- **Running statistics at the first evaluation.** BatchNorm's running variance starts at 1
  (momentum 0.1). With blocks, the primary output scale can be far from 1. The first
  evaluation comes after a full epoch of batches, so the running statistics have converged
  by then; the per-epoch norm trace would show otherwise.

## 6. Questions for the owner (answered 2026-12-06)

1. **The lever.** `batch` as defined in section 2, or a per-capsule LayerNorm over d_in? The
   LayerNorm fixes every capsule's norm before the affine scale, so the length can no longer
   signal presence without that scale. The batch form is recommended.
2. **A rate arm.** Add `identity_start-b2` without the lever at the E15 rate, to separate
   the rate from the block. That makes 6 arms and 108 fits. Not recommended for now; it
   answers a different question.
3. **SB2.** Add the learned per-class bias (R-593) to every arm, as in the G3 refit v3, or
   leave it out to keep the comparison with v2? Leaving it out is recommended.
4. **Host.** bioserver03, queued behind its chains, is recommended.

### Answered

- **F3 twin (owner, 2026-12-06, "identity_start-b2 sem BN").** The F3 test that R-713
  places in this pilot uses `identity_start-b2` without the lever as anchor, with its F3
  twin (section 3, rule 7). The answer adds 2 arms and 36 fits (126 in all).
- **Questions 1 to 4 (owner, 2026-12-06, "Aceito as quatro").** The recommendations are
  adopted:
  1. the lever is `batch` as defined in section 2; the per-capsule LayerNorm is dropped;
  2. no rate arm;
  3. no SB2 in any arm, to keep the comparison with v2;
  4. bioserver03, queued behind its chains.
- **Code (R-731).** `primary_normalization` in `CapsPromConfig` and `patience_floor_mcc` in
  `NeuralTrainingConfig`, each absent from the training payload when off. The pilot
  contract and its runner are still to be written.

## 7. Outcome (R-754, R-756)

- **Run.** homegpu01 under release v2 (R-745); 126 of 126 fits completed, exit code 0.
- **Rule 1.** The lever is not admissible: `b0-pn` has no collapse, but its median paired
  difference to b0 is -0.137, and every cell is negative. Rules 2 to 5 stay descriptive;
  the three residual arms with the lever lose about as much (-0.130 to -0.144).
- **Rule 7.** F3 is adopted for its scope (one anchor collapse, escaped; shift 0.0).
- **Owner decision (2026-12-07, R-756).** b0 stays the primary-capsule base. F3 is adopted
  for later residual-block contracts. The residual axis shows no gain: `identity_start-b2`
  with F3 reaches a median of 0.454 against 0.572 for b0. The rule-4 decision of the
  residual pilot v2 stays open.
