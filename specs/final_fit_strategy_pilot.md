# Final-Fit Strategy Pilot

## Status and scope

The design was approved by the owner on 2026-11-14 (logs R-174 and R-175).
Execution stays blocked.
The machine-readable contract is `configs/final_fit_strategy_pilot_v1.yaml`,
with every gate false and no state file. Nothing in this document has run. It
changes no build, partition, contract, or run.

The pilot is exploratory. Its only output is a recommendation for the
`final_fit` rule. That rule is part of `configs/prokaryotic_orig_common_training_v1.yaml`
(`fixed_selected_epoch_on_all_training_rows`) and of the fine-tuning protocol
of R-163 (point 3). Any change to it goes into a successor contract, approved
by the owner before any definitive run.

## 1. Question

After inner-fold selection, which way of producing the evaluated model gives
the best and most stable out-of-sample performance at an acceptable cost?

| Strategy | Model evaluated | Uses validation data in the final model? |
| --- | --- | --- |
| **A. Refit, fixed epoch** (current rule) | one model trained on all training rows for the lower-median fold best epoch | no; the epoch comes from the folds |
| **B. Refit with holdout** | one model trained on the training rows minus a grouped holdout, early-stopped on that holdout (best checkpoint by MCC) | yes, the holdout |
| **C. Fold ensemble** | the best checkpoints of the inner-fold models, with their probabilities averaged | yes; each member was early-stopped on its own validation fold |

C needs no extra training: the runner already saves the best checkpoint of
every fold job (`src/capsprom/neural_training.py`, `_save_checkpoint_atomic`).
It also removes the refit job.

## 2. No test data

No test partition is opened, read, or scored. The pilot evaluates on a
**pilot block** taken from the training partition:

- the existing inner folds (homology-grouped, stratified, seed 42) of train(D)
  are reused;
- for each outer rotation k = 1..5, fold k is the pilot block, and the other
  four folds form the pilot training set;
- inner selection inside a rotation is a 4-fold cross-validation over those
  four folds.

Groups are never split, because folds are unions of homology groups. This is a
declared deviation from the five inner folds of the contracts. C then
averages 4 members in the pilot and 5 in real use. A and B fit on 80% of
train(D) in the pilot and on 100% in real use. The comparison holds the
deviation equal across A, B, and C.

## 3. Procedure, per dataset × model × seed × rotation k

1. Run 4 inner fold jobs on the pilot training set, with the established
   training rules (MCC selection, patience 15, maximum 50 epochs, best and
   latest checkpoints).
2. **A.** Refit on the pilot training set for the lower-median best epoch of
   the 4 jobs.
3. **B.** Split the pilot training set into a holdout of whole homology
   groups, stratified by label, at fraction h, with seed `seed + 1000·k`.
   Train on the rest with early stopping on the holdout, and keep the best
   checkpoint.
4. **C.** Average the predicted probabilities of the 4 best checkpoints of
   step 1.
5. Score A, B, and C on pilot block k, using threshold 0.5 on the probability
   (C: on the mean probability).

## 4. Measures

- **Primary:** MCC on the pilot block.
- **Secondary:**
  - AUPRC;
  - Brier score and calibration slope;
  - between-seed standard deviation of MCC, as a measure of stability;
  - GPU time per strategy.

Paired differences B − A and C − A are computed per (dataset, model, seed,
rotation). They are aggregated first over rotations and seeds within a
dataset, then summarized across datasets with the median and a bootstrap
interval over homology groups.

## 5. Decision rule (fixed before the pilot runs)

The thresholds are proposals for the owner (contract `decision.proposed`).

- **Adopt C** if the median paired MCC difference C − A is at least −δ
  (non-inferiority, δ = 0.01) in every pilot dataset and for both models.
  C saves the refit, and it is at least as stable when the between-seed SD is
  not larger.
- **Adopt B** only if B − A exceeds +δ in the median across datasets and is
  non-negative in every dataset. Otherwise B is dropped, because it trains on
  less data and adds a split seed.
- **Otherwise keep A.**
- Ties go to the cheaper rule, which is C, then A.

## 6. Pilot datasets and models (proposed)

Three datasets that cover the size range:

- a small CDBProm dataset;
- CNNProm *E. coli*, the existing pilot dataset;
- one large iPro-MP dataset.

Both CapsProm, in the locked pilot configuration, and CNNProm, with its
Table 2 or usual architecture, are run with 3 seeds. Holdout fractions
h ∈ {0.10, 0.20}.

Every run is on bioserver03, on the GPU (owner, R-175). CNNProm *E. coli*
panels derive from RegulonDB. As in R-152 and R-172, only its
training-partition panels go to the host, never an acquired RegulonDB file
(`docs/regulondb_license_compliance.md`).

## 7. Cost (estimate, not measured)

Per dataset, model, seed, and rotation, the pilot runs:

- 4 fold jobs;
- 1 refit for A;
- 1 fit for each value of h in B;
- 4 inferences for C.

With 3 datasets × 2 models × 3 seeds × 5 rotations, that is 90 units of 7
fits each, or 630 fits. Most of them are small (pilot-sized folds).

## 8. Limitations

- The pilot block is training data, so the pilot answers a model-building
  question and says nothing about test performance.
- Three datasets may not represent all 36; the rule is reported with this
  caveat.
- The results are exploratory and are never used to select a model
  configuration, only the final-fit rule.
