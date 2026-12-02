# Model Group Selection Protocol, v2

## Status and scope

Version 2, written 2026-11-30 (log R-376). It carries the decisions taken since v1 (R-130,
R-149) into one text: R-162 (36 datasets, evaluation protocol v6), R-163 with R-173 and R-180
to R-189 (cluster-out transfer replaces the pooled global model), R-205 (parsimony, M-17),
R-232 (M-8, M-11), R-207 and R-261 to R-264 (the global configuration on `recon`, M-18, and the
optimized CNN, M-19), and R-280 (no starting trial in the local studies).

**v2 takes no new decision.** Where it and a log entry disagree, the log entry governs and this
text is the error. `specs/model_group_selection_protocol.md` (v1) is kept unchanged, because
approved contracts cite it. They were approved under the rules it then held, and the decisions
listed above already apply to them.

This spec organizes the models of the thesis into groups and fixes how each group explores
architectures and hyperparameters inside the inner folds, before any test result. It covers
the prokaryotic 81-nt stream. The eukaryotic 251-nt stream has its own protocol
(`specs/eukaryotic_protocol.md`). Transfer between domains is outside the confirmatory scope
(R-163, owner 2026-11-12). Every rule of `specs/statistical_evaluation_protocol.md` and
`configs/evaluation_protocol_v6.yaml` still applies; this spec only adds rules for search and
selection. Its experiments (E-numbers) are those of `specs/modeling_methodology.md`, Part 4,
which also tracks their state.

All runs before the definitive campaign are exploratory. They may inform the search spaces
below, but they are not confirmatory evidence.

## Research question

The thesis asks how the best capsule network found under this protocol compares with the CNN
published in the literature, CNNProm (Umarov and Solovyev 2017) (R-149). The question is asked
in two primary settings:

- **Local:** one model per dataset.
- **Transfer:** cluster-out pretraining, then fine-tuning on the target (R-180).

Both sides of a primary contrast have the architecture that each family gives that dataset:
the searched G3 lock, and the published CNNProm entry.

Two further settings ask narrower questions:

- **Zero-shot** (secondary, R-185): does a pretrained model generalize to an unseen cluster?
- **Global configuration on `recon`** (secondary, M-18): does one architecture serve every
  organism? Here, and only here, the CNN side is also searched (M-19), so the question "best
  capsule network against best CNN" is asked under equal search effort.

## Principle

Groups are defined by the question each one answers, not by model family. Inside the inner
folds a searched group may explore many configurations, but exactly **one locked
configuration per study** reaches the test partition. A local study gives one lock per
dataset, and a global study gives one lock for all datasets. Configurations are never compared
on test data. This keeps the number of test contrasts small and fixed in advance, whatever the
size of the search.

## Groups

| Group | Members | Settings | Question | Search |
|---|---|---|---|---|
| G0, cheap references | Logistic regression and XGBoost on k-mer features | Local | What is the performance floor, and at what cost? | Grid per dataset (D2, M-6) |
| G1, published CNN | CNNProm under `specs/cnnprom_published_architecture_baseline.md`: `cnnprom_table2` where the article gives the dataset's row, otherwise `cnnprom_usual` (rule C1); `cnnprom_usual` (200,21,2) on every dataset in the global setting | Local, transfer, zero-shot, global (as anchor) | Where does this project stand against the literature? | None: architectures as published |
| G2a, matched CNN | The CNN built by rule D3 from a G3 lock: same stem and primary convolution, no capsules, matched parameters. One instance per local lock (E4, R-180) and one for the global `recon` lock (E15-3, M-19d) | Local, global | Does the capsule part add anything beyond its stem? | None: derived from the lock |
| G2b, optimized CNN | A searched CNN in the CNNProm family (convolution, pooling, dense head); the project's model, never labelled `cnnprom_*` (M-19) | Global on `recon` only | What does a CNN reach for every organism under the same search effort? | TPE study under the E15 protocol (E16) |
| G3, capsule networks | CapsProm from a frozen space: stem, primary capsules, routing iterations and gradient mode, learning rate, batch size | Local (searched), transfer and zero-shot (local lock reused), global (searched) | What is the best a capsule network reaches under this protocol? | TPE: one study per dataset (E3), one global study (E15) |

- **G2a** is a derived control, not a tuned CNN. G1 and G3 differ in parameters, stem, batch
  size, and learning rate, so G3 against G1 cannot attribute a difference to capsules. G2a
  stays out of the transfer setting (R-180).
- **G2b** was proposed in R-146 and R-147 and lapsed with R-149. M-19 restores it for the
  global `recon` setting only (M-19e). No searched CNN exists in the local or transfer
  settings.
- **Reference CapsProm.** The fixed configuration of the pilots is a descriptive arm (E5,
  M-12). It is not a group.

## Settings

### Local

- One model per dataset, trained on that dataset's `orig-common-v1` training partition and
  selected on its five inner folds. Training contract:
  `configs/prokaryotic_orig_common_training_v2.yaml` (36 datasets, DEP-1).
- **Search scope (M-11, R-232).** Every one of the 36 datasets gets its own G3 study. The
  transfer setting needs a local lock for every target (R-186).
- **Inference scope (R-181).** The 30 primary-scope datasets in 24 dependency clusters. The 6
  sensitivity datasets enter only the predeclared sensitivity (B2, R-120).
- G1 uses the dataset's published entry. Only this setting reproduces the article's training
  procedure.

### Transfer (cluster-out pretraining and fine-tuning)

This setting replaces the pooled global model of v1 (R-180).

- **Pretraining (R-181, R-182, R-186).**
  - The pool for a target D in cluster C is the training partitions of every eligible
    dataset outside C, minus E(C), the records linked to any record of C. Test partitions
    never enter.
  - The architecture and hyperparameters are those of D's local lock: the G3 lock of D for
    CapsProm, and D's published entry for G1.
  - Targets of one cluster whose locks have the same hash share one pretraining per seed.
- **Exclusion.** E(C) follows `specs/cross_dataset_neighbor_exclusion_v2.md` (R-187, R-188),
  implemented by `configs/cross_dataset_neighbor_exclusion_v3.yaml` or its successor. Residual
  test dependence is audited under its rule (ii) (R-182).
- **Pretraining training (M-8a, M-8b).**
  - One fit per pretraining: train on folds 1 to 4 of the pool, keep the checkpoint with the
    best fold-0 MCC, no refit.
  - Ceiling 20 epochs, patience 5.
  - This is a declared deviation from rule A.
- **Fine-tuning (M-8c).**
  - Every layer is trained, with the lock's learning rate, batch size, and optimizer, and a
    fresh optimizer state.
  - Epochs follow rule A on D's inner folds.
- **No search** runs in this setting.
- **G1 deviation (R-173).** Transfer of the published CNNProm departs from the article, which
  trained per organism. It is declared, and it is kept for symmetry.
- **Pretraining-donor sensitivity (R-180).** Pretraining on the 13 v4 datasets only.
- **Inference scope.** As in the local setting.

### Zero-shot

- The cluster-out pretrained models (G3 and G1) score test(D) without fine-tuning (R-163,
  R-185).
- The secondary result uses the `recon` test identity. The `orig-common-v1` test is a
  sensitivity on shared positives. AUROC is reported beside MCC.
- The C sensitivity lapses here (M-8a).

### Global configuration on `recon` (M-18, M-19)

- **Meaning.** One configuration (architecture and training hyperparameters) shared by all
  datasets, with one model trained per dataset. No pooled model is trained, so no
  cross-dataset exclusion ledger is needed.
- **Data.** Each dataset's `recon` build only (M-18f). Training contract
  `configs/prokaryotic_recon_training_v1.yaml`; the 30 primary datasets in 24 clusters
  (manifest v7).
- **Objective (M-18a, M-18b).** The trial score is the mean inner MCC at 0.5 of each dataset,
  combined with cluster-then-dataset weights: each cluster 1/24, shared equally inside it. Row
  counts do not enter. Per-dataset regret is reported beside it and never used.
- **Studies.**
  - G3: `configs/capsprom_global_recon_study_v1.yaml` (E15).
  - G2b: `configs/cnn_global_recon_study_v2.yaml` (E16), which pins and supersedes v1 (R-372,
    R-373).
  - Both studies share the objective, datasets, folds, selection seed, sampler, K, S, pruning,
    lock rule, final fits, and test. Only the model and the space differ.
- **Comparators.** G1 is `cnnprom_usual` on every dataset, including the two with a Table 2
  row. G2a is the matched CNN of the global G3 lock.
- **Status.** Secondary, with its own Holm family (M-18e).

## Shared selection rules

These apply to every searched study (G3 local, G3 global, G2b) unless stated.

1. **Folds.** The five homology-grouped inner folds of the study's training contract. The
   runner's own fold writer, which ignores homology groups, is never used.
2. **Criterion.**
   - Local: mean inner-validation MCC at threshold 0.5 over the five folds.
   - Global: the weighted score of the global setting above.
3. **Lock: rule B of M-17 (R-205).** The locked configuration is the completed five-fold trial
   with the fewest trainable parameters among those within δ = 0.01 of the study's best
   criterion. Equal counts go to the lower trial number. This replaces v1's tie rule (within
   0.005 MCC). The lock record gives the selected trial's rank, the best trial's score and
   size, and whether any axis of the lock sits on a boundary of the frozen space.
4. **Epochs.** The rule of evaluation protocol v6: ceiling 50, patience 15, best
   inner-validation MCC per fold, then the lower median of the five fold-best epochs.
5. **Final fit (R-189).** Strategy A (refit on all training rows for the lower-median epoch)
   is primary. Strategy C is a predeclared sensitivity with no p-value. The epoch rule of
   item 4 is under comparison with the max of the fold-best epochs (R-471); the rule chosen
   there holds for both sides of every E15 and E16 contrast, and the other rule is their
   epoch sensitivity. It replaces the epoch-floor sensitivity of R-327.
6. **Seeds (D4, R-150).** Each trial trains with selection seed 42. The lock is fitted with
   the ten run seeds of `specs/seed_policy.md`, and seed 42 stays among them.
7. **No test access.** Test predictions are never produced for an unlocked configuration. The
   final-fit and test gates open only after the lock record is hashed.

## Search

- **Sampler (D6, R-151).**
  - Optuna TPE, multivariate, run sequentially with one worker; parallel workers would make
    TPE depend on timing.
  - The sampler seed is fixed in each study contract under `specs/seed_policy.md`:
    20261110 for the local G3 studies.
- **Budget.** K = 50 trials per study and S = 10 random start-up trials that are never pruned
  (D6, M-18d). G2b gets the same budget as global G3 (R-147, M-19).
- **Pruning (D5, M-18c).**
  - Folds are the pruned resource; epochs never are (F-150).
  - Rungs fall at 2, 4, and 5 folds, in the order 0 to 4.
  - At rungs 2 and 4 a trial stops if its score is below the median score of the earlier
    trials at that rung.
  - In a global study a rung closes only when that fold is done on every dataset, so no
    dataset drops out of a pruned trial.
- **Space.** Each study contract pins a frozen space, fixed by its own screening (below):
  - local G3: `configs/capsprom_g3_frozen_space_v1.yaml` (R-279);
  - global G3: a successor of the E15 contract, after its screening;
  - G2b: a successor of the E16 contract, after its screening.

  The decoder stays disabled, with reconstruction weight 0. Uniform routing stays an
  ablation (E8).
- **Starting trials.**
  - Local G3: none (D9, R-280).
  - Global G3: the reference configuration as trial 0, only if it lies inside the frozen
    global space (M-17).
  - G2b (M-19a, M-19b): four starting trials, enqueued in a fixed order:
    - `cnnprom_usual`;
    - the two prokaryotic Table 2 architectures;
    - the matched CNN of the reference configuration.

    If a starting trial falls outside the rule-A ranges, the frozen ranges are extended to
    include it.
- **Budget disclosure.** G1 has no search. Every contrast of a searched group against G1
  reports K, S, the fits actually run, and the parameter counts of both sides.

## Exploratory screening stage

Screening is how a search space gets small enough to afford.

1. Screening reads training partitions only, with one seed (42) and the full epoch rule
   (ceiling 50, patience 15), because a short screen would favor fast learners (F-150). It
   never reads a test partition, including those of datasets outside the confirmatory set.
2. **Local G3 (D6, R-151, R-152, M-11).**
   - Screening v1 (13 datasets) and v2 (23 iPro-MP datasets) both ran the same 64-point
     scrambled Sobol sample (seed 2026111002), on inner fold 0, with folds 1 to 4 as
     training.
   - Screening v3 reran the equivalent set at strides 1 to 3 (R-278).
   - Rule A of M-17 read all 36 datasets and gave the frozen space v1 (R-274, R-279).
   - The sample ranges, in `configs/capsprom_g3_screening_v1.yaml`:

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

3. **Global G3 (M-18d).**
   - Its own screening on `recon`: the same 64 configurations, on fold 0 of the 30 primary
     datasets (1,920 fits).
   - Rule A reads the weighted score instead of the median across datasets. The local space
     is not reused.
4. **G2b (M-19b, R-263, R-372).**
   - A 12-dimension CNN space, with 1 or 2 layers.
   - Per layer: filters 32 to 512, odd kernels 5 to 21, pool in {0, 2, 4, 8, 12}, and stride
     in {1, 2, 3}. Then dense 16 to 256, learning rate 1e-5 to 1e-3, batch in
     {16, 32, 64, 128}, and no dropout.
   - Its own 64-point Sobol sample (seed 2026112301) is screened as in item 3. Rule A follows,
     then the starting-trial extension.
5. **Rule A of M-17.**
   - The equivalent set is the configurations within δ = 0.01 of the best score.
   - The lean set is its members at or below its median parameter count, with at least 8
     members.
   - On the size axes, the frozen range is that of the lean set. On the other axes, it is
     that of the equivalent set.
   - The owner approves the space (R-151).
6. Screening is exploratory, logged with its own run identifiers, and failures are reported
   and kept, not replaced.
7. Once a study contract has a state file, its space does not change. A change is a new
   version.

## Contrasts

Fixed before any search. Effects, pairing by seed, the dependency-cluster unit, and the
two-sided Wilcoxon signed-rank test follow evaluation protocol v6. The dataset effect is the
median of seed-paired MCC differences.

| Family | Id | Contrast | Role |
|---|---|---|---|
| Primary | E3 | Local G3 against local G1 | Best capsule network per dataset against the CNN published for it |
| Primary | E6 | Transfer G3 against transfer G1 | The same, with cluster-out pretraining for both |
| Secondary | E4 | Local G3 against its G2a | Effect of capsules over the same stem |
| Secondary | E5 | Local G3 against the best G0 member, chosen by inner MCC | Gain over the cheap floor, with cost |
| Secondary | E7 | Zero-shot G3 against zero-shot G1 on `recon` test | Generalization to an unseen cluster |
| E15 | E15-1 | Global G3 against the G2b lock | Main contrast of the global setting |
| E15 | E15-2 | Global G3 against `cnnprom_usual` | Literature anchor |
| E15 | E15-3 | Global G3 against its G2a | Attribution to capsules |
| Descriptive | E5 | Local G3 against the reference configuration (M-12) | What the search buys |
| Descriptive | E6 | Transfer against local, per family | What other organisms add |
| Descriptive | E8 to E10 | Ablations at the lock, and any promoted candidate variant against G3 | Effect of one component |
| Descriptive | E16 | G2b against `cnnprom_usual` | What the CNN search buys |
| Descriptive | – | Inner-fold scores of every trial; per-dataset regret of the global studies | Sensitivity to hyperparameters; cost of one configuration |

- **Holm families (M-16, R-379).** There are three, each at α = 0.05:
  - primary: E3 and E6;
  - secondary: E4, E5 (G3 against the best G0 member), and E7;
  - E15: E15-1 to E15-3 (M-18e).

  No contrast enters a family after any test result exists.
- **Outside every Holm family (M-16, R-379).** These are all reported as an effect with its
  cluster-bootstrap CI and read with the robustness criterion of R-183. None carries a
  confirmatory p-value:
  - the ablations E8 to E10;
  - a promoted candidate variant's contrast against G3 (Part 3 of the methodology), even
    though the candidate gets its own G3-sized study;
  - every sensitivity;
  - every descriptive row above.
- **Best G0 member.** It is chosen on inner folds only, never on test results.
- **What a positive primary result means.** The primary contrasts compare a searched model
  with a fixed one. A positive result means that CapsProm, searched under this protocol,
  beats the published architecture. It does not mean that capsules beat convolutions. That
  question belongs to G2a (E4, E15-3) and, under equal search effort, to E15-1.

## Ledger and provenance

- Every trial gets an MLflow run with the dataset identifiers and the fold-manifest,
  configuration, and contract hashes, pruned trials included.
- Each study keeps its Optuna storage. The selection ledger exports, for every trial:
  - its sampled parameters and per-fold, per-dataset inner MCC;
  - the rung it reached and its criterion.

  It also records the selected trial and the rule-B outcome. The lock record holds the
  ledger and storage hashes.
- A failed trial is reported and kept, and not rerun under its number, unless the failure is
  an infrastructure failure (R-121 rule 1). A study ends at K trials, with no early stop on
  its best score.

## Repository mapping

| Role | Contract |
| --- | --- |
| Common local training, G1 definition | `configs/prokaryotic_orig_common_training_v2.yaml` |
| Common `recon` training | `configs/prokaryotic_recon_training_v1.yaml` |
| G0 | `configs/g0_local_grid_v2.yaml` (primary, R-368); v1 kept as reference ledger |
| G1 local | `configs/g1_local_cnnprom_table2_ecoli_v1.yaml`, `configs/g1_local_cnnprom_table2_bacillus_v1.yaml`, `configs/g1_local_cnnprom_usual_v1.yaml` |
| G3 local | `configs/capsprom_g3_frozen_space_v1.yaml`, `configs/capsprom_g3_local_study_v1.yaml`, `configs/capsprom_g3_local_final_v1.yaml` |
| G3 global, G2b | `configs/capsprom_global_recon_study_v1.yaml`, `configs/cnn_global_recon_study_v2.yaml` |
| G2a | Rule D3 in `matched_cnn_rule_d3` of the E16 contract. Its own contract comes only after the lock it derives from: the local locks for E4, the global lock for E15-3 |
| Transfer and zero-shot | Exclusion `configs/cross_dataset_neighbor_exclusion_v3.yaml`; the pretraining and fine-tuning contract comes after the E3 locks |

Each group contract pins the hash of its training contract and adds only its search space,
budget, and selection rule. Release files open one gate each.

## Owner decisions

- **D1, selection scope.**
  - v1 (R-149): local and pooled global.
  - Revised by R-180: transfer replaces the pooled global setting, which keeps no search.
  - Extended by M-18: a searched global configuration on `recon`, secondary.
- **D2, G0 scope.** Per-dataset grids, with the budget stated next to every G0 contrast
  (R-147).
  - The grid and its rules: M-6 (R-345); v1 approved in R-350.
  - v2 extends C downwards and is primary (R-367, R-368); grid complete (R-374, F-225),
    final fits complete (R-385).
- **D3, G2a matching (M-7, R-263, R-264).**
  - The stem and the primary-capsule convolution are kept, the latter as a plain
    convolution.
  - Routing and the output capsules are replaced by the CNNProm dense head.
  - Parameters are matched within 5% through the dense width.
  - Dense 128 is a predeclared sensitivity, with an overfitting diagnostic for both.
  - "Capsules help" holds only against both CNNs.
- **D4, selection seed.** 42 for every trial, then the ten run seeds in the final fit
  (R-150).
- **D5, pruning.** Sequential median pruning at rungs of 2 and 4 folds, after S unpruned
  start-up trials (R-149). For global studies, rungs span all datasets (M-18c).
- **D6, K, S, and the space.** K = 50, S = 10, and the ten candidate axes (R-151). Ranges come
  from screening and need owner approval.
- **D7, the G2b space.** Lapsed with G2b (R-149). Restored by M-19b for the global `recon`
  setting: the space must contain the published architectures and the matched CNN of the
  reference (R-263, R-264).
- **D8, cross-dataset exclusion.** v1 required R-100 for the pooled global setting, which
  lapsed with it (R-180). Exclusion v2 now governs the transfer pretraining pools
  (R-182, R-188). The global `recon` setting needs none.
- **D9, starting trials of the local G3 studies.** None (R-280). The reference lies outside
  the frozen space by its learning rate alone.
- **Parsimony (M-17, R-205).** Rule A for screening analyses and rule B for locks, with
  δ = 0.01 and no parameter cap.

## What this spec does not authorize

No screening, search, final fit, pretraining, fine-tuning, or test evaluation. Each needs its
own versioned contract and a separate authorization.
