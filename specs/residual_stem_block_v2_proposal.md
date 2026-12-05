# Revised Residual Stem Block (proposal)

## Status

Drafted 2026-12-02 (log R-465), at the owner's request after the readout of the residual
stem feasibility pilot (R-462). It is a draft, not yet approved; all questions of section 6 are decided (R-466, R-467, R-480, R-481, R-486, R-536). Its code exists (R-515) and its contract is drafted (`configs/capsprom_global_recon_residual_pilot_v2.yaml`, R-575); no release
or run exists for it. Nothing approved or authorized changes because of it: the E15
residual screening release (`configs/capsprom_global_recon_residual_screening_v1_release_v1.yaml`,
R-427) stays authorized and unlaunched under the pause of R-445. If this proposal is
adopted, that release is superseded by a new contract and release, never edited.

## 1. Why

The feasibility pilot (R-462; 30 fits, 3 datasets, seed 42, fold 0) showed that the residual
arms are feasible, but not that they help:

- **The signal is inside the noise.** Paired differences against B = 0 run from -0.123 to
  +0.051. The same B = 0 model with the same seed differs by up to 0.014 between two GPUs,
  and seed variance is not measured. The C. pneumoniae fold 0 has about 128 rows, so one MCC
  there has a standard error near 0.07, and the scores move in steps: two different arms
  landed on exactly the same MCC on C. pneumoniae, and two others on S. typhimurium.
- **The direction follows the dataset.** All four residual arms lose on C. pneumoniae (642
  training rows) and all four gain on S. typhimurium (1,570). P. putida is mixed, around
  MCC 0.32 in every arm.
- **One arm collapsed.** s20-res2 at twice the learning rate predicted a constant class on
  C. pneumoniae (MCC 0).

Four features of the current block (`src/capsprom/models/residual.py`, R-417) plausibly
work against it:

1. **It does not start as the identity.** `ReLU(h + Conv_b(ReLU(Conv_a(h))))` with default
   initialization perturbs the stem from step one, so B > 0 does not start from the B = 0
   model it extends.
2. **It adds to the stem scale without a bound.** R-441 ties an inflated stem to the
   collapsed folds, and R-445 paused the residual screenings for that reason. The collapse
   at twice the rate fits that picture.
3. **Its cost grows with the square of the stem width.** 6F^2 + 2F parameters per block:
   1,383,360 for s20 (F = 480), so B = 2 is 4.88 times the base, against 1.54 times for s47
   (F = 224). The axis mixes depth with capacity, and the large, deep arms do worst on the
   smallest dataset.
4. **It adds little context.** Two kernel-3 convolutions widen the receptive field by 4 nt
   per block, after a stem of kernel 13, while the -35 and -10 elements sit about 17 nt
   apart.

## 2. Variants

All variants keep the length and the F channels, and B = 0 stays the original model bit for
bit. A new field selects the variant; its current value is the default and is dropped from
the training payload, so every existing contract and state hash stays valid (the R-417
pattern).

| Variant | Block | Parameters per block | s20 B = 2 | s47 B = 2 |
|---|---|---|---|---|
| `post_add` (current, R-417) | `ReLU(h + Conv_b(ReLU(Conv_a(h))))` | 6F^2 + 2F | 3,480,384 (4.88x) | 1,719,060 (1.54x) |
| `identity_start` | `h + Conv_b(ReLU(Conv_a(h)))`, Conv_b weight and bias zero at start | 6F^2 + 2F | 3,480,384 (4.88x) | 1,719,060 (1.54x) |
| `bottleneck` | `h + Up(ReLU(Mid(ReLU(Down(h)))))`; Down and Up kernel 1, F to F/4 and back; Mid kernel 3, no dilation; Up zero at start | 2F(F/4) + 3(F/4)^2 + F + 2(F/4) | 1,031,904 (1.45x) | 1,185,716 (1.06x) |
| `dilated` | `identity_start` with both convolutions of block i at dilation d = 2^(i-1) (1, then 2) | 6F^2 + 2F | 3,480,384 (4.88x) | 1,719,060 (1.54x) |
| `bn_branch` | `h + BN_b(Conv_b(ReLU(BN_a(Conv_a(h)))))`; BN_b scale (gamma) zero at start, convolutions at default initialization | 6F^2 + 2F + 4F | 3,484,224 (4.88x) | 1,720,852 (1.54x) |

- **`identity_start`** changes only the start and the post-add ReLU: same parameters, same
  receptive field. The stem output is already post-ReLU, so no input activation is needed.
  It isolates problems 1 and 2.
- **`bottleneck`** adds problem 3 to `identity_start`: the same zero start at a fraction of
  the cost, with the same receptive field (2 nt per block).
- **`dilated`** adds problem 4 to `identity_start`: the same cost, with two blocks widening
  the field by 4 + 8 = 12 nt instead of 8.
- The bottleneck and the dilation are separate variants (owner decision R-467), so the pilot
  shows which one helps. Their combination is not in the pilot; it needs a successor if both
  pass.
- **`bn_branch`** (owner decision R-486) adds batch normalization inside the branch, as every
  residual block in the reviewed literature does (thesis related work, `d7fd598`). The zero
  scale of the last normalization makes it start as the identity, like `identity_start`, and
  bounds the branch scale during training (problem 2). It costs 4F parameters per block over
  `identity_start`, plus running statistics that are not parameters.
- **Not proposed.** Dropout inside the branch (owner decision R-536, question 6). Dropout
  before batch normalization shifts the variance that `bn_branch` learns; the zero-start
  variants barely pass a signal through the branch early on; stochastic depth needs many more
  blocks than B = 2; and with a noise floor near 0.01 and three seeds, a dropout axis would
  multiply the arms without the resolution to read it. Dropout of the stem output is tested
  apart, by the dropout pilot (`configs/capsprom_dropout_pilot_v1.yaml`, R-522 to R-534).

## 3. Order with the stem normalization and training protocol pilots

The stem normalization pilot (R-463, R-464) adopted F1, the vote sum over sqrt(N), and
rejected N0 (R-485). The residual block sits after the stem, so:

- Every arm of the block pilot below carries F1, B = 0 included.
- The block pilot runs last on homegpu01, after the weight decay pilot and the one-cycle pilot
  (`specs/training_protocol_pilots_proposal.md`, R-477, R-478), and carries the optimizer
  and schedule they adopt (owner decision R-486). Its contract is drafted only after both
  readouts, so it names that protocol once.
- The E16 CNN stem gets the same block variant, by the symmetry of R-416. The D3 matched CNN
  copies the variant of its CapsProm configuration (`src/capsprom/models/matched_cnn.py`).

## 4. Block pilot (residual pilot v2)

A successor contract, `configs/capsprom_global_recon_residual_pilot_v2.yaml`, on the same
recon pilot trio, fold 0, and host as v1 (R-449):

- **Arms.** For s20 and s47: B = 0, and B = 1 and 2 for each of `post_add`,
  `identity_start`, `bottleneck`, `dilated`, and `bn_branch`. That is 11 arms per base, and
  the current block is rerun so that every comparison is paired by seed.
- **Seeds.** 42, 43, and 44, to measure the seed noise that v1 could not.
- **Fits.** 11 x 2 x 3 datasets x 3 seeds = 198 (180 before R-575, a miscount). At the v1 rate of about 34 s per fit on the
  GTX 1080, that is about 2 h, rough; the full-width s20 arms cost the most.
- **Learning rate.** The base rate of each configuration only. v1 found no sign that the
  base rate under-rates the axis.

### Readout and decision rule, fixed before any score

For each base, dataset, and arm, take the mean over the three seeds of the paired difference
against B = 0. The noise floor is the median over the six base and dataset cells of the
standard deviation of B = 0 across seeds.

1. **A variant is eligible** if no fit of it collapses (best validation MCC below 0.05,
   R-436), and the median over the six cells of its seed-mean difference at B = 2 is at
   least -0.01.
2. **`identity_start` is the default replacement** for `post_add` when it is eligible. It
   changes no capacity and needs no tuning, so choosing it needs no score.
3. **`bottleneck`, `dilated`, or `bn_branch` replaces it** only if it is eligible and its
   median seed-mean difference at B = 2 exceeds that of `identity_start` by more than the
   noise floor. If more than one does, the one with the higher median is taken, and the owner
   is told that a combination may be worth a successor pilot.
4. **If no new variant is eligible,** the owner is told before anything else is decided.
5. **If a B = 0 control fit collapses** (best validation MCC below 0.05), the owner is told
   before the rule is applied; the run stops after the B = 0 stage, before any residual arm
   starts (owner, 2026-12-04).
6. **If `identity_start` is not eligible and another new variant is,** the eligible variant
   with the highest median is named, and the owner decides (owner, 2026-12-04).

The pilot chooses only the block design. The values of B are still admitted by the
screening's own rule (R-419), on 30 datasets.

## 5. What changes after the pilot

- **Code.** A `stem_residual_variant` field in `CapsPromConfig` and
  `CnnPromLayeredConfig`. Its default `post_add` is dropped from the payload, and the models
  that refuse B > 0 refuse a non-default variant too. Tests cover the zero start, the
  parameter counts above, and B = 0 bit-identity.
- **E15.** A successor of `configs/capsprom_global_recon_residual_screening_v1.yaml`, with
  the chosen variant, the stem choice of section 3, and its own release. The v1 release is
  recorded as superseded and never launched. The E15 v3 draft (R-429) then names the
  variant. Its readout adds the sensitivity readout without the
  pilot trio (question 3, R-480).
- **E16.** The draft residual contract and release (R-423, R-437) take the same variant
  before they are completed.

## 6. Questions for the owner

1. **Pilot shape.** Decided 2026-12-02 (R-466): option B, both new variants with three
   seeds; with the split of question 2 that is 9 arms per base and 162 fits (section 4). The `identity_start`-only shape
   (90 fits) is not used.
2. **Bottleneck and dilation.** Decided 2026-12-02 (R-467): split into `bottleneck` and
   `dilated` (9 arms per base, 162 fits), as in sections 2 and 4.
3. **Reuse of the trio.** Decided 2026-12-02 (R-480): the trio is reused (validation, not
   test; rule 2 picks the default without a score), and the E15 successor adds a sensitivity
   readout of the screening without the trio (27 datasets), reporting whether the admitted
   values of B change. It costs no fit.
4. **Wait for the stem pilot.** Decided 2026-12-02 (R-481): the block pilot runs only after
   the stem normalization readout and carries its stem choice in every arm (section 3).
5. **Branch normalization and order.** Decided 2026-12-03 (R-486), after the stem readout
   adopted F1 (R-485): `bn_branch` joins the pilot (11 arms per base, 198 fits; first written as 10 and 180, corrected by R-575), and the
   block pilot runs after the weight decay and one-cycle pilots, with their adopted protocol.
6. **Dropout in the branch.** Decided 2026-12-03 (R-536): none in the block pilot (section 2).
   If the dropout pilot adopts stem dropout, the block pilot carries it in every arm, as it
   carries the training protocol. Branch dropout (`Dropout1d` after the last convolution, or
   after BN_b in `bn_branch`) is reconsidered only in a successor, and only if the block pilot
   shows the larger variants losing on the small datasets while neither the strong weight
   decay pilot nor the dropout pilot fixes it.
