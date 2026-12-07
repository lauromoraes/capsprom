# CapsProm fold collapse: causes and fix (proposal, R-436)

Status: proposal, partly settled. The stem normalization pilot tested F1 and F5 (as N0) and
adopted F1, the vote sum over the square root of the number of primary capsules (R-485). F5
was rejected (R-485, R-496). F2 to F4 were not run. A fix that changes training needs an owner
decision and new versioned contracts; it never edits an approved contract.

## The failure

A CapsProm fit sometimes ends with best validation MCC 0: the model predicts one class for
every row, and its training loss stays at the constant predictor's level (R-434). The record
`manifests/provenance/capsule_mcc0_inventory_v1/inventory.json` lists every such fit in the
returned plans (`scripts/inventory_mcc0_fits.py`, threshold 0.05):

| Run | MCC-0 fits |
|---|---|
| LR x batch sweep (R-231) | 22 of 720 (20 on C. pneumoniae) |
| G3 screening v1 / v2 / v3 | 8 of 832 / 3 of 1,472 / 9 of 324 |
| G3 local final, inner folds of the 36 locks | 11 of 1,800 (7 datasets) |
| E15 stage-1 screening | 8 of 1,920 |
| Pilot Q v2 | 21 of 270 (mostly Q1) |
| Pilot R | 12 of 225 (R3 7) |
| G1 (CNNProm), pilots P, S v2, S v3, E15 stride screening, final-fit strategy pilot | 0 |

So the failure belongs to dynamic-routing CapsProm, it reaches the G3 locks, and the CNN
baseline does not show it.

## Hypotheses

1. **Squash saturation (main).** `DynamicRoutingCapsules` sums the coupled votes of all primary
   capsules without normalization (`src/capsprom/models/capsprom.py`, the
   `(coupling * votes).sum(dim=1)` line). With about 400 to 2,500 primary capsules the class
   capsule's pre-squash norm grows large, its norm sits near 1, and the squash gradient falls
   as `1/||s||^2`. R-397 measured this for pilot Q1 (pre-squash norm 140). In pilot R, a
   class capsule is above 0.99 after epoch 1 in 106 of 225 folds; 96 escape and 10 do not.
2. **Early stopping cuts escapes short.** Every collapsed fold of the G3 final, the sweep, and
   pilot R stops at `best_epoch + 15`: while MCC ties at 0, only a lower validation loss
   counts as progress (`src/capsprom/neural_training.py`, the `improved` rule). Some folds
   escape at epoch 26 to 30, so a patience of 15 from a plateau at MCC 0 ends some runs that
   would have escaped.
3. **Learning rate and stem scale.** The collapse is more frequent where the stem is larger at
   the same learning rate (pilot R R3, a doubled stem) and on small datasets (C. pneumoniae,
   646 rows). Larger activations mean larger votes, so this feeds hypothesis 1.
4. **Hardware order of floating-point sums.** The same lock, seed, and fold collapses on one
   GPU and not on another (pilot Q Q0 on GTX 1080 against pilot R R0 on RTX 3060, R-434). The
   seed does not fix the event across hosts; the start sits near a tipping point.

## Investigation records (no training)

Each check reads only training-row validation folds and existing artifacts.

- A. From the fold `state.json` histories on the hosts: for every inventoried fit, the
  class-capsule norms per epoch, whether it was saturated at epoch 1, and its training-loss
  curve. This separates the never-learned runs (hypothesis 1) from late collapses.
- B. From the `best.pt` of a collapsed fit and its non-collapsed neighbor (same lock, other
  seed): the median pre-squash norm `||s_j||`, the vote norms, and the number of primary
  capsules, as in R-397.
- C. Per lock: the number of primary capsules, the learning rate, and the batch size, against
  the collapse count over the G3 inner folds (36 locks x 5 folds x 10 seeds).
- D. Hypothesis 2 is read directly: how many non-collapsed folds first exceed MCC 0.05 after
  epoch 15. From the pilot R histories, a few escape at epochs 26 to 30.

## Candidate fixes (each a separate versioned arm)

- F1. **Bounded vote sum.** Divide the coupled sum by the number of primary capsules (or by
  its square root) before the squash. This changes the model, so the G3 locks would be refit
  under a new contract, not patched. Adopted with the square root (R-485); the G3 locks are
  refit under it (R-539).
- F2. **Restart rule.** If validation MCC is still 0 after k epochs (k about 10), restart the
  fit from a seed derived from the unit seed (for example seed + 1000), at most twice, and
  record each restart. The model is unchanged; the training protocol is versioned.
- F3. **Patience counted from the first nonzero MCC.** The plateau at 0 does not consume
  patience, up to the epoch cap of 50. Drafted as an exact rule in the section "F3 rule
  (draft, R-713)" below.
- F4. **Warm-up of the learning rate** over the first epochs, so the first updates do not drive
  the class capsules into saturation.

- F5. **Stem normalization.** A per-channel normalization after the first convolution, before
  the ReLU. R-441 found an inflated stem in every collapsed fold and no dead ReLU filters; see
  `specs/capsule_stem_normalization_proposal.md` (R-443). Rejected: as a fixed-scale
  normalization (N0) it raised the stem scale and added collapses (R-485, R-496).

F2 and F3 keep the architecture and the locks; F1 and F4 change what is trained. A first
pilot could compare R0 (the lock as is), F1, and F2 on the datasets with the most collapses
(C. pneumoniae, P. putida, B. amyloliquefaciens), with more seeds than three, and with the
collapse rate as its primary measure and MCC among non-collapsed folds as secondary.

## F3 rule (draft, R-713)

Status: draft for the owner. Nothing here changes an approved contract, the training engine,
or a run.

### Rule

- **Today** (`src/capsprom/neural_training.py`, `_run_training_tensors`): an epoch improves
  when its validation MCC is above the best, or equal to it with a lower validation loss.
  Otherwise `stale_epochs` grows, and the fit stops when it reaches `patience` (15), or at
  `maximum_epochs` (50).
- **F3.** The stale counter does not run while the best validation MCC is below a floor τ:
  - while `best_validation_mcc < τ`, `stale_epochs` stays at 0, and the fit runs on until it
    reaches τ or `maximum_epochs`;
  - from the first epoch with `best_validation_mcc ≥ τ`, today's rule applies unchanged;
  - the improvement test, the checkpoint kept, and the epoch cap are unchanged.
- **Floor.** τ = 0.05 (recommended), the collapse threshold of the stem normalization pilot
  and of M-20f, so F3 acts exactly on the fits that would be counted as degenerate.
  τ = 0.2, the late-start threshold (R-509), would also extend fits that leave 0.05 but stay
  weak.
- **Engine field.** `patience_floor_mcc` (null = off), absent from the state contract when
  off, as the pilot Z fields are (R-684). Earlier state hashes, the queued G3 refit v3 runs,
  and every approved contract stay valid.
- **Accuracy selection.** Fits selected by `validation_accuracy` are left out of F3.

### Evidence from the returned histories (read only, no training)

Read from the `state.json` histories already in `outputs/remote_snapshots/`:

- **G3 refit v2 (F1 at twice the lock rate, 1,800 inner fits).**
  - No fit has a best MCC below 0.2.
  - Every fit reaches 0.2 by epoch 8 (median 2, 99th percentile 7).
  - So F3 would change no fit at either floor. Its 133 late starts (R-576) end by epoch 8,
    well inside the patience of 15.
- **F1 learning-rate pilot (900 fits).** Every fit reaches 0.2 by epoch 9. F3 would change
  nothing there either.
- **Residual block pilot v2 (198 fits, F1 on the class capsules, with stem growth and
  primary saturation in the variants; R-647, R-706).**
  - All 16 collapsed fits were stopped by patience, after 17 to 37 epochs, with best epochs
    2 to 22.
  - 53 other fits first reached 0.05 after epoch 15, at epochs 16 to 48 (median 23). They
    escaped only because a lower validation loss at MCC 0 reset the counter.
  - So, where the plateau exists, escapes after it are common, and the collapsed fits were
    cut short at least 13 epochs before the cap.
- **Runs without F1, on bioserver03 (owner answer 3, R-713).** A read-only count, script
  `/mnt/nupeb/dprom/ops/f3_count/f3_count.py` (`96acfe61…`), output `result.jsonl` beside
  it. It covers the stem normalization pilot arms without F1, G3 screening v1 to v3, pilot
  Q v2, and pilot R: 3,924 fits in all.
  - 271 of the 272 collapses were stopped by patience, after 16 to 35 epochs.
  - 115 other fits first reached 0.05 after epoch 15, at epochs 16 to 49.
  - Per run, as collapses stopped by patience (of all collapses), then late escapes:
    - stem normalization pilot: 218 of 219, then 34;
    - G3 screening v1, v2 and v3: 8 of 8, 3 of 3, 9 of 9, then 18, 44 and 4;
    - pilot Q v2: 21 of 21, then 5;
    - pilot R: 12 of 12, then 10.
  - Not counted: the G3 local study v1 and the symmetry pilot, whose state files differ.
    The symmetry pilot runs under F1 anyway. The learning-rate by batch sweep and G3 local
    final v1 are not on bioserver03.

### Scope (proposed)

- **Not the G3 locks.** Under F1 at twice the rate, F3 is a no-op on the returned histories,
  so G3 v2 and v3 need no new version for it.
- **Not the reference configuration (E5).** Its primary form reproduces the published
  training, patience included (M-20d).
- **New contracts where the plateau is seen:** models with unbounded primary or stem scale,
  and arms outside F1:
  - the primary-scale pilot (R-706);
  - later residual-block contracts;
  - PGCaps (R-690, R-709);
  - normalized-pooling arms outside the lock dimensions (M-20c).
- **Final fits.** These run a fixed epoch count (rule A), so F3 applies only to the inner
  folds. A late escape moves one fold's best epoch later. The lower median of five folds
  (rule A) absorbs one such fold.

### Test (proposed, smallest first)

1. **Exact counterfactual, no new compute beyond the extension.** The 16 collapsed residual
   v2 fits are resumed from their `latest` checkpoints with F3 at τ = 0.05, up to epoch 50.
   - The first 17 to 37 epochs are identical by construction, so every difference comes
     from the extension.
   - This needs those checkpoints. They sit on homegpu01 (deletion pending, R-647), which
     takes no jobs now (owner, 2026-12-06). Copying them to bioserver03 would need resume
     on another GPU, where only the extension differs.
2. **Otherwise, F3 as a secondary arm.** It would run next to the anchor in the
   primary-scale pilot (R-706): the anchor and its F3 twin share seeds and folds, and both
   the collapse count and the median paired MCC are read.

### Decision rule (proposed)

- Adopt F3 for the scope above if both hold:
  - it turns at least a quarter of the collapses into fits with best MCC ≥ 0.05;
  - the paired median MCC of the fits that did not collapse moves by no more than 0.01.
- Drop it if no collapse escapes by epoch 50.
- Cost: at most 50 epochs per collapsed fit. On residual v2 that is at most 33 extra epochs
  for each of 16 fits.

### Owner answers (2026-12-06, R-713)

1. The floor is τ = 0.05.
2. The test is F3 as a secondary arm in the primary-scale pilot (R-706). The residual v2
   resume is not used while homegpu01 takes no jobs. The primary-scale proposal and its
   contract need the F3 twin added before approval.
3. The read-only count on bioserver03 was run; see the evidence above.

F3 stays a draft until that pilot reads out. The engine field is written only with the
pilot's code.

### Readout and owner decision (R-754, R-756)

- **Readout (R-754).** In the primary-scale pilot the anchor `identity_start-b2` had one
  collapse (s47, *C. pneumoniae*). Its F3 twin escaped it, and the other fits did not move
  (median shift 0.0). Rule 7 reads "adopted for its scope". The evidence is one collapse.
- **Owner decision (2026-12-07, R-756).** F3 at τ = 0.05 is adopted for later
  residual-block contracts. The other items of the proposed scope (PGCaps, normalized-pooling
  arms outside the lock dimensions, other models with unbounded primary or stem scale) stay
  proposed. The G3 locks and the reference configuration (E5) stay out, as above.
- **F3 counterfactual (R-749).** Its design was approved before this readout. It would test
  F3 on the 16 collapsed residual v2 fits, a larger sample than the single collapse here;
  whether it still runs is the owner's call.

## Consequences already visible

- Pilot comparisons with 3 seeds are dominated by collapses: one collapse moves a seed mean by
  about 0.16 (R-434). Future pilots should report the collapse rate as its own measure.
- The 11 collapsed inner folds of the G3 final are inside the lock search history, not the
  final fits; whether the final fits themselves collapsed is a question for check A.
