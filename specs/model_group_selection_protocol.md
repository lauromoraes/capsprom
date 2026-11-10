# Model Group Selection Protocol

## Status and scope

Draft for owner review (log R-130). No configuration, contract, state file, or run exists,
and no gate is open. Nothing here changes a frozen contract.

This spec organizes the models of the thesis into groups and fixes how each group explores
architectures and hyperparameters inside the inner folds. It does this before any
confirmatory search and before any test result. The intended first use is the 13
prokaryotic 81-nt datasets of grouped build v3 (eligibility manifest v4) under evaluation
protocol v5. Every rule of `specs/statistical_evaluation_protocol.md` and
`configs/evaluation_protocol_v5.yaml` still applies. This spec only adds rules for search
and selection.

All runs so far are exploratory. They may inform the search spaces below, but they are not
confirmatory evidence.

## Principle

Groups are defined by the question each one answers, not by model family. Each group is
one candidate. Inside the inner folds it may explore many configurations, but exactly
**one locked configuration per group** reaches the test partition (per dataset when
selection is per dataset). Configurations inside a group are never compared on test data.

This keeps the number of test contrasts small and fixed in advance, whatever the size of
the search.

## Groups

| Group | Members | Question | Search |
|---|---|---|---|
| G0, cheap references | Logistic regression and XGBoost on k-mer features; other low-cost methods only if named in the G0 contract | What is the performance floor, and at what cost? | Small grid, per dataset (decision D2) |
| G1, published baseline | CNNProm under `specs/cnnprom_published_architecture_baseline.md` (`cnnprom_table2`, `cnnprom_usual`) | Where does this project stand against the literature? | None: fixed architecture |
| G2a, matched CNN | For the locked G3 configuration, the CNN with the same convolutional stem, without capsules, at a matched parameter count | Does the capsule part add anything beyond its stem? | None: derived from the G3 lock |
| G2b, searched CNN | Convolutional networks from a frozen space (depth, filters, kernel, pooling, dense width, dropout, learning rate) | What is the best a CNN reaches under this protocol? | Same budget as G3 |
| G3, capsule networks | CapsProm variants from a frozen space (stem, primary capsules, output dimension, routing iterations and mode, decoder mode, learning rate) | What is the best a capsule network reaches under this protocol? | Same budget as G2b |

G2a answers the ablation question that `specs/substitution_sensitivity_protocol.md`
already makes primary. G2b answers the "best against best" question. They are different
questions, and neither replaces the other.

G1 is descriptive under its own spec. Searching around the published architectures
belongs to G2b, never to G1.

## Shared selection rules

These apply to every group that searches.

1. **Folds.** The five inner folds of the common training contract of each dataset set.
   For the 13 prokaryotic datasets this is `configs/prokaryotic_orig_common_training_v1.yaml`
   (R-136): the `partition` column of grouped build v3 (`train:0` to `train:4`), not the
   runner's own fold writer, which ignores homology groups. All groups use the same
   folds.
2. **Criterion.** Mean inner-validation MCC over the five folds at threshold 0.5. Ties
   within 0.005 MCC go to the configuration with fewer trainable parameters, then to
   the lower configuration identifier.
3. **Selection scope (decision D1).**
   - *Global*: one configuration per group for all datasets, chosen by the median across
     datasets of the per-dataset criterion. The dataset is the unit, as in inference.
   - *Per dataset*: one configuration per dataset.
4. **Epochs.** Neural candidates use the v5 epoch rule (`lower_median_fold_best_epoch`)
   with the ceiling and patience of the group contract. The ceiling is the same for G2b
   and G3.
5. **Selection seed (decision D4).** The search runs with one seed. The locked
   configuration then runs the final fit with the ten predeclared seeds. The selection
   seed stays in the ten, so its final-fit result is not reported apart from the others.
6. **No test access.** Test predictions are never produced for a configuration that is
   not locked. The final-fit gate opens only after the lock is recorded with its hash.

## Search space and budget

- Each searching group has a versioned contract with an enumerated search space: a
  finite list of configurations with identifiers, not ranges sampled at run time.
  Random or Sobol sampling is allowed only when the sample is materialized in the
  contract before the search.
- **Equal budget.** G2b and G3 evaluate the same number of configurations K under the
  same epoch ceiling. Wall time and GPU hours are recorded as efficiency outcomes, not
  equalized.
- **Size.** One searching neural group costs D × 5 × K inner fits plus D × 10 final fits
  for D datasets. For D = 13 and K = 20: 1,300 inner fits and 130 final fits.
- **Early pruning (optional, decision D5).** Successive halving over the inner folds is
  allowed only if its schedule (rungs, survivors per rung) is in the contract, and only
  if G2b and G3 use the same schedule.

## Exploratory screening stage

Screening is how the search spaces get small enough to afford.

1. Screening may use training partitions only (any fold arrangement), or the
   development tier, with few epochs and one seed.
2. Screening is labeled exploratory and logged with its own run identifiers.
3. Its output is the frozen search space of each group contract. Once that contract has
   a state file, the space does not change. A change means a new version.
4. Screening never reads test partitions, including those of datasets outside the
   confirmatory set.

## Contrasts

Fixed here, before any search:

| Tier | Contrast | Role |
|---|---|---|
| Primary | G3 against G2a | Effect of capsules over the same stem |
| Primary | G3 against G2b | Best capsule network against best CNN under equal budget |
| Secondary | G3 against the best G0 member, chosen by inner MCC | Gain over the cheap floor, with cost reported |
| Secondary | G3 against G1 | Descriptive comparison with the literature, with the caveats of its spec |
| Descriptive | Inner-fold curves of every configuration in G2b and G3 | Sensitivity of each family to its hyperparameters |

Effects, pairing by seed, and the cross-dataset test follow evaluation protocol v5. Holm
correction applies across the two primary contrasts, and separately across the secondary
ones. The best G0 member is chosen on inner folds only, never on test results.

## Ledger and provenance

- Every evaluated configuration gets an MLflow run with dataset, fold-manifest,
  configuration, and contract hashes, including pruned ones.
- Each group writes a selection ledger: all configurations, their per-fold inner MCC,
  the criterion value, the selected identifier, and the tie-break used. The lock record
  holds the ledger hash.
- A failed configuration is reported and kept in the ledger. It is not rerun under the
  same identifier.

## Repository mapping

- One versioned contract per searching group (G0, G2b, G3). Each has a search space,
  budget, selection rule, epoch ceiling, seeds, fold-manifest hashes, and closed gates.
- G2a gets its contract only after the G3 lock, because its architecture is derived
  from it.
- One campaign contract names the group contracts, the datasets, and the contrasts
  above, and pins evaluation protocol v5 or its successor.
- Inputs, partitions, run seeds, and the neural epoch rule shared by all groups live in
  the common training contract (`specs/prokaryotic_orig_common_training.md` for the 13
  prokaryotic datasets), which also defines G1. Group contracts pin its hash and add only
  their search space, budget, and selection rule.
- Classical, CNN, and capsule searches are three concrete workflows. That allows one
  shared search-space and ledger schema under the scope rule of `AGENTS.md`. The schema
  stays minimal: a configuration list, a criterion, a tie-break, and a ledger.

## Owner decisions

- **D1, selection scope for G2b and G3.** Recommended: global. It is cheaper, it is less
  exposed to selection noise on small datasets, and it matches the dataset as the
  inference unit. Per dataset is closer to each dataset's optimum, but each choice rests
  on one dataset's inner folds and is noisier.
- **D2, G0 scope.** Recommended: per-dataset grids, since they are cheap, with the budget
  stated next to every G0 contrast.
- **D3, G2a matching.** The parameter tolerance (for example ±10%) and where the CNN
  gets its parameters (dense width after global pooling, or extra convolution).
  `SequenceCnnControl` today has the stem but not the parameter count.
- **D4, selection seed.** Recommended: 42, then the ten predeclared seeds in the final
  fit.
- **D5, pruning.** Full K × 5 grid, or predeclared successive halving.
- **D6, K and spaces.** The value of K and the axes of each space, fixed after
  screening.
- **D7, G1 starting point.** Whether the published architectures (`cnnprom_layered`) are
  seeded into the G2b space. Recommended: yes, as named members, so G2b contains G1.

## What this spec does not authorize

No screening run, search, final fit, or test evaluation. Each needs its own versioned
contract and a separate authorization.
