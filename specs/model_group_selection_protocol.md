# Model Group Selection Protocol

## Status and scope

Draft for owner review (logs R-130, R-149). No configuration, contract, state file, or run
exists, and no gate is open. Nothing here changes a frozen contract.

This spec organizes the models of the thesis into groups and fixes how each group explores
architectures and hyperparameters inside the inner folds. It does this before any
confirmatory search and before any test result. The intended first use is the 13
prokaryotic 81-nt datasets of grouped build v3 (eligibility manifest v4) under evaluation
protocol v5. Every rule of `specs/statistical_evaluation_protocol.md` and
`configs/evaluation_protocol_v5.yaml` still applies. This spec only adds rules for search
and selection.

All runs so far are exploratory. They may inform the search spaces below, but they are not
confirmatory evidence.

**Later decisions not yet carried through the body (R-371).** The global setting described
below is the pooled setting of R-149. R-180 superseded it with cluster-out transfer, and
M-18 (R-261) reintroduced a global setting on `recon` as a secondary study (E15). M-19
restored a searched CNN, G2b, for that setting only (E16). Where this text conflicts with
those decisions or with `specs/modeling_methodology.md`, the decisions govern. The G2a
anchor below is already updated.

## Research question

Log R-149 reformulated the question. The thesis asks how the best capsule network found
under this protocol compares with the CNN published in the literature, CNNProm (Umarov and
Solovyev 2017), in two settings:

| Setting | CNN from the literature (G1) | Capsule network (G3) |
| --- | --- | --- |
| **Local**: one model per dataset | The architecture published for that dataset (`cnnprom_table2`), or the usual architecture where none was published (`cnnprom_usual`, rule C1) | The best configuration for that dataset, searched on that dataset's inner folds |
| **Global**: one model trained on the pooled training data of all datasets, tested on each dataset | The usual architecture, 200,21,2, trained on the pooled data | The best configuration for the pooled model, searched on the pooled inner folds |

No CNN is searched or tuned. The CNN side is always an architecture as published, with the
training choices of `specs/cnnprom_baseline_pilot.md`. The question "best capsule network
against best CNN" is out of scope, so there is no searched CNN group.

## Principle

Groups are defined by the question each one answers, not by model family. Each group is
one candidate per setting. Inside the inner folds G3 may explore many configurations, but
exactly **one locked configuration per setting** reaches the test partition: one per
dataset in the local setting and one in the global setting. Configurations are never
compared on test data.

This keeps the number of test contrasts small and fixed in advance, whatever the size of
the search.

## Groups

| Group | Members | Question | Search |
|---|---|---|---|
| G0, cheap references | Logistic regression and XGBoost on k-mer features; other low-cost methods only if named in the G0 contract | What is the performance floor, and at what cost? | Small grid, per dataset (decision D2) |
| G1, published CNN | CNNProm under `specs/cnnprom_published_architecture_baseline.md`, local and global | Where does this project stand against the literature? | None: architectures as published |
| G2a, matched CNN | For each locked local G3 configuration (R-180; experiment E4), and for the global CapsProm lock of the `recon` study (contrast E15-3, M-19d), the CNN built from it by rule D3: same stem and primary convolution, no capsules, matched parameter count | Does the capsule part add anything beyond its stem? | None: derived from the G3 lock |
| G3, capsule networks | CapsProm variants from a frozen space (stem, primary capsules, output dimension, routing iterations and mode, decoder mode, learning rate) | What is the best a capsule network reaches under this protocol, locally and globally? | Adaptive search (TPE), local and global |

G2a is a derived control, not a tuned CNN. It stays because the attribution question of
`specs/substitution_sensitivity_protocol.md` is otherwise unanswered: G1 and G3 differ in
parameters, stem, batch size, and learning rate, so G3 against G1 cannot attribute a
difference to capsules.

## Settings

### Local

- One model per dataset, trained on that dataset's training partition.
- G3 runs one search per dataset, on that dataset's five inner folds.
- G1 uses the architecture of `specs/cnnprom_published_architecture_baseline.md` for that
  dataset. On the 13 prokaryotic datasets this is `cnnprom_table2` for CNNProm *E. coli*
  and *B. subtilis* and `cnnprom_usual` for the 11 CDBProm datasets.

### Global

- One model trained on the union of the training partitions of all datasets in scope,
  tested on each dataset's test partition separately.
- Pooling removes the barrier that per-dataset training gives against records that align
  across datasets. The global setting therefore needs the record-level exclusion of
  `specs/cross_dataset_neighbor_exclusion.md` (R-100), which is still a draft with open
  owner decisions. No global run is possible before it is adopted.
- Inner fold *k* of the pooled data is the union of fold *k* of every dataset, after the
  R-100 exclusion. Homology groups stay inside one fold, because they never cross
  datasets in the per-dataset builds.
- Pooled training data are neither reweighted by dataset nor balanced by class (proposed).
  Larger datasets therefore weigh more in training, and this is reported. Datasets weigh
  equally in selection and inference, because both use per-dataset scores.
- G1 global is `cnnprom_usual` trained on the pooled data. The article trained one model
  per organism and published no pooled architecture, so the global CNN is published only
  in its architecture, not in its training regime.

## Shared selection rules

These apply to G3 in both settings.

1. **Folds.** The five inner folds of the common training contract of each dataset set.
   For the 13 prokaryotic datasets this is `configs/prokaryotic_orig_common_training_v1.yaml`
   (R-136): the `partition` column of grouped build v3 (`train:0` to `train:4`), not the
   runner's own fold writer, which ignores homology groups. The global setting uses their
   union per fold, as above.
2. **Criterion.** Local: mean inner-validation MCC over the five folds at threshold 0.5.
   Global: for each dataset, the mean over the five folds of the pooled model's
   inner-validation MCC on that dataset's validation records; then the median across
   datasets. The dataset is the unit, as in inference. Ties within 0.005 MCC go to the
   configuration with fewer trainable parameters, then to the lower trial number.
3. **Selection scope (decision D1, revised in R-149).** Both settings are searched. This
   replaces the global-only selection of R-147, whose "global" meant one configuration
   for per-dataset models. That variant is not used.
4. **Epochs.** The v5 epoch rule (`lower_median_fold_best_epoch`) with the ceiling and
   patience of the G3 contract, as for G1.
5. **Selection seed (decision D4, log R-150).** Each trial trains with seed 42. The locked
   configuration then runs the final fit with the ten predeclared seeds. The selection
   seed stays in the ten, so its final-fit result is not reported apart from the others.
6. **No test access.** Test predictions are never produced for a configuration that is
   not locked. The final-fit gate opens only after the lock is recorded with its hash.

## Search

G3 uses adaptive search (owner choice, R-149) instead of an enumerated list.

- **Sampler.** Optuna's TPE sampler, multivariate, with sampler seed 20261110 (D6, R-151),
  a sampling seed under `specs/seed_policy.md`.
- **Space.** Fixed in the G3 contract before the search: each axis with its type, range or
  choices, and conditions. The candidate axes (D6, R-151) are the stem convolution
  (`convolution_filters`, `convolution_kernel`), the primary capsules (`primary_channels`,
  `primary_dim`, `primary_kernel`, `primary_stride`), routing (`routing_iterations`,
  `routing_gradient_mode`, with dynamic routing kept; uniform routing stays an ablation),
  and training (`learning_rate`, `batch_size`). The decoder stays disabled, with
  reconstruction weight 0, as in the pilot. Screening fixes the ranges and may fix an axis
  at one value.
- **Trials.** K = 50 trials per study (D6, R-151), run one after another. Parallel workers make TPE depend
  on timing and are not used. One study per dataset in the local setting (13 studies) and
  one study in the global setting.
- **Starting trials.** The CapsProm configuration of the E. coli pilot is enqueued as the
  first trial of every study. It counts toward K. Superseded for the local G3 studies by
  D9 (R-280): they start with no enqueued trial.
- **Pruning (decision D5, revised in R-149).** Folds stay the pruned resource; epochs never
  are, because a cut by epochs favors fast learners (F-150). Every fit trains fully under
  the epoch rule.
  - Rungs at 2, 4, and 5 folds, in the fixed order 0 to 4.
  - At rungs 2 and 4, a trial stops if its rung score is below the median rung score of
    the earlier trials of the same study at that rung.
  - The first S = 10 trials of each study are never pruned (D6, R-151). They are also the
    TPE start-up trials, sampled at random before TPE models the results.
  - The rung score is the criterion of item 2 over the folds evaluated so far.
  - Because trials run in order with a fixed seed, pruning is deterministic and the study
    can resume from its stored state.
  This replaces the synchronous halving of R-146, which needs the whole list of
  configurations in advance and so cannot run with TPE. The cost is no longer fixed in
  advance: the contract states K, and the ledger reports the fits actually run.
- **Size.** Without pruning, the local setting costs 13 × 5 × K inner fits and the global
  setting 5 × K pooled fits, each on about 13 times the data of one dataset. Final fits:
  13 × 10 local and 10 global. For K = 50 that is 3,250 local and 250 pooled inner fits;
  from the pilot timing on one RTX 3060, about 13.5 h and 11 h before pruning (rough
  estimates; larger configurations cost more).
- **Budget disclosure.** G1 has no search. Every G3 against G1 contrast reports this
  asymmetry with K, S, and the fits run, next to the caveats of the G1 spec.

## Exploratory screening stage

Screening is how the search space gets small enough to afford.

1. Screening may use training partitions only (any fold arrangement), or the
   development tier, with one seed.
2. **Design for G3 (D6, R-151).**
   - Data: inner fold 0 of each of the 13 datasets as validation, folds 1 to 4 as
     training. The later search reuses these folds, so screening is exploratory and the
     space is frozen before any G3 trial. The pooled setting takes its ranges from this
     per-dataset screen.
   - Configurations: a scrambled Sobol sample of 64 points with seed 2026111002, written
     in the screening config before it runs. Screening ranges (R-152):

     | Axis | Range | Mapping from the unit interval |
     | --- | --- | --- |
     | `convolution_filters` | 64 to 512 | log-uniform, rounded to a multiple of 32 |
     | `convolution_kernel` | 5 to 21 | uniform over odd values |
     | `primary_channels` | 8 to 64 | log-uniform, rounded to an integer |
     | `primary_dim` | 4 to 16 | uniform over integers |
     | `primary_kernel` | 5 to 15 | uniform over odd values |
     | `primary_stride` | 1 to 3 | uniform over integers |
     | `routing_iterations` | 1 to 5 | uniform over integers |
     | `routing_gradient_mode` | `final_iteration`, `full` | two equal bins |
     | `learning_rate` | 1e-5 to 1e-3 | log-uniform |
     | `batch_size` | 16, 32, 64, 128 | four equal bins |

     Every point is a valid model: primary positions range from 16 to 73. Model size
     spans about 37,000 to 9.4 million parameters, against 869,888 in the pilot, so the
     cost estimate below is a lower bound.
   - Host: bioserver03, all 13 datasets (R-152). This sends the CNNProm *E. coli*
     training folds, derived from RegulonDB, to that host under the same owner decision
     pattern as R-091 and R-099.
   - Failures, including out-of-memory, are reported and kept; the point is not
     replaced.
   - Training: seed 42 and the full epoch rule (ceiling 50, patience 15), because a
     short screen would favor fast learners (F-150).
   - Cost: 64 × 13 = 832 fits, at least 3.5 h on the RTX 3060.
   - Output for owner approval: per axis, a narrowed range or a fixed value when the axis
     shows no effect, with a report of inner MCC by axis.
3. Screening is labeled exploratory and logged with its own run identifiers.
4. Its output is the frozen search space of the G3 contract. Once that contract has a
   state file, the space does not change. A change means a new version.
5. Screening never reads test partitions, including those of datasets outside the
   confirmatory set.

## Contrasts

Fixed here, before any search:

| Tier | Contrast | Role |
|---|---|---|
| Primary | Local G3 against local G1 | Best capsule network per dataset against the CNN published for that dataset |
| Primary | Global G3 against global G1 | Best pooled capsule network against the published CNN trained on the same pooled data |
| Secondary | Local G3 against its G2a (E4; anchor moved from the global lock by R-180) | Effect of capsules over the same stem |
| Secondary | Local G3 against the best G0 member, chosen by inner MCC | Gain over the cheap floor, with cost reported |
| Descriptive | Global G3 against local G3, and global G1 against local G1 | What pooling changes for each family |
| Descriptive | Inner-fold scores of every G3 trial | Sensitivity of CapsProm to its hyperparameters |

Effects, pairing by seed, and the cross-dataset test follow evaluation protocol v5. Each
dataset contributes one paired effect per contrast, whether the model is local or global.
Holm correction applies across the two primary contrasts, and separately across the
secondary ones. The best G0 member is chosen on inner folds only, never on test results.

The primary contrasts compare a searched model with a fixed one. A positive result means
that CapsProm, searched under this protocol, beats the published architecture. It does not
mean that capsules beat convolutions. That question belongs to G2a.

## Ledger and provenance

- Every trial gets an MLflow run with dataset or pooled-set identifier, fold-manifest,
  configuration, and contract hashes, including pruned ones.
- Each study keeps its Optuna storage, and the selection ledger exports all trials, their
  sampled parameters, per-fold inner MCC, rung reached, the criterion value, the selected
  trial, and the tie-break used. The lock record holds the ledger and storage hashes.
- A failed trial is reported and kept in the ledger. It is not rerun under the same trial
  number.

## Repository mapping

- One versioned contract for G0 and one for G3. The G3 contract holds the space, sampler
  and its seed, K, S, the pruning rule, both settings, the epoch ceiling, seeds, and
  closed gates.
- G1 has no search. Its execution contracts follow the common training contract.
- G2a gets its contract only after the G3 lock it is derived from, because its
  architecture is derived from it: the local locks (E3) for E4, and the global `recon`
  lock (E15 stage 2) for E15-3.
- One campaign contract names the group contracts, the datasets, and the contrasts above,
  and pins evaluation protocol v5 or its successor.
- Inputs, partitions, run seeds, and the neural epoch rule shared by all groups live in
  the common training contract (`specs/prokaryotic_orig_common_training.md` for the 13
  prokaryotic datasets), which also defines G1. Group contracts pin its hash and add only
  their search space, budget, and selection rule.
- The global setting also pins the adopted version of
  `configs/cross_dataset_neighbor_exclusion_v1.yaml` or its successor.

## Owner decisions

- **D1, selection scope.** Revised (R-149): local and global, where global is one model
  trained on pooled data. This supersedes R-147 for G3. The G2b part of R-147 lapses with
  G2b.
- **D2, G0 scope.** Decided (R-147): per-dataset grids, with the budget stated next to
  every G0 contrast. The grid and its rules are decided under M-6 (R-345) and approved in
  `configs/g0_local_grid_v1.yaml` (R-350); v2 extends C downwards and is the primary G0
  (`configs/g0_local_grid_v2.yaml`, R-367, approved R-368).
- **D3, G2a matching.** Decided (R-263, R-264): the matched CNN keeps the stem and the primary-capsule convolution as a plain convolution, replaces routing and output capsules by the CNNProm dense head, and matches parameters within 5% through the dense width; dense 128 is a predeclared sensitivity, with an overfitting diagnostic for both (`configs/cnn_global_recon_study_v1.yaml`, `matched_cnn_rule_d3`). Deferred earlier (R-148); to be decided before the G2a contract and
  before any G3 test result.
- **D4, selection seed.** Decided (R-150): 42 for every trial, then the ten predeclared
  seeds in the final fit.
- **D5, pruning.** Revised (R-149): sequential median pruning at rungs of 2 and 4 folds,
  after S unpruned start-up trials. This supersedes the synchronous form of R-146 and
  keeps its resource (folds) and rungs.
- **D6, K, S, and the space.** Decided (R-151): K = 50, S = 10, sampler seed 20261110,
  the ten candidate axes above, decoder disabled, and the screening design above. The
  ranges, and any axis fixed at one value, come from screening and need owner approval.
- **D7.** Lapsed with G2b (R-149).
- **D9, starting trials of the local G3 studies.** Decided (R-280): none. The reference
  configuration lies outside the frozen space (`configs/capsprom_g3_frozen_space_v1.yaml`)
  by its learning rate alone, and enqueuing a screened configuration such as s47 instead
  was offered and not chosen. Each study's first S = 10 trials are the random TPE
  start-up trials. The reference stays the descriptive arm (M-12).
- **D8, R-100 for the global setting.** The owner decisions of §10 of
  `specs/cross_dataset_neighbor_exclusion.md` must be made before any global run.

## What this spec does not authorize

No screening run, search, final fit, or test evaluation. Each needs its own versioned
contract and a separate authorization.
