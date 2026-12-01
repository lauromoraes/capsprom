# Efficient CapsProm Local Search Study (proposal)

## Status

Drafted 2026-12-01 at the owner's request ("Sim, redija a proposta do estudo"), after the
pilot S v3 readout (R-418; proposal R-421). **Approved by the project owner on 2026-12-01
("Aprovar recomendadas", R-422)** with the recommended answer to every decision of section 9:
model S2g, the G3 ranges with the learning rate widened to 1e-4 to 1e-3, the three pilot-P
datasets, and homegpu01. The study contract is `configs/efficient_capsprom_local_study_v1.yaml`;
every execution gate is closed.

## 1. Question

With a search budget equal to that of the G3 lock, does an Efficient-CapsNet form of CapsProm
reach or exceed the G3 lock on inner-fold validation MCC, and with how many parameters?

Pilots Q and S answered a narrower question: does swapping one component help *at the G3
lock*? Every Efficient arm reused the lock's stem, primary-capsule shape, learning rate, and
batch size, which a 50-trial TPE study had chosen for CapsProm with dynamic routing; no arm
was tuned. Those pilots therefore cannot say what an Efficient CapsProm reaches when its own
configuration is searched.

## 2. Evidence that motivates it (inner folds only, three pilot-P datasets)

- Q2 and Q3 come within 0.01 to 0.04 MCC of the lock with about 40 to 45% of its parameters
  (R-390).
- The routing is not the limit: S1g, S2g, and S2c match Q3 within 0.009 (R-408, R-418), and
  S2g equals Q3 at every epoch read (R-409, R-410).
- The learning curves point to a mismatch between the arms and the lock's training settings:
  the Efficient arms fit the training rows earlier (S2c reaches training loss 0.01 at epoch
  9 to 10, Q0 at 15 to 17) and reach their best validation epoch earlier, while Q0 learns more
  slowly and ends higher (R-418).

## 3. Evidence against a large gain

- On P. putida every arm, the lock included, peaks at epochs 3 to 6 near MCC 0.38 to 0.39
  and then overfits (R-418): that dataset looks data-limited.
- A search over the same axis types as G3 cannot add regularization the pipeline lacks (no
  weight decay or dropout exists in `NeuralTrainingConfig` or the capsule models).
- The three datasets were used to design every pilot arm. Any result here is a screen, not
  evidence for the thesis contrasts (section 7).

## 4. Design

### 4.1 Model

*Open (D1).* Recommended: **S2g `capsprom_effcaps_pool_gain`** (separable primary capsules,
attention pooling with a learned gain initialized at `log(N / J)`). At the lock it equals Q3
(R-409), and its gain keeps the class-capsule input on a stable scale when the search changes
the number of primary capsules `N`. Q3 itself sums `N` votes without normalization, the
fault that broke Q1 at large `N` (R-397). The search will visit `N` from a few hundred to
a few thousand, so Q3 risks saturation in part of the space.
Alternatives: Q3 (the reference form), or S2c (active attention, faster memorization,
R-418).

### 4.2 Search space

*Open (D2).* Recommended: the axes of the G3 frozen space
(`configs/capsprom_g3_frozen_space_v1.yaml`) that the Efficient model reads, with the
learning-rate range widened:

| Axis | G3 frozen space | Proposed |
|---|---|---|
| `convolution_filters` | 224 to 480 | same |
| `convolution_kernels` | 9, 11, 13 | same |
| `primary_channels` | 12 to 43 | same |
| `primary_dims` | 8 to 11 | same |
| `primary_kernels` | 7 to 15 (odd) | same |
| `primary_strides` | 1, 2 | same |
| `learning_rate` | 5.345e-4 to 7.654e-4 | 1e-4 to 1e-3, log scale |
| `batch_sizes` | 32, 64 | same |
| `routing_iterations`, `routing_gradient_modes` | searched | not read by S2g; dropped |

Why the learning rate alone: the G3 range was cut from screenings run for CapsProm with
dynamic routing (R-274), so it encodes that model's optimum, and the curves of R-418 point
to the learning rate. The lower end, 1e-4, is the published reference value. The other
ranges stay, so that the stem and primary-capsule sizes are searched over the same region as
the lock.

Not proposed: weight decay, dropout, or a learning-rate schedule. They need new code, and
G3 searched none of them, so adding them to one side only would break the parity of
section 6. The residual stem axis (R-416) stays out for the same reason: the owner kept it
out of the local G3 (E3).

### 4.3 Search protocol (identical to the G3 local study)

From `configs/capsprom_g3_local_study_v1.yaml`: one TPE study per dataset, multivariate,
sampler seed 20261110, one worker; K = 50 trials, S = 10 unpruned start-up trials, no
starting trial; trial = five inner folds of `train(D)` at seed 42 under training contract
v2 (maximum 50 epochs, patience 15, validation MCC at threshold 0.5); median pruning over
folds at rungs 2 and 4; lock by rule B of M-17 (fewest trainable parameters within 0.01 of
the study's best criterion).

### 4.4 Datasets

*Open (D3).* Recommended: the three pilot-P datasets (Chlamydophila, E. coli σ70, P. putida
KT2440, under their training contract v2 identities), as a screen. All 36 datasets would
cost about twelve times as much and belong to a later step (section 8).

## 5. Readout

For each dataset, the Efficient lock is refitted with seeds 42, 43, and 44 on the five inner
folds, the replication of pilots Q and S. The G3 lock side is the 45 Q0 fold jobs of the
pilot Q v2 plan (`85a1e788…`), reused through `with_anchor` as in pilot S, on the same host
and environment.

- **Primary.** Median over seeds of the paired difference (Efficient lock − G3 lock) of
  mean best validation MCC over five folds; the pilot rule with δ = 0.01: at least +δ in two
  datasets and not below −δ in the third.
- **Parsimony reading (predeclared, not a promotion).** Datasets where the difference is
  at least −δ, with the parameter ratio of the two locks (M-17).
- **Sensitivity.** Seeds 43 and 44 only. Both locks were chosen at seed 42, so seed 42
  carries the selection optimism of each search; this tests whether the reading depends on it.
- **Descriptive.** The lock configuration and whether any axis sits on a boundary of the
  space; the search ledger (trials, pruned, failed); learning curves as in R-418;
  class-capsule norms; the learned gain.

Never read: any test partition.

## 6. Parity with the G3 lock

| Element | G3 lock | Efficient lock |
|---|---|---|
| Trials, start-up, pruning | K = 50, S = 10, folds at rungs 2 and 4 | same |
| Selection seed, sampler seed | 42, 20261110 | same |
| Lock rule | rule B, δ 0.01 | same |
| Space derivation | screenings v1 to v3 on 36 datasets, then rule A | G3 ranges, wider learning rate, no screening |

The asymmetry left is the last row: the G3 space was narrowed by three screenings, the
Efficient space was not. A wider space with the same K is harder to search, so the
comparison leans slightly toward the lock; the readout reports this next to every number.

## 7. Limits and forking paths

- The model, the space, and the datasets are chosen after reading pilots Q (v2) and S (v1 to
  v3) on these three datasets. A positive screen is weak evidence; it supports only a step to
  the 36 datasets, under a contract written before that run.
- Three datasets, one of them near a ceiling, give little power for differences near δ.
- Exploratory: no Holm family, no test evaluation, nothing enters E3 or E15.

## 8. If the screen is positive

A successor study runs the same protocol on all 36 datasets of training contract v2
(about 9,000 inner fits before pruning, as G3). Whether its lock then joins a test contrast
is a separate owner decision under the evaluation protocol; nothing here pre-commits it.

## 9. Owner decisions needed

- **D1. Model:** S2g (recommended), Q3, or S2c.
- **D2. Space:** G3 ranges with learning rate 1e-4 to 1e-3 (recommended); G3 ranges
  unchanged; or new regularization axes (needs code and breaks parity).
- **D3. Datasets:** the three pilot-P datasets (recommended), or all 36.
- **D4. Host:** homegpu01 (GTX 1080, the host of the anchor Q0 jobs; required for anchor
  reuse) or bioserver03 (Q0 would then need a rerun there).

## 10. Cost

Per dataset 50 trials × 5 folds = 250 fits before pruning; 750 for three datasets, plus 45
refits for the readout. Pilot S v3 fold jobs took about 36 s on homegpu01 at the locks'
sizes (R-418); the search reaches larger stems and lower learning rates (longer to the
patience stop), so 40 to 90 s per fit is assumed: about 8 to 19 h before pruning, rough.

## 11. Code needed

- A search space for the Efficient model: the axes above, `model_name` fixed, routing axes
  absent; `search.py` builds `CapsPromSearchSpace`, which today assumes dynamic routing.
- A local search driver for the Efficient model that reuses `capsprom.g3_local` and its
  ledger, pruning, and lock rule.
- A refit and readout step that runs the lock with seeds 42 to 44 and reuses `with_anchor`
  and `decide` of `capsprom.modeling_pilot_q`.
- Tests: the space builds valid models across its corners (largest `N` included), and the
  protocol settings equal those of the G3 local study.
