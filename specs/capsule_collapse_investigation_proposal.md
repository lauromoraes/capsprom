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
  patience, up to the epoch cap of 50.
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

## Consequences already visible

- Pilot comparisons with 3 seeds are dominated by collapses: one collapse moves a seed mean by
  about 0.16 (R-434). Future pilots should report the collapse rate as its own measure.
- The 11 collapsed inner folds of the G3 final are inside the lock search history, not the
  final fits; whether the final fits themselves collapsed is a question for check A.
