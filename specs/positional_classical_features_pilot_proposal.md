# Positional Features for the Classical Baselines (proposal, the positional-feature pilot, PF)

## Status

Drafted 2026-12-13 at the owner's request (side chat of the Experiments session). On
2026-12-13 the owner chose to start with the recon pilot trio ("Primeiro o trio"), so the
pilot has two stages (section 4), and then approved the rule and the name of section 10
("Sim, aprovo"). The stage 1 contract
(`configs/positional_classical_features_pilot_v1.yaml`) was approved on 2026-12-14 (R-948). Its
grid ran on 2026-12-14 under release v1 and is read in R-949: one-hot passes the stage 1 rule
for both models in both conditions. On 2026-12-15 the owner asked for the stage 2 contract
("Sim, redija") and approved it the same day ("Aprovo, redija"):
`configs/positional_classical_features_pilot_v2.yaml` (R-963), with its grid release drafted and
its gate closed. On 2026-12-15 the owner authorized that release ("Sim, autorizo", R-971), in the
conversation of the FeatureLab session, which took the pilot over from the session that drafted
stages 1 and 2. The stage 2 grid ran on bioserver04 under that authorization on 2026-12-15, exit
code 0 with all 25,920 fold fits, and its readings P1 to P5 of section 6 are reported under the
cluster rule in R-990. Nothing of stage 2 read a test partition, and the pilot selects nothing.

On 2026-12-16 the owner asked for the search grid to be widened for the positional arms, because
the stage 2 selections put them on the grid boundary far more often than PF0 (section 5), so the
pilot has a third stage. `configs/positional_classical_features_pilot_v3.yaml` was drafted that
day and approved by the owner the same day ("Sim, aprovo"), with its grid release drafted and
both of its own gates closed. Stage 3 changes the grid and nothing else: stages 1 and 2 keep
their contracts, their ledgers and their readouts, and the three are reported as the same
contrasts under different search spaces. Nothing of stage 3 has run.

## 1. Question

The classical baselines (G0) read global 3-mer frequencies, GC content, and GC skew. None of
these features says *where* in the window a base or a motif is. The neural models read the
one-hot sequence, so a comparison of G3 or G1 with G0 mixes two differences: the input
(position-aware or not) and the model.

This pilot asks: **how much do logistic regression and XGBoost gain when their features carry
position, and does the gain hold against genomic GC-matched negatives?**

It is descriptive. It selects nothing for G0, G3, or any confirmatory contrast, reads inner
validation folds only, and does not replace the approved G0.

## 2. What is known

### In this project

- **The gap is large on inner folds.** G3 lock minus best G0 member, inner MCC, 30 primary
  datasets of `orig-common-v1`: median +0.336 (R-364).
- **G0 loses far more than the neural models on the genomic panel.** From the
  `orig-common-v1` to the `recon` test panel, the median dataset MCC goes from 0.440 to 0.173
  for G0, from 0.823 to 0.782 for G3, and from 0.798 to 0.731 for G1 (R-857, R-860). Those
  models were all trained on `orig-common-v1`.
- **One-hot helped logistic regression on the inherited negatives only.** Mean AUROC over 13
  datasets, grouped folds, no test: 0.919 with one-hot against 0.857 with 1- to 4-mers on the
  source negatives, 0.837 against 0.834 on the published DeePromoter negatives, and 0.731
  against 0.722 on self-composition substitutes (R-582). The log attributes part of the first
  gain to position-specific composition of opposite-strand CDS windows, but only 2 of the 13
  datasets have such negatives (`specs/negative_control_protocol_v2.md`, "The source panel is
  not one condition").
- **Position does not close the gap by itself.** In the same setting CNNProm reached 0.966 on
  the source negatives against 0.916 for one-hot logistic regression, and 0.840 against 0.730
  on the self-composition substitutes (R-721).

The genomic GC-matched condition was never tested with positional classical features. Two of
the rounds above point in opposite directions for it: the substitution negatives predict
almost no gain, the test-panel drop of G0 leaves room for a large one.

### In the literature

Targeted search, not systematic (`docs/literature_pending.md`, "Targeted check: positional
features and ensembles for classical models (2026-12-13)").

| Source | Read | Positional against global k-mer features |
| --- | --- | --- |
| Abbas et al. 2015, 10.1371/journal.pone.0119721 | full text | Naive Bayes, *E. coli* σ70, 81 nt, independent tests: mean AUC 0.82 against 0.69; 0.89 against 0.88 on coding negatives |
| Promotech 2021, 10.1186/s13059-021-02514-9 | full text | Random forest, 40 nt: AUPRC 0.802 against 0.593 on held-out data; 0.720 against 0.732 on four unseen species |
| iPro70-FMWin 2019, 10.1007/s00438-018-1487-5 | abstract only | Multi-window features, the closest precedent of arm PF2; the abstract gives no comparison with global k-mers |

The 4-mer Naive Bayes of Abbas et al. was the authors' example of a poor model, so their
average gain may overstate a typical one. None of the sources consulted uses homology-grouped
partitions or GC-matched genomic negatives. The iPro70-FMWin PDF must be read before the
thesis cites it.

## 3. Arms

Logistic regression and XGBoost run in every arm.

| Arm | Features | Values at 81 nt |
| --- | --- | --- |
| PF0 | Current G0 input: global 3-mer frequencies, GC content, GC skew | 66 |
| PF1 | One-hot sequence (R1), flattened | 324 |
| PF2 | 3-mer frequencies in 9 sub-windows of 17 nt, step 8 | 576 |
| PF3 | PF0 and PF1 concatenated | 390 |

- **PF1** gives the exact position, with no motif: each position contributes on its own in
  logistic regression, and XGBoost can combine positions.
- **PF2** gives motifs at an approximate position, so it tolerates the shift of an element by
  a few bases. The nine windows start at −60, −52, −44, −36, −28, −20, −12, −4, and +4
  relative to the TSS, cover the 81 nt exactly, and leave no 3-mer out. The window from −44 to
  −28 holds the usual −35 element and the one from −20 to −4 the −10 element.
- **PF3** tests whether composition and position add to each other.

The sub-window geometry is fixed here, from the window length alone, and is not searched.

Left out:

- **Position-specific trinucleotide propensity (PSTNP).** It is computed from the labels, so
  it must be refitted inside each training fold. PF1 gives position without the labels. That
  published values may be inflated by label leakage is an inference from the method; no source
  documenting it was found.
- **−35/−10 position weight matrices with the spacer.** They bring an external *E. coli* σ70
  prior that does not fit the 36 organisms equally, and no controlled comparison was found.
- **Ensembles.** See section 9.

## 4. Data

- **Stage 1, the trio (chosen by the owner).** The recon pilot trio (R-449), with training
  rows in `orig-common-v1` and `recon`: CDBProm *C. pneumoniae* (646 and 642), CDBProm
  *S.* Typhimurium (1,564 and 1,570), and iPro-MP 15 *P. putida* KT2440 (16,477 and 10,972).
  It holds no RegulonDB-derived rows. Its inherited negatives are not one condition: a
  downstream window per positive in the two CDBProm datasets, and a CDS and an intergenic
  window per positive in *P. putida*. Every `orig-common-v1` reading names the construction.
- **Stage 2, the 36 prokaryotic datasets.** Only by a separate decision of the owner after the
  stage 1 readout, under its own contract. The 30 primary datasets (24 dependency clusters)
  carry the reading; the 6 sensitivity ones are reported apart. If anything in sections 3, 5,
  or 6 changes after stage 1, the trio is left out of the stage 2 reading, because it shaped
  the change.
- **Two conditions, each with its own models:** `orig-common-v1`
  (`configs/prokaryotic_orig_common_training_v2.yaml`) and `recon`
  (`configs/prokaryotic_recon_training_v1.yaml`), training files and fold manifests only,
  checked by hash against their materialization records.
- **Folds.** The five homology-grouped inner folds of each contract. The `recon` positives
  keep their `orig-common-v1` group and partition, and each control takes its positive's.
- **Test partitions are never opened.**

## 5. Models and search

As in `configs/g0_local_grid_v2.yaml`, with the same budget in every arm. Stages 1 and 2 ran the
G0 grid; stage 3 widens it, and in every stage all four arms share one search space, so the
comparison is between feature sets and never between search spaces.

- Logistic regression: standardized inside each fit, liblinear, balanced classes,
  C ∈ {0.0001, 0.001, 0.01, 0.1, 1, 10}; stage 3 adds 0.000001 and 0.00001.
- XGBoost: depth {3, 4, 6} × trees {300, 600} × learning rate {0.05, 0.1}, fixed values
  unchanged; stage 3 adds depth 8 and 1000 trees, a full regular cross.
- Seed 42. 18 configurations per dataset, condition, and arm in stages 1 and 2; 32 in stage 3.

**Why stage 3 widens it.** Measured on the stage 2 ledger, over the 360 fold selections of each
arm and family (36 datasets, 2 conditions, 5 folds): XGBoost took the corner of its grid, depth 6
with 600 trees, in 188 of 360 selections for PF1, 187 for PF3 and 178 for PF2, against 24 of 360
for PF0; logistic regression took one of the two smallest penalties in 208 of 360 for PF1 and 190
for PF3, against 71 for PF0. A gain read under a ceiling that binds one arm and not the other
understates the arm that is pinned, so the stage 2 contrasts are read against an unequal ceiling.
Widening does not presume the gains grow; it removes the asymmetry.

**Choosing the configuration without reading it on the same fold.** The G0 criterion is the
best mean over the five folds, which is optimistic as a performance reading. Here, for each
held-out fold *k*, the configuration with the highest mean MCC over the other four folds is
chosen, and its score on fold *k* is the one read. The arm's value is the mean of the five
readings. This needs no extra fit. It is not a full nested validation, because fold *k* is in
the training rows of the fits that chose the configuration; the remaining optimism applies to
every arm under the same budget. Ties go to the cheaper configuration, then to the grid order.

Each fold fit stores MCC at threshold 0.5 and AUROC.

## 6. Predeclared readings

No p-value in either stage. Logistic regression and XGBoost are read apart; the conditions are
read apart and their MCC values are not compared with each other, because their class ratios
can differ (`recon` is one to one).

**Rule, stage 1.** The pilot rule of `specs/consolidation_pilot_proposal.md` with δ = 0.01:
an arm helps when its gain is at least +δ on two of the three datasets and below −δ on none.
The five fold differences are listed for each dataset. Three datasets support no interval
over organisms, so stage 1 gives a direction, not an estimate for the 36.

**Rule, stage 2.** The median within each dependency cluster, then the median over the 24
clusters, with a 95% cluster bootstrap interval. An arm helps when the median is at least 0.01
and the interval excludes zero.

- **P1, primary: does exact position help against genomic negatives?** PF1 − PF0 on `recon`,
  MCC, with AUROC beside it.
- **P2: the same contrast on `orig-common-v1`.** If it helps there and not on `recon`, the
  gain came from properties of the inherited negatives, as R-582 suggests.
- **P3: the form of the position.** PF2 − PF1 and PF3 − PF1, in both conditions, same rule.
- **P4: transfer of the representation.** The models trained on `orig-common-v1` without fold
  *k* also score fold *k* of `recon`. The drop in AUROC from one panel to the other, cut to
  their shared positives, is compared between PF1 and PF0. A smaller drop for PF1 supports the
  reading that the loss of G0 in R-857 came from features blind to position.
- **P5: share of the gap.** On `orig-common-v1` only, (arm − PF0) / (network − PF0) per
  dataset, for the G3 lock and for G1 on the same folds. It is an approximate figure: the
  network scores are taken at the best epoch of the same fold, and G3 had a larger search, so
  both make the gap look larger. It is not computed on `recon`, where no network has
  inner-fold scores for the 36 datasets, nor on a dataset whose gap is below 0.01.

| Outcome | What it would support |
| --- | --- |
| P1 holds, large share in P5 | Much of the advantage over G0 comes from the input; the thesis must say so beside E5 |
| P1 holds, small share | Position matters, and most of the advantage needs more than independent positions |
| P1 fails, P2 holds | Positional gain is a property of the inherited negatives |
| Both fail | The advantage over G0 does not come from position as these features express it |

These outcomes are read in full only in stage 2. Stage 1 informs the owner's decision on
stage 2 and closes nothing by itself: a failed P1 on three datasets is not evidence that
position does not help on the others.

None of these isolates the architecture: the networks also learn motifs, use more parameters,
and had other search budgets. The contrast that isolates the capsules stays G3 against G2a
(E4).

## 7. Limits declared in advance

- **The motivation uses known test results.** The G0 and neural scores on both test panels
  were seen before this draft (R-857, R-860). The pilot is therefore a later, exploratory
  addition, outside every Holm family, and is reported as such whatever it finds.
- **Unannotated promoters** among the genomic controls lower every `recon` score.
- **Small datasets.** In stage 1, *C. pneumoniae* has about 130 rows per fold, so a difference
  of 0.01 MCC there is within the noise of a fold. In stage 2, the smallest training files have
  about 160 rows, fewer than the features of PF1 to PF3. The grid's strong regularization is
  meant for this; results are also listed against dataset size.
- **XGBoost has one seed.** Differences near 0.01 in it are read with that in mind.

## 8. Cost and execution

- **Fits.** Datasets × 2 conditions × 4 arms × configurations × 5 folds: 2,160 in stage 1
  (720 logistic regression, 1,440 XGBoost) and 25,920 for the 36 datasets at 18 configurations;
  46,080 in stage 3, whose grid holds 32. P4 adds scoring, not fits.
- **Time.** The G0 grids took at most minutes with 66 features (2,880 fits in 0.11 h, R-364).
  With random sequences of the trio's smallest and largest training sizes, one fit of PF1 or
  PF2 took 0.01 to 2.8 s on bioserver04 (2026-12-13), so stage 1 should take roughly half an
  hour. It records the time per fit and gives the estimate for stage 2.
- **Host.** bioserver04, CPU. The `recon` training files and fold manifests are copied from
  bioserver03 and checked against the materialization record; no test file is copied. The RegulonDB-derived rows of stage 2 may be stored there (R-884).
- **Code.** Sub-windows in the 3-mer encoder of `capsprom.features`, and the runner
  `src/capsprom/positional_pilot.py` with `scripts/run_positional_pilot.py`, which reuses the
  G0 grid. Tests in `tests/test_positional_pilot.py`.
- **Checks before the readout.** The fold and exact-sequence check of P4 already passes on the
  trio (read-only, training rows, bioserver04, 2026-12-13).
  - PF0 on `orig-common-v1` reproduces the fold MCCs of the G0 ledgers exactly (v2 for
    logistic regression, `a377224a…`; v1 for XGBoost, `9727dc22…`). From stage 3 the check
    covers the configurations the grid shares with those ledgers, 18 of its 32, all 36 datasets
    and so the same 648 trials as stage 2; the configurations the G0 grid never ran are skipped
    by `check_reference`, which still requires every G0 trial of the pilot's own datasets to be
    matched, so a wider grid cannot pass by reproducing less of the reference.
  - For P4, each `recon` positive keeps its `orig-common-v1` fold, and no `recon` sequence of
    fold *k* occurs in the `orig-common-v1` training rows used to score it; the runner stops
    otherwise. Homology needs no new check: the `recon` build already replaced every control
    linked by alignment, Hamming distance, or genomic overlap to a native record of another
    partition (`specs/negative_control_protocol_v2.md`).
- **State.** New contract and state path; atomic ledger after each fit; its own MLflow store.

## 9. Out of scope

- Any change to G0, its locks, its final fits, or its test reports.
- Final fits and test scoring of the new arms. If P1 holds and the owner wants a positional
  classical model on the test panels, that needs a successor contract, declared as a later
  addition.
- Ensembles. Worth a separate proposal only if arms prove complementary: a k-mer model
  combined with a positional one, with stacking weights fitted on out-of-fold scores that
  respect the homology groups. The evidence found is small (AUC 0.84 against 0.82 for the best
  single model, Abbas et al. 2015).
- The 251-nt eukaryotic datasets.

## 10. Questions for the owner

1. **Datasets.** Answered 2026-12-13: the recon pilot trio first; the 36 by a later decision.
2. **Rule.** Approved 2026-12-13: the pilot rule with δ = 0.01 for stage 1, as in section 6.
3. **Name.** Approved 2026-12-13: "classical models with positional features" for PF1 to PF3;
   "classical baselines" stays for G0 (`docs/nomenclature.md`).
4. **Contract.** Approved 2026-12-14 (R-948): `configs/positional_classical_features_pilot_v1.yaml`.
   Grid release authorized the same day (R-949).
5. **Stage 2 contract.** Drafted 2026-12-15:
   `configs/positional_classical_features_pilot_v2.yaml`, the 36 datasets with the cluster rule
   of section 6. Sections 3, 5, and 6 are unchanged since stage 1, so the trio stays in the
   reading; its three datasets are refitted under the same settings and the stage 1 ledger is
   not reused. Approved by the owner on 2026-12-15 (R-963), execution still blocked.
6. **Stage 2 grid release.** Drafted 2026-12-15:
   `configs/positional_classical_features_pilot_v2_grid_release_v1.yaml`, gate closed.
   Authorized by the owner on 2026-12-15 (R-971) and run; read out in R-990.
7. **Widening the grid.** Asked for by the owner on 2026-12-16, after the stage 2 readout showed
   the positional arms pinned at the grid boundary while PF0 was not. The full regular cross was
   chosen over a cheaper one-direction widening once the cost of each had been put to them.
8. **Stage 3 contract.** Drafted and approved by the owner on 2026-12-16 ("Sim, aprovo"):
   `configs/positional_classical_features_pilot_v3.yaml`, the grid widened to 32 configurations
   and nothing else changed. Its grid release
   (`configs/positional_classical_features_pilot_v3_grid_release_v1.yaml`) is drafted with the
   gate closed. Open: the owner's authorization of that release, which also fixes the code
   commit and reserves the window.
