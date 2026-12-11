# Capsule Internals and Corrected Attribution Readings (proposal)

Status: **XA1 and XA2 approved by the project owner on 2026-12-11** ("Aprovo os dois"), as
revised after the Experiments session review (R-888), including the agreement rule of section
4.D; nothing runs until each reading has its own contract and release through the Experiments
session. Still open: section 7 decision 2, the protocol changes of section 6 as a new protocol
version. Nothing here changes `specs/explainability_protocol.md`,
`specs/substitution_sensitivity_protocol.md`, or `configs/substitution_sensitivity_v2.yaml`. Every run is exploratory until all
protocols are closed.

Codes: capsule internals reading (XA1); corrected attribution reading (XA2).

## 1. Why, and what this proposal does not use

The thesis has no model-side explainability result yet. The only reading of a capsule
internal is the coupling diagnostic of the routing ablation (Experiment 5, R-871): in the
tuned CapsProm (G3 refit v3) the coupling coefficients stay within 0.1 of the uniform 1/2,
median distance 0.0037. Routing coefficients therefore carry almost no information in
these models, and this proposal does not read them again. Its design uses that already-seen
Experiment 5 result and says so; it uses no result of any stage of Experiment 8 (E11), whose
stage 1a release was authorized (R-886); no profile of it was read for this draft.

XA1 reads what the capsule layers of G3 v3 respond to (evidence level 1). XA2 attributes each
model's own promoter score to bases (level 2) with a gradient method corrected for one-hot
input, and compares it with the in-silico mutagenesis of E11 v2 under a rule fixed here. Neither
claims biological correspondence (level 3); that needs a separate predeclared comparison.

## 2. Models, checkpoints, data

| Model | Contract (pinned by its test release) | Checkpoints read |
|---|---|---|
| Tuned CapsProm (G3 refit v3) | `configs/capsprom_g3_local_final_v3.yaml` | fold checkpoints (XA1, XA2 calibration); final models (XA2 test) |
| Matched CNN (G2a) | `configs/capsprom_g2a_local_final_v1.yaml` | same |
| CNNProm (G1, usual settings; Table 2 on its two datasets) | `configs/g1_local_cnnprom_usual_v1.yaml` and the Table 2 contracts | XA2 only |

- The 36 datasets of training contract v2, seeds 13, 29 and 42 (the seeds of E11 stages 1a
  and 1b), and the five inner folds.
- Every checkpoint is loaded read-only through the loader of its model's authorized test
  release (`capsprom.g3_test`, `capsprom.g1_test`, as `capsprom.substitution_run` already
  does) and checked by hash. Nothing is written into a run folder.
- Each job first reproduces the recorded fold MCC (inner) or the stored test predictions
  (test), as E11 does, or it stops.
- Both readings run where the checkpoints are (bioserver03), as the ResourcesManager confirms.
  RegulonDB-derived rows and per-sequence tables stay on that host; only aggregates (matrices,
  logos, profiles, summaries) return to the workstation.

## 3. Capsule internals reading (XA1), level 1

**Question.** Do the primary capsules of G3 v3 respond to local sequence patterns that are
stable across folds and seeds, and how do those patterns compare with the layers of the
matched CNN at the same depth?

**Units read, in pairs of equal depth.** Rule D3 builds G2a from the lock's stem (layer 1) and
the lock's primary convolution as a ReLU convolution with `primary_channels x primary_dim`
filters (layer 2), so each G3 layer has a G2a layer at the same depth:
- Pair S (stem): the post-activation stem filter maps of G3 v3 and of G2a layer 1.
- Pair P (primary): in G3 v3, the length of each primary capsule (`primary_capsules()` in
  `capsprom.models.capsprom`), a map over capsule type and position; in G2a, the L2 norm of
  each group of `primary_dim` layer-2 outputs that a capsule type would occupy, at each position.
  The groups follow the channel order of the G3 reshape.
- Each position maps to the input interval given by the receptive field of that layer in the
  dataset's lock, computed from the contract, not assumed.
- All units of both pairs are read; none is hand-picked.

**Discovery.** For each dataset, model, seed and fold, the discovery set is the fold-training
partition (promoters only). As in the protocol's activation-logo rule:
- at most one maximum-response window per sequence and unit;
- a unit's threshold is the 99th percentile of its response on the shuffled-input control (C2);
- at most 500 windows per unit, ranked by response;
- windows are the unit's receptive field in the original 81-nt sequence; PFM, PPM (pseudocount
  0.25 per base) and information content, stored in one `npz` per checkpoint and condition, with
  the full candidate table (on the host).
- SVG logos only for a subset fixed by this rule before any logo is looked at: per dependency
  cluster, model and pair, the three units with the highest median information content among
  those matched (stability rule below) in at least 8 of the 15 fold-seed fits, plus the same
  units under C1 and C2.

**Controls, fixed before any real logo is computed.**
- C1, randomized weights: the same architecture rebuilt by its contract with the stem and
  primary layers reinitialized by the contract's initializer, one seed per checkpoint derived
  deterministically from (dataset, model, model seed, fold) by the same rule for every
  checkpoint; logos computed by the same rule. Random filters still pick up composition, which is
  what C1 measures.
- C2, shuffled input: each fold-training promoter dinucleotide-shuffled (fixed seed, one shuffle
  per sequence), keeping composition and destroying arrangement.

**Readout (descriptive, M-16; no p-value).**
- Per unit: total information content, real against C1 and against C2.
- Stability: logos are aligned across the five folds and three seeds by the Pearson
  correlation of PPM columns at the best ungapped offset (overlap at least 4 columns). A pair
  matches when its similarity exceeds the 95th percentile of the similarity among the C1 logos
  of the same dataset, model and pair, pooled over its 15 fold-seed fits. Reported:
  matched-pattern frequency, similarity, positional displacement in input coordinates, and units
  with no stable match.
- G3 against G2a, within each pair (S and P), never across pairs: the distributions of stability
  and information content per dependency cluster, side by side.
- Not read: routing coefficients (Experiment 5 already did), class-capsule pose dimensions
  (no positional map).

**Cost.** One forward pass per checkpoint over its fold-training promoters, plus C1 and C2:
three passes, against the 76 x R passes per sequence of E11 stage 1a. Estimated under 1 h of
CPU from the R-885 throughput (an estimate, not measured); the Experiments session measures it
on the host before the release.

## 4. Corrected attribution reading (XA2), level 2

**Question.** Which bases sustain each model's own promoter score, and does a gradient
attribution agree with single-base mutagenesis?

**Target.** The score of each model's scorer in E11 v2 (G3: relative positive capsule score of
`binary_capsule_predictions`; G2a and G1: their stored positive score).

**A. Integrated gradients with the one-hot correction.**
- Path from a baseline `b` to the input `x` in the continuous relaxation of the one-hot matrix.
- At every step the gradient is corrected by subtracting, at each position, its mean over the
  four nucleotides (Majdandzic et al. 2023), removing the off-simplex component.
- Attribution: `(x - b) * mean corrected gradient`; positional score: sum over nucleotides.
- Baseline fixed now: every position at the dataset's training mononucleotide composition (the
  replacement distribution of E11 v2). The all-zero baseline is reported as a sensitivity
  reading only, because integrated gradients depend on the reference (Kindermans et al.).
- Steps: the smallest of the candidates 32, 64 and 128 (128 is the maximum) whose median
  completeness error, `|sum(attr) - (f(x) - f(b))| / |f(x) - f(b)|`, is at or below 0.01 on the
  inner validation promoters, pooled over models. If no candidate reaches 0.01, 128 is used and
  its median error is reported with every result. The count is then fixed for every later run.
  Nothing else is tuned.

**B. Capsule vote decomposition (G3 only).** Before the squash, the positive class capsule is
`s = sum_i c_i u_i` (plus a bias where the lock has one). Each primary capsule's
contribution is the projection of `c_i u_i` on the unit vector of `s`; the contributions add
exactly to `|s|` minus the bias term. Mapped to positions by the receptive field and summed over
types, this gives a positional profile at capsule resolution that needs no gradient. The
squash and the relative score that follow are not decomposed; this is stated with every result.

**C. Sanity check.** On seed 13, fold 0, at most 500 validation promoters per dataset: cascade
randomization from the class layer down to the stem (Adebayo et al. 2018); the Spearman
correlation of each randomized map with the original is reported at each step.

**D. Agreement with E11 mutagenesis, fixed before stage 1b opens.**
- Inputs: XA2's test maps and the stage 1b `profile.npz` of the same final models, read only from
  E11's returned aggregates; E11 v2 artifacts are used as they are. They hold, per position,
  `mutagenesis_mean` (the signed drop, original minus mutated score, averaged over test promoters
  and the three alternatives) and `mutagenesis_max` (the mean over promoters of each sequence's
  largest drop).
- Primary metric: per dataset, model and seed, the Spearman correlation between the per-position
  signed IG score averaged over test promoters and `mutagenesis_mean`, with the Jaccard overlap of
  their top 10 positions. Both are signed and positive where a base supports the score.
- Secondary metric: the same with the per-position sum of |IG| over nucleotides, averaged over
  promoters, against `mutagenesis_max`.
- The vote decomposition is compared with signed IG by the primary metric.
- Descriptive only. It selects no method, changes nothing in E11 v2, and is not confirmatory. If
  stage 1b opens before this rule is approved, D becomes exploratory and says so.

**Partitions.** Steps and the sanity check use inner validation partitions with fold
checkpoints. Test maps are computed once with the frozen settings and final models, under a test
release.

**Cost.** About 3 x steps forward-equivalents per sequence (forward plus backward), of the same
order as the 243 variants of E11's mutagenesis in stage 1b; hours of CPU. The vote decomposition
is one forward pass.

## 5. Artifacts (every reading)

Dataset identifier, model, configuration hash, seed, fold or final, checkpoint hash, release
hash, MLflow run identifier, partition, and sequence identifiers (identifiers stay on the host
for RegulonDB-derived datasets). Per unit or map: the candidate table, PFM, PPM, information
content in `npz`, and SVG logos for the subset of section 3 (XA1); attribution arrays, positional profiles, completeness errors and
sanity-check correlations (XA2); stability tables, including units with no stable pattern.

## 6. Changes this would make to the explainability protocol (new version)

1. Gradient attributions on one-hot input apply the per-position mean correction.
2. The integrated-gradients baseline and step rule are fixed per reading in its contract.
3. Every gradient or internal-unit reading carries a randomized-weights control, and logos a
   shuffled-input control.
4. New rows in the architecture matrix: primary-capsule lengths (level 1, receptive-field map);
   capsule vote decomposition (level 2, capsule resolution).
5. The sentence proposing routing-coefficient changes under perturbation as a capsule-specific
   test is kept only for models whose routing departs from uniform.

## 7. Decisions for the owner

1. Approve XA1 and XA2 as scoped, or one of them.
2. Approve the protocol changes of section 6 as a new protocol version.
3. Whether to fix the agreement rule of 4.D before the E11 stage 1b release; if not, 4.D is
   exploratory. It is descriptive either way.
4. Host, from the ResourcesManager; code review by the CodeSteward; contracts and releases by
   the Experiments session.

## References (checked at the source, 2026-12-11)

- Adebayo, J. et al. (2018). Sanity Checks for Saliency Maps. arXiv:1810.03292.
- Kindermans, P.-J. et al. (2017). The (Un)reliability of Saliency Methods. arXiv:1711.00867.
- Majdandzic, A., Rajesh, C., and Koo, P. K. (2023). Correcting gradient-based interpretations
  of deep neural networks for genomics. Genome Biology 24:109.
  <https://doi.org/10.1186/s13059-023-02956-3>
- Koo, P. K. and Eddy, S. R. (2019). Representation learning of genomic sequence motifs with
  convolutional neural networks. PLoS Computational Biology 15(12):e1007560.
  <https://doi.org/10.1371/journal.pcbi.1007560>
- Paik, I., Kwak, T., and Kim, I. (2019). Capsule Networks Need an Improved Routing Algorithm.
  arXiv:1907.13327.
- Sabour, S., Frosst, N., and Hinton, G. E. (2017). Dynamic Routing Between Capsules.
  arXiv:1710.09829.
- Sundararajan, M., Taly, A., and Yan, Q. (2017). Axiomatic Attribution for Deep Networks.
  ICML, PMLR 70:3319--3328 (cited by the protocol; not re-checked here).
