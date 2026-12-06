# Label-noise pilot (pilot Z, lever X5; proposal)

## Status

Drafted 2026-12-05 at the owner's request ("Comece o X5: tratamento do ruído de rótulo"),
lever X5 of `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` section 2.3.
The owner accepted the five recommendations of section 8 on 2026-12-05 ("Aceito as cinco",
R-684). The contract `configs/modeling_pilot_z_v1.yaml` follows them and was approved on
2026-12-05 (R-685); its gates stay closed until a release opens training.

## 1. Question

Does a noise-robust training loss raise the inner-validation MCC of the G3 lock on the iPro-MP
sets with many suspect labels, without costing the clean sets?

## 2. Evidence

- **Suspect labels.** Low-MCC iPro-MP sets have 4 to 30 times more suspect labels than high-MCC
  ones under confident learning on classical out-of-fold scores (F-227, R-454): suspect
  negatives / positives 13.9% / 23.6% in iPro-MP 15, 8.5 / 12.7 in 02, 9.3 / 15.2 in 10,
  9.4 / 20.2 in 17, at most 2.0 / 5.1 in the controls 01, 09, 11. Intergenic negatives are
  over-represented among suspect negatives.
- **Biology of the suspects.** Suspect positives lack the σ70 −10 box that non-suspect
  positives carry, and internal TSSs are enriched among them (F-228, R-484).
- **Averaging helps exactly there.** The ten-seed ensemble of the G3 refit v2 gains +0.010 to
  +0.016 on iPro-MP 02, 10, 15, 16, 17 and about zero elsewhere (R-670).
- **Ceiling.** Every architecture pilot sits at 0.38 to 0.42 on iPro-MP 15 (R-655).

Confident learning cannot separate label noise from a weak model (F-227), so this pilot tests
the consequence rather than the cause: if the noise is real, a loss that tolerates it should
help the noisy sets and leave the clean ones alone.

## 3. Setting

- **Model and training.** The G3 lock of each dataset under the G3 refit v2 training (F1, twice
  the lock's rate, Adam, patience 15, at most 50 epochs), five inner folds of training contract
  v2, epoch chosen on validation MCC with the original labels.
- **Datasets (7).** Noisy: iPro-MP 02 *B. japonicum*, 10 *E. coli* K-12, 15 *P. putida*,
  17 *S. meliloti*. Clean controls: iPro-MP 01 *A. baumannii*, 09 *C. glutamicum*,
  11 *H. volcanii*. The split follows F-227, which was fixed before this pilot.
- **Seeds.** 13, 29, 42 (the first three run seeds of the refit).
- **Validation.** Unchanged: original labels, unweighted, every row. The robust loss acts on
  training rows only.

## 4. Arms

Each arm changes the training loss only, with one predeclared value (no tuning).

| Arm | Change | Literature | Value |
| --- | --- | --- | --- |
| Z0 | anchor: the G3 refit v2 inner folds as run | — | — |
| Z1 | label smoothing for the margin loss: per row, (1 − ε) · loss(y) + ε · loss(1 − y) | Szegedy et al. 2016; Müller, Kornblith and Hinton 2019 | ε = 0.1 |
| Z2 | small-loss trimming: from epoch 6, each batch drops its r highest-loss rows from the loss | the small-loss selection of co-teaching (Han et al. 2018), without the peer network | r = 10% |
| Z3 | PU-style weighting: intergenic negatives weigh w in the loss, positives and CDS negatives 1 | positive-unlabeled learning (Elkan and Noto 2008; Kiryo et al. 2017), read as a prior on unannotated promoters among intergenic windows | w = 0.5 |

- **Z0 reuse.** The 105 anchor fold results are taken from the G3 refit v2 plan (seeds 13, 29,
  42), not rerun. Before any new fit, the runner reruns one anchor job (iPro-MP 01, seed 13,
  fold 0) on the pilot's host; its best epoch and best validation MCC must equal the plan's
  within 1e-12, or the run stops (the check of pilot V, R-658).
- **Code hook.** The training engine already weighs rows in the margin loss for pilot V
  (`negative_class_weight`, R-658). Z3 needs the row's negative family in the training batch;
  Z1 and Z2 need a per-row loss. All three keep the default path unchanged when off.
- **Out of scope, deferred.** Co-teaching with two networks, the non-negative PU risk (nnPU),
  bootstrapping targets, and relabeling. Each is heavier and is worth running only if a simple
  arm moves the noisy sets.

## 5. Size and cost

7 datasets × 3 new arms × 3 seeds × 5 folds = 315 fits, plus one check job. The noisy sets are
large (about 15,000 to 35,000 training rows), so most of the time goes there: about 4 to 8 h on
one GPU, rough. bioserver03 is queued (content-pooling stage 2, then the T0 dimension search,
then the G3 refit v3 epoch stage, R-668, R-671); homegpu01 is planned for pilot V.

## 6. Readout

- **Estimate.** Per (dataset, arm), the median over seeds of the paired difference (Zk − Z0) of
  the five-fold mean best validation MCC.
- **Rule (δ = 0.01), per arm.** Helps when the difference is at least +δ on at least two of the
  four noisy sets and not below −δ on any of the seven, with no more collapsed folds (best
  validation MCC below 0.05) than Z0 in any dataset.
- **Descriptive.** Per negative family, the false-positive rate on intergenic and CDS
  validation negatives, and positive recall; best epochs and late starts; the seed SD.
- **Reading limits.** Validation labels carry the same noise, so a model that ignores wrong
  labels can lose MCC on them; a null is therefore weaker evidence than a gain. Three seeds and
  one value per arm give little power near δ. A positive arm supports only a contract on all 36
  datasets.

## 7. Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| The suspects are hard true examples, not noise | Z2 drops the most informative rows; the clean sets lose | clean controls in the rule; one moderate r |
| Z3 shifts the effective class balance | more false positives on intergenic windows | family false-positive rates reported; one moderate w |
| Label smoothing caps the capsule lengths | slower symmetry breaking (R-509, R-593) | late starts reported; SB2 is available in a successor |
| Noisy validation labels hide a real gain | false null | read with the X1 averaging result (R-670); a clean-subset reading needs an independent label source, not the F-227 suspects (circular) |
| Forking paths: datasets chosen from earlier results | optimistic reading | F-227 fixed the split before; the rule includes the clean sets |

## 8. Owner decisions

Answered 2026-12-05 ("Aceito as cinco", R-684): each decision takes its recommended option.

- D1. Arms: Z1, Z2, Z3 as above (recommended), or a subset.
- D2. Datasets: the four noisy and three clean iPro-MP sets (recommended), or add iPro-MP 16,
  which gained +0.010 under the ensemble (R-670) but is not in F-227.
- D3. Anchor: reuse the G3 refit v2 inner folds with the one-job equivalence check
  (recommended), or rerun Z0 under the refit v3 training (with SB2), which adds 105 fits.
- D4. Seeds: three (recommended for cost), or five as pilots U, V, W.
- D5. Host: bioserver03 in the queue after the G3 refit v3 epoch stage (recommended), or
  homegpu01 after pilot V.

## 9. References

- Szegedy et al. 2016. Rethinking the Inception architecture for computer vision. CVPR.
- Müller, Kornblith and Hinton 2019. When does label smoothing help? NeurIPS.
- Han et al. 2018. Co-teaching: robust training of deep neural networks with extremely noisy
  labels. NeurIPS.
- Elkan and Noto 2008. Learning classifiers from only positive and unlabeled data. KDD.
- Kiryo et al. 2017. Positive-unlabeled learning with non-negative risk estimator. NeurIPS.
- Northcutt, Jiang and Chuang 2021. Confident learning: estimating uncertainty in dataset
  labels. JAIR.
- Song et al. 2022. Learning from noisy labels with deep neural networks: a survey. IEEE TNNLS.
