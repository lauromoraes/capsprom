# bn_branch rate pilot (residual pilot v3; proposal)

## Status

Drafted 2026-12-07 at the owner's request ("Discutir bn_branch", then "Propor piloto curto"),
while the rule-4 decision of the residual block pilot v2 (R-647) stays open. Nothing runs
before a contract is approved and a release opens a gate.

## 1. Question

Does the `bn_branch` residual stem block, trained at the E15 rate instead of twice that rate,
stop losing against the model without blocks (b0)?

## 2. Evidence

- **Residual pilot v2 (R-647).** Every arm ran at twice the E15 rate (R-541). `bn_branch` is
  the only variant with no collapse and the only one that keeps the stem scale (RMS 0.23 to
  0.36), but its median seed-mean difference against b0 at B = 2 is −0.015, below the −0.01
  threshold, so no new variant was eligible.
- **Where it loses.** Seed-mean differences at B = 2 (B = 1 alike):

  | | *C. pneumoniae* | *S. typhimurium* | *P. putida* |
  | --- | --- | --- | --- |
  | s20 | −0.107 | −0.015 | 0.000 |
  | s47 | −0.022 | −0.015 | −0.006 |

  The s20 *C. pneumoniae* loss holds in all three seeds (b0 0.617, 0.647, 0.569;
  `bn_branch-b2` 0.446, 0.509, 0.557). No cell gains.
- **How it loses.** On s20 *C. pneumoniae*, `bn_branch` reaches validation MCC 0.2 at epochs
  8 to 10 (b0: 11 to 12) and peaks at epochs 10 to 13 (b0: 23 to 34): it rises faster and
  stops lower. With batch normalization in the branch, the doubled rate may be too large a
  step. This is a reading of 18 fits, not a test; v2 had no rate arm.
- **What has changed since.** F3 (patience floor, τ = 0.05) is adopted for later
  residual-block contracts (R-756) and lifted all 16 collapsed v2 fits off the floor (R-796).
  The no-collapse advantage of `bn_branch` is therefore smaller than it was in v2. Batch
  normalization of the primary output cost about 0.14 MCC even in b0 (R-754), so a
  normalization cost on these data is plausible too.

## 3. Design

- **New arms (36 fits).** `bn_branch` at B = 1 and B = 2, on s20 and s47 at the E15 rate
  (0.0005345 and 0.0007654), with F1 and F3; everything else as in residual pilot v2: recon
  pilot trio, training folds 1 to 4, validation fold 0, seeds 42 to 44, current epoch rule,
  Adam with no decay, no dropout.
- **Anchors reused, not rerun.** All on homegpu01, the same host as the new arms:
  - b0 at the E15 rate: the `none` arm of the dropout pilot (18 fits, F1, R-540);
  - b0 and `bn_branch` B = 1 and 2 at twice the rate: residual pilot v2 (54 fits).

  Neither anchor used F3. F3 changes only a fit whose best validation MCC is still below 0.05
  after the patience window, so it changes none of these 72 fits (no collapse among them); the
  contract checks this from their stored histories. One equivalence-check job reruns one
  dropout-pilot `none` fit first: best epoch equal and best validation MCC within 1e−12, or
  the run stops (as in pilots J and Z).
- **Size.** 36 fits plus one check job, about 30 min on the GTX 1080 (v2 took about 34 s per
  fit), rough.
- **Diagnostics.** `capsule_diagnostics` on the best-epoch checkpoints, descriptive only, as
  in v2 (R-604).

## 4. Decision rule (predeclared)

1. **Comparison.** Each `bn_branch` arm at the E15 rate against b0 at twice the rate, the
   current training (R-541): the block is adopted together with its rate or not at all. Paired
   by (base, dataset, seed); the seed-mean difference per cell; the median over the six cells.
2. **Eligibility.** The v2 rule, unchanged: no fit collapses (best validation MCC below
   0.05), and the median at B = 2 is at least −0.01. Noise floor: the v2 b0 floor (0.0118).
3. **Outcome.** If `bn_branch` is eligible, it is named with its median and the owner decides
   between it and b0: it adds batch normalization parameters and a rate change for no gain
   larger than the threshold. If it is not, b0 stays and the residual stem axis closes.
4. **Descriptive, never part of the rule.** The same differences against b0 at the E15 rate
   (the block effect at one rate), against `bn_branch` at twice the rate (the rate effect on
   the block), the s20 *C. pneumoniae* cell, best epochs, late starts (validation MCC first
   at 0.2 after epoch 5, R-509), and the capsule diagnostics.

## 5. Limits

- One rate besides the v2 rate; no rate search. A null leaves `bn_branch` at other rates
  untested.
- The trio and fold 0 only, three seeds; the rule is on inner validation.
- The hypothesis came from the same v2 fits that the anchors reuse; the new arms are new fits,
  but the choice of this pilot is not independent of what v2 showed.
- **Consequence for the global CNN residual screening (E16).** E16 takes the variant this axis
  chooses. If b0 stays, its residual screening is not needed and the E16 v3 contract proceeds
  without residual values.
