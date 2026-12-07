# Early Predictor of CapsProm Fit Collapse (proposal)

## Status

Drafted 2026-12-07 (log R-781) at the owner's request, after the primary-scale pilot readout
(R-754, R-756). It has no contract, code, or run. Nothing approved or authorized changes
because of this draft. Each question of section 8 has a recommended answer for the owner to
accept or change.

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
  1,800 inner fits (v2) and 2,160 (v3); the F1 rate pilot has none in 900. The F1-era
  collapses on the workstation are the 16 of the residual v2 and 1 of the primary-scale
  pilot.
- **The dynamic-routing capsule dimension pilot tests one feature.** Its H5 says that the
  saturated class-capsule share in the first five epochs predicts both late start and
  collapse, read as an AUC (R-699, R-746). It is running on bioserver03 since
  2026-12-07T04:31Z. Its sub-grid without F1 (`nf1`) should collapse more often than any
  F1-era run.

## 3. Data

Every returned fit `state.json` holds a per-epoch history. Besides the losses and the
validation MCC, it holds, for the validation fold, the mean length of each class capsule
(`validation_capsule_0_norm_mean`, `validation_capsule_1_norm_mean`), the mean margin between
the correct and the incorrect class capsule (`validation_correct_minus_incorrect_mean`), and
the confusion counts. So a predictor built on the history needs no new instrumentation and
applies to every past run.

| Set | Runs | Collapses | Where |
| --- | --- | --- | --- |
| Development, pre-F1 | G3 screening v1 to v3, LR x batch sweep, G3 local final v1 inner folds, E15 stage 1, pilots Q v2 and R | 94 in the inventory (`capsule_mcc0_inventory_v1`) | fold `state.json` on the hosts; availability not checked |
| Development, F1 era | residual pilot v2, primary-scale pilot, G3 local final v2 and v3, F1 rate pilot, dropout pilot | 17, with 68 late starts | `outputs/remote_snapshots/` (5,301 fits with history) |
| Held out | dynamic-routing capsule dimension pilot | unknown until it returns | bioserver03, running |

The F3 counterfactual (R-779) is not a separate set: its fits share epochs 1 to 3 with the
residual v2 fits they resume, so only their labels can change (section 4).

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
- **Data movement.** The histories hold metrics, not sequence rows, so no RegulonDB-derived
  row moves. Copying pre-F1 `state.json` files from the hosts is logged in
  `docs/provenance/` with their hashes.
- **Steps.**
  1. Inventory which pre-F1 fold histories still exist on the hosts (no copy yet).
  2. Copy the found histories with hashes; build the feature table; fit and freeze the
     predictor on development.
  3. After the dimension pilot returns, read its histories once and apply the frozen
     predictor.
- **Size.** About 12,900 development histories at most (7,563 pre-F1, 5,301 F1 era); minutes of CPU.
- **Timing constraint.** Step 2 must end before step 3. The dimension pilot's own readout,
  including H5, does not wait for this work.

## 8. Questions for the owner

1. **Development set.** Recommended: the pre-F1 runs of the inventory, if their histories
   still exist, plus the F1-era runs on the workstation. Without the pre-F1 histories, the
   development set has 17 collapses in two runs, and the predictor would be descriptive only.
2. **Held-out set.** Recommended: the dimension pilot, read once after the predictor is
   frozen. The alternative is to fit on everything and report cross-validation only, which
   leaves no independent test of the predictor.
3. **Acceptance.** Recommended: R1 as written (80 % of collapses flagged at epoch 3 with at
   most 2 % false flags), with R2 as a guard for any restart rule.
4. **Use.** Recommended: a diagnostic first. A restart rule only through its own contract,
   after R1 and R2.
5. **Contract.** Recommended: a small versioned contract that fixes sections 3 to 6, so the
   freeze before the held-out read has a hash.
