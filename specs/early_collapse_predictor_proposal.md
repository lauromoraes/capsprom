# Early Predictor of CapsProm Fit Collapse (proposal)

## Status

Drafted 2026-12-07 (log R-781) at the owner's request, after the primary-scale pilot readout
(R-754, R-756). Revised 2026-12-13: the owner kept the proposal after the held-out pilot
returned ("Manter e revisar"). On 2026-12-14 the owner accepted the recommended answers of section 8
("Sim, redija"); the contract is `configs/early_collapse_predictor_v1.yaml`, which governs
where it is more precise. There is no code or run. Nothing approved or authorized changes
because of this text.

The revision changes sections 2, 3, 7 and 8 only. The labels, features, candidates, choice
rule, threshold rule and readings (sections 4 to 6) are word for word those of commit
`1f0afb18` (2026-12-07 11:24Z), made before the held-out pilot finished (2026-12-08 08:11Z).
Section 3 says why they must stay so.

## 1. Question

Can the first three epochs of a CapsProm fit tell whether it will collapse? A fit collapses
when its best validation MCC on inner fold 0 stays below 0.05 (M-20f, R-436). If they can,
a fit that is going to collapse could be found at epoch 3 rather than at `best_epoch + 15`.
That would serve three things:

- a diagnostic in the degenerate-fit reports (M-20f), next to the collapse type;
- the basis of a restart rule (F2 of `specs/capsule_collapse_investigation_proposal.md`),
  triggered at epoch 3 instead of epoch 10. That rule would need its own contract;
- a check of what F3 costs. F3 lets a collapsed fit run to epoch 50, so a predictor shows how
  much of that time goes to fits that never escape.

The predictor reads training-row validation folds only. It never reads a test partition and
selects nothing for a confirmatory model.

## 2. What is known

- **Saturation alone is weak.** In pilot R, a class capsule is above 0.99 after epoch 1 in
  106 of 225 folds; 96 of them escape and 10 do not (collapse proposal, hypothesis 1).
- **Collapses and late starts look alike at first.** In the residual block pilot v2, 16 fits
  collapsed and 53 others first reached MCC 0.05 only after epoch 15 (R-647, R-749). A
  predictor that flags late starters would, as a restart trigger, discard fits that F3 lets
  escape.
- **Collapse under F1 is rare.** The G3 locks at F1 and twice the rate have no collapse in
  1,800 inner fits each (v2 and v3); the F1 rate pilot has none in 900. The F1-era collapses
  outside the held-out pilot are the 16 of the residual v2 and 1 of the primary-scale pilot.
- **A collapse is not always permanent.** The F3 counterfactual resumed the 16 collapsed
  residual v2 fits under F3, and all 16 (13 distinct trajectories) reached MCC 0.05, between
  epochs 25 and 49 (R-796). They were late starts cut off by the patience rule, and none was
  saturated. The pre-F1 collapses may have another cause, so one predictor may have to cover
  two mechanisms.
- **The dynamic-routing capsule dimension pilot tested one feature (R-838).** The saturated
  class-capsule share over the first five epochs separates collapsed from other fits with an
  AUC of 0.98, but relates only weakly to a late start (Spearman 0.19). H5 holds for collapse
  only. Every collapse is in the sub-grid without F1 (`nf1`); the F1 main grid has none.

What this leaves to learn: whether the plain history, which every run already records, does
as well by epoch 3 as the instrumented saturated share. The final CapsProm uses F1, so the
predictor would serve mostly as a diagnostic for variants without F1.

## 3. Data

Every returned fit `state.json` holds a per-epoch history. Besides the losses and the
validation MCC, it holds, for the validation fold, the mean length of each class capsule
(`validation_capsule_0_norm_mean`, `validation_capsule_1_norm_mean`), the mean margin between
the correct and the incorrect class capsule (`validation_correct_minus_incorrect_mean`), and
the confusion counts. So a predictor built on the history needs no new instrumentation and
applies to every past run.

Counts of 2026-12-13, over fits with a validation MCC and the capsule fields:

| Set | Runs | Fits | Collapses | Late starts | Where |
| --- | --- | --- | --- | --- | --- |
| Development, pre-F1 | LR x batch sweep, G3 screening v1 to v3, G3 local final v1 inner folds, E15 stage 1, pilots Q v2 and R | 7,518 | 94 | 102 | fold `state.json` on bioserver03 |
| Development, F1 era | residual pilot v2, primary-scale pilot, G3 local final v2 and v3 inner folds, F1 rate pilot, dropout pilot, Efficient CapsProm readout | 4,941 | 17 | 68 | `outputs/remote_snapshots/` |
| Sensitivity only | G3 local study v1 search trials (pre-F1) | 7,147 | 203 | 103 | fold `state.json` on bioserver03 |
| Held out | dynamic-routing capsule dimension pilot | 3,285 | 44 | 15 | `outputs/remote_snapshots/` |

- **Pre-F1 histories exist.** All 94 collapses of `capsule_mcc0_inventory_v1` have a history.
  The sweep has 675 of its 720 fits there; none of the 45 missing is a collapse.
- **Correction.** The first version counted 5,301 F1-era fits. That included the 360 final
  fits of G3 local final v3, which have no validation fold.
- **Search trials.** They were not in the first version. They would nearly triple the collapses, but
  adding them to the development set now would change the design after the held-out pilot was
  read out. The predictor is therefore fitted without them, and a second fit with them is
  reported as a sensitivity analysis only.

- **Duplicates.** Some runs share controls with the same seeds, so a few fits are equal at
  epochs 1 to 3. Each is kept once, and a held-out fit equal to a development fit is dropped.
  That leaves 12,264 development fits with 104 collapses, and 3,225 held-out fits with 43
  collapses and 14 late starts.

**What is known of the held-out pilot.** Its readout (R-838) opened the collapse rate per
cell and the AUC of the early saturated share, and this revision counted its collapses and
late starts, and found which of its fits equal a development fit. No feature of section 5 has been computed on it. It is therefore no longer
unseen, but it stays a valid test of a design fixed before it returned, under three
conditions:

- sections 4 to 6 are not changed; a change turns the pilot into development data;
- the coefficients and the threshold come from the development set alone, and are frozen with
  a hash before any section 5 feature is computed on the pilot;
- the report states what had been read beforehand.

No other CapsProm run counted on 2026-12-13 can replace it: outside the sets above, the only
collapses are 2 of 183 fits in the epoch rule comparison, which reruns G3 locks.

**Limits of the test.** With 43 collapses, a recall of 80 % has a 95 % interval of about 66 %
to 89 %, and wider in fact, because the collapses cluster in a few cells. With 14 late starts,
the 10 % limit of R2 allows one flagged fit. Recall is read on `nf1` fits only, and the F1 fits
show only false flags (R4). The pilot shares datasets with the development runs, so the test is
of new runs and configurations, not of new organisms. R3 compares features up to epoch 3 with
a share averaged over five epochs, which favours H5.

The F3 counterfactual (R-796) is not a separate set: its fits share epochs 1 to 3 with the
residual v2 fits they resume, so only their labels change (section 4).

## 4. Labels

- **Collapse.** Best validation MCC below 0.05 under the epoch rule the fit ran with. For a
  residual v2 fit that the F3 counterfactual resumes, the label is also read at epoch 50
  under F3; both labels are reported.
- **Late start.** Not collapsed, and the first epoch at MCC 0.05 or above is after epoch 15.
- **Learned.** Neither.

## 5. Predictor

- **Decision epoch.** Epoch 3 is primary; epochs 1 and 2 are reported.
- **Features (fixed here, at most six).** All are computed from the history up to the
  decision epoch:
  1. the best validation MCC so far;
  2. the largest mean class-capsule length (saturation, near 1);
  3. the difference between the two mean class-capsule lengths (near 0 when both classes
     sit at the same length);
  4. the correct-minus-incorrect margin at the decision epoch;
  5. the share of validation rows predicted as the majority predicted class (1.0 for a
     constant predictor);
  6. the relative fall of the training loss from epoch 1 to the decision epoch.
- **Candidates.** A one-feature threshold for each feature, and an L2 logistic regression
  on the six features, standardized within the development set.
- **Choice.** By cross-validation grouped by run, so that no run sits in both the fitting and
  the scoring part, because a run fixes the host, the code and the configuration
  (hypothesis 4 of the collapse proposal). The simplest candidate whose recall is within 0.05
  of the best one is kept. The operating threshold is fixed on the development set so that
  at most 2 % of the non-collapsed development fits are flagged.
- **Frozen before the held-out set is read.** Features, candidate, coefficients and threshold
  are written to a record with its hash before any history of the held-out run is opened.

## 6. Readings (fixed before any score)

- **R1, usefulness.** On the held-out run, at epoch 3, the predictor flags at least 80 % of
  the collapses and at most 2 % of the non-collapsed fits. If R1 holds, the predictor is
  proposed as an M-20f diagnostic, and an F2-style restart contract may be drafted, for the
  owner to decide.
- **R2, late starts.** The share of late starters flagged is reported apart from the other
  non-collapsed fits. If it is above 10 %, a restart rule built on the predictor is not
  proposed, because it would discard fits that escape.
- **R3, against H5.** On the held-out run, the predictor's recall at the same flag rate is
  reported next to that of the early saturated share alone (H5).
- **R4, F1 shift.** Recall and flag rate are reported apart for the F1 and the `nf1` fits
  of the held-out run, because development is mostly pre-F1.
- If R1 fails, the result is reported as such; F3 stays the remedy of record (R-756) and no
  restart rule is drafted.

## 7. Cost and execution

- **No training.** The work reads histories only, so it runs on CPU on bioserver04 (owner
  rule, 2026-12-05) and needs no release.
- **Data movement.** The histories hold metrics, not sequence rows. The pre-F1 `state.json`
  files are copied from bioserver03 and logged in `docs/provenance/` with their hashes.
- **Steps.**
  1. Draft the contract; the owner approves it.
  2. Copy the pre-F1 histories with hashes, build the development feature table, then fit and
     freeze the predictor.
  3. Compute the features of the held-out pilot once, apply the frozen predictor and read R1
     to R4.
- **Size.** 12,459 development histories, 7,147 for the sensitivity analysis and 3,285 held
  out, before duplicates are removed; minutes of CPU.
- **Order.** Step 2 must end before step 3. Nothing else waits for this work.

## 8. Questions for the owner

1. **Development set.** Recommended: the two development rows of section 3 (12,459 fits, 111
   collapses), with the G3 search trials as a sensitivity analysis only.
2. **Held-out set.** Recommended: keep the dimension pilot under the three conditions of
   section 3. The alternative is to wait for a later run without F1, but none is planned, and
   the F1 runs give almost no collapse.
3. **Acceptance.** Recommended: R1 and R2 as written. Changing them now would use what is
   known of the pilot.
4. **Use.** Recommended: a diagnostic only. F1 and F3 already remove the collapses seen so
   far, so no restart rule is drafted even if R1 and R2 hold.
5. **Contract.** Recommended: a small versioned contract that fixes sections 3 to 6, so the
   freeze before the held-out read has a hash.
