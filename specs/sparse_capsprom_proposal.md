# SparseCapsProm (proposal)

## Status

Drafted 2026-12-01 at the owner's request, as the spec that M-14 requires before any code.
Nothing here is approved, versioned, or run. Every execution gate stays closed until the owner
answers section 10 and a versioned contract exists.

Owner decisions of 2026-12-02 (R-483): the base is S2g at the G3 lock ("G3 lock + entmax"); the
sparse map is entmax-1.5; the rank-2 positional arms T4 and T5 join the pilot ("Sim, T4 e T5");
the current step is code and a benchmark only, with no pilot run and no contract yet ("Código +
benchmark"). The model code is in commit `803493d`.

Updated 2026-12-04 (R-590) after the training-protocol pilots and the G3 refit (R-485 to
R-576), the entmax-1.5 gradient fix (R-588), and pilot W (R-560 to R-589): the training
settings of section 2, decision D7, and the relation to pilot W (section 7). Nothing was run.

Owner answers of 2026-12-04 (R-594): D3 keep `log(N / J)`; D4 bioserver03; D5 no dimension
sweeps in this pilot; D7 twice the lock's learning rate, so T0 is rerun. The draft contract is
`configs/modeling_pilot_t_v1.yaml` (270 fold jobs). The owner approved it on 2026-12-04
(R-596, "Aprovar contrato"); training stays closed until a release. The runner is written (R-597).

Pilot T ran on bioserver03 and its readout came back on 2026-12-05 (R-609): SparseCapsProm (T3)
passes the rule against T0 (+0.040, +0.027, +0.016) with 0.17 to 0.24 of its parameters and is
kept as a candidate; entmax pooling alone (T1) and shared votes alone (T2) do not pass.

Section 4a became its own draft contract on 2026-12-04 (R-601): the capsule dimension pilot
(pilot Y), `configs/modeling_pilot_y_v1.yaml`. The owner chose both bases (T0 and T3), the full
`d_in × d_out` grid in place of one factor at a time, and a draft now with approval after the
pilot T readout.

Pilot Y ran on bioserver03 and its readout came back on 2026-12-05 (R-626). For the dense base
T0 the smallest cell (`d_in` 4, `d_out` 4) stays within δ on all three datasets with 0.18 to 0.24
of the anchor's parameters, so the reduction holds. For SparseCapsProm (T3) it does not: its
smallest cells within δ each add one collapse, and T3 collapses with a saturated squash wherever
`d_in` is large against `d_out`. Both readings describe the positional-mask pooling (R-614).
The owner accepted the readout (R-628). The search for T0 with both dimensions as axes is drafted
as `configs/efficient_capsprom_dimension_study_v1.yaml` (R-629)
and approved by the owner (R-642); its code (R-643) and search release (R-646) are in place, and its
readout is drafted as `configs/efficient_capsprom_dimension_readout_v1.yaml` (R-648), before the search ends.
The search ran on bioserver03 and its rule-B locks are recorded (R-693).

Pilot T's pooling turned out to be a fixed positional mask (R-610 to R-612). Section 9a (R-616, draft) lists what must change for content-dependent pooling and a staged study to choose the best version. The owner made content dependence a goal and fixed the stage 1 design (D8 to D10, R-618).

## 1. Question

Does a CapsProm that (a) selects a sparse subset of primary capsules when it forms each class
capsule and (b) shares its vote transformation across sequence positions keep the inner-fold
validation MCC of its dense base with about a quarter of the base's parameters, and where does
its sparse support fall on the sequence?

The thesis text reserves SparseCapsProm for variants that "reduce model complexity or encourage
sparse feature interactions" (`docs/thesis/chapters/06_models.tex`). This design addresses both
with two components that a 2 × 2 factorial separates, plus two arms that give the shared votes
a rank-2 positional correction (section 3.3).

## 2. Base model

S2g, `capsprom_effcaps_pool_gain` (`src/capsprom/models/capsprom_efficient.py`): separable
primary capsules, attention pooling over the input capsules, learned per-class gain. It is the
model of the Efficient CapsProm local study (`specs/efficient_capsprom_local_study_proposal.md`).

Why S2g and not dynamic-routing G3: G3 normalizes its coupling over the output capsules, and
with J = 2 a sparse map over two outputs is nearly a linear clip. S2g normalizes over the N
input capsules (`softmax(dim=2)`), the only axis where sparsity selects something.

**Decided (D1, R-483):** the pilot runs at the S2g form of the G3 lock of each dataset, as pilot S
did, and does not wait for the Efficient study readout (R-450, R-455). The Efficient locks stay
a possible base for the search study of section 9.

Evidence from E8 (R-457, R-461): at the local G3 locks, dynamic routing is equivalent to uniform
routing on the inner folds (median D − U +0.0006 over 30 datasets), because hundreds of small
primary-capsule votes leave every coupling near 1/2 (mean |c − 1/2| = 0.0037; the deviation
shrinks as N grows). R-461 concludes that a routing variant matters only if it changes this
regime, for example with fewer or stronger votes. Sparse pooling is such a change: it gives
exact zeros to most inputs and concentrates the weight on a support.

### Training settings after the G3 refit

The G3 locks are now trained under F1 at twice the lock learning rate
(`configs/capsprom_g3_local_final_v2.yaml`; R-485, R-538, R-576), and the other training
pilots kept Adam with no weight decay, the fixed rate, no dropout, and patience 15 (R-497,
R-504, R-527, R-540). For this pilot:

- **F1 does not apply.** F1 is `vote_scaling: inverse_sqrt`, which divides the coupled vote sum
  of `DynamicRoutingCapsules` by `sqrt(N)` against squash saturation. S2g pools a weighted mean
  with a learned gain (pilot S, R-401), so it has no unnormalized sum, and the Efficient models
  do not read `vote_scaling`.
- **Twice the lock's learning rate (D7, R-594).** The doubled rate was chosen for the lock
  under F1 (R-538). Every arm, T0 included, takes twice the lock's rate, as pilot W and the G3
  refit do, so T1 can be set beside W4 (section 7); the pilot S S2g jobs, at the lock's rate,
  are no longer an anchor and T0 is rerun.

## 3. Components

### 3.1 Sparse pooling (factor P)

In `SelfAttentionRoutingCapsules` with `aggregation == "pool"`, the weights
`c[j, ·] = softmax(logit[j, ·])` over the N input capsules become

- **sparsemax** (Martins and Astudillo 2016): `c_i = max(0, z_i − τ)`, with `τ` from a sort,
  the Euclidean projection on the simplex; or
- **entmax-1.5** (Peters et al. 2019): exact zeros with smoother weights. **Decided (D2,
  R-483)** as the map of the pilot; the code computes it exactly with the sort-based algorithm.
  Sparsemax is not a pilot arm. The first version of `entmax15` gave a NaN gradient when the
  threshold term `delta` was exactly 0 (a tie at the support boundary); it stopped arm W4 of
  pilot W and was fixed in `a49001d` (R-588). The forward pass is unchanged, and no pilot T fit
  had run.

Logits, bias `b[j, i]`, gain, squash, loss, and training are unchanged. Weights still sum to 1,
so `s_j` stays a weighted mean and the gain keeps its role; its initialization `log(N / J)` is
read against the measured pre-squash norm (section 6).

Both maps are written in torch inside the model module (about 20 lines); no `entmax`
dependency.

### 3.2 Shared votes (factor W)

The vote weight `W[N, J, d_in, d_out]`, one matrix per primary capsule, becomes
`W[C, J, d_in, d_out]`, one matrix per primary channel, shared over its positions. Position
information stays in the per-capsule bias `b[j, i]` and in the pooling weights.

Parameter count on the CapsProm reference configuration (869,888 in total; N = 32 × 33 =
1,056): the class layer goes from 270,336 to 8,192. On S2g the primary capsules are already
separable (about 68 thousand against 590,080), so S2g with both factors is about 88 thousand,
roughly 10% of the reference. The counts of each arm are computed by
`efficient_parameter_count` at each G3 lock; these are reference-configuration numbers.

### 3.3 Rank-2 positional votes (factor R)

Shared votes remove every position-specific vote matrix. Factor R restores a low-rank part:
`W[i] = W[c(i)] + U[i] V[c(i)]^T`, with `U[i]` of shape `d_in × r` per primary capsule,
`V[c]` of shape `d_out × r` per channel, and `r = 2` (`POSITIONAL_RANK`, fixed, not varied).
`U` starts at zero, so each rank-2 arm starts equal to its shared arm. The added parameters are
`N · J · d_in · r + C · J · d_out · r`.

## 4. Arms (2 × 2 factorial plus rank-2 arms, at the base lock)

| Arm | Model name | Pooling | Votes | Role |
|---|---|---|---|---|
| T0 | `capsprom_effcaps_pool_gain` | softmax | per capsule | Anchor (S2g at the lock), rerun at twice the lock's rate (D7) |
| T1 | `capsprom_effcaps_entmax` | entmax-1.5 | per capsule | Effect of P |
| T2 | `capsprom_effcaps_shared` | softmax | shared | Effect of W |
| T3 | `sparsecapsprom` | entmax-1.5 | shared | SparseCapsProm |
| T5 | `capsprom_effcaps_rank2` | softmax | shared + rank 2 | Effect of R without P |
| T4 | `sparsecapsprom_rank2` | entmax-1.5 | shared + rank 2 | Effect of R with P |

## 4a. Capsule dimensions (factor D)

### Question

How do the primary-capsule dimension `d_in` (`primary_dim`) and the class-capsule dimension
`d_out` (`output_dim`) change inner-fold validation MCC and cost, and how far can each be
reduced before MCC falls by more than δ?

### Why

- `d_in` was screened from 4 to 16 only jointly with nine other axes (screenings v1 and v2,
  R-274, F-219). The frozen range 8 to 11 is the span of the three best Sobol points, not a
  measured effect of `d_in`.
- `d_out` has been fixed at 16 in every contract (from Sabour et al. 2017 and the reference
  configuration) and was never varied. With two classes scored by capsule length there is no
  measured reason for 16.
- Both set the cost of the class layer: the vote parameters are `M · J · d_in · d_out`, with
  `M = N` (per-capsule votes) or `M = C` (shared votes), and the vote tensor
  `[B, J, N, d_out]` sets activation memory. `d_in` also sets the primary pointwise
  convolution (`C · d_in` output channels).

### Arms

One factor at a time around the base lock, on T0 (dense) and T3 (SparseCapsProm), so that the
dimension effect is read with and without sparse pooling and shared votes:

| Sweep | `d_in` | `d_out` | Arms per base |
|---|---|---|---|
| D-in | 4, 6, 8, 11, 16 (the lock's own value is the anchor, not rerun) | 16 | 4 or 5 |
| D-out | the lock's | 4, 8, 32 (16 is the anchor) | 3 |
| Cheap corner | 6 | 8 | 1 |

About 8 to 9 new arms per base, 16 to 18 in total, 45 fold jobs each: about 720 to 810 jobs.
The cheap corner tests the joint reduction that a cheaper model would use; a full `d_in × d_out`
grid (about 20 cells per base) is not proposed for the pilot.

**Superseded by the owner's choice (R-601):** the pilot runs the full grid, `d_in` in
{4, 6, 8, 11, 16} × `d_out` in {4, 8, 16, 32}, 20 cells per base. The lock cell (`d_out` 16) reuses
the T0 and T3 jobs of pilot T after an equivalence check, so 19 new cells per base and dataset,
1,710 fold jobs, about 13 to 18 h on bioserver03 at the fit times measured in pilot T, rough (R-607) (`configs/modeling_pilot_y_v1.yaml`).
The one-factor sweeps above are read from the grid's row and column through the anchor.

Everything else stays at the base lock: stem, `C`, primary kernel and stride, learning rate,
batch size, gain initialization `log(N / J)` (N does not depend on either dimension), margin
loss, and training contract. The dot-product logits are already divided by `sqrt(d_out)`.

### Readout (added to section 6)

- **Curves (descriptive).** For each base and dataset: median over seeds of mean best validation
  MCC against `d_in` and against `d_out`, next to trainable parameters and measured seconds per
  epoch.
- **Smallest within δ (predeclared, not a promotion).** Per base and dataset, the smallest
  dimension whose paired difference against the anchor is at least −δ (δ = 0.01), with its
  parameter ratio. This is the pilot's answer to "how far can it be reduced".
- **Interaction with the factors.** Whether the smallest dimension within δ differs between T0
  and T3, read from the two sweeps; no significance test on three datasets.
- **Stability.** MCC-0 fits per arm (threshold 0.05) and the pre-squash norm `‖s_j‖`, since a
  small `d_out` changes the squash regime.

### What it can and cannot answer

- It measures each dimension at the base lock, not each dimension's own optimum: a small
  `d_out` might need another learning rate. A null result therefore bounds a reduction from
  below only at the lock settings.
- If a reduction holds, the search study of section 9 adds `d_in` (4 to 16) and `d_out` (4 to
  32) as search axes, under rule B of M-17 (fewest parameters within δ), which turns the pilot
  reading into cheaper locks. That breaks the axis parity with the G3 and Efficient spaces
  (`d_out` fixed at 16 there); the contract must declare it.

## 5. Protocol

As pilots Q and S: the three pilot-P datasets (Chlamydophila, E. coli σ70, P. putida KT2440)
under training contract v2; five inner folds; seeds 42, 43, 44; maximum 50 epochs, patience 15,
validation MCC at threshold 0.5; the lock's stem, primary-capsule shape, and batch size, at
twice the lock's learning rate (D7). 45 fold jobs per arm; 270 jobs for T0 to T5 on
bioserver03 (D4). Contract: `configs/modeling_pilot_t_v1.yaml` (approved R-596; read out R-609).

Never read: any test partition.

## 6. Readout

- **Primary (per arm against T0).** Median over seeds of the paired difference of mean best
  validation MCC over five folds; the pilot rule with δ = 0.01: at least +δ in two datasets and
  not below −δ in the third.
- **Parsimony reading (predeclared, not a promotion).** T3 against T0: datasets where the
  difference is at least −δ, with the parameter ratio (M-17).
- **Factorial.** Main effects of P and W and their interaction, read descriptively from the
  four arm medians of T0 to T3; the effect of R as T5 − T2 and T4 − T3. No test of
  significance on three datasets.
- **Descriptive.**
  - Support size `|{i : c[j, i] > 0}|` per class, per epoch, on validation rows.
  - Positions never in the support on training rows (dead inputs).
  - Fraction of positive-row support inside the −35 and −10 windows, and the spacing between
    active positions, read with `spacing_caps.py` tools; the same on `genomic_gc_matched`
    controls, against the GC-only reference.
  - Learned bias `b[j, i]` as a positional prior, next to the support.
  - Pre-squash norm `‖s_j‖`, class-capsule norms, learned gain (as R-397, R-418).
  - Learning curves; MCC-0 fits (threshold 0.05, as the collapse inventory).
  - Start of learning, per fold job (R-592): the epoch of the first validation MCC ≥ 0.2, and
    the epoch of class-symmetry breaking, the first epoch where the class-1 capsule norm on
    promoter rows exceeds that on control rows by at least 0.1. Both are read as distributions
    per arm, not through the fixed late-start cut at epoch 5, which on *E. coli* fell between
    the W3 and W4 medians and turned a two-epoch shift into 1 against 25 late starts.

### 6.1 Entmax support measurement

Pilot W measured only one support quantity for W4: the share of kept capsules at exactly zero
weight, per class (R-591). It gives neither the positions of the support nor its concentration,
so the pilot T runner measures the following itself. For every entmax arm (T1, T3, T4), from the best checkpoint of each fold job, on the
validation rows of that fold, with the same forward pass as scoring:

- **Support per row and class.** `k[r, j] = |{i : c[r, j, i] > 0}|` and its share `k / N`.
  Reported per arm, dataset and class: median, 10th and 90th percentiles, and the median
  split by label (promoter and control rows).
- **Positional map.** For each primary-capsule position `p` (the `positions` axis of the
  primary feature map, mapped back to the nucleotide span of its receptive field), the share
  of rows whose support contains at least one capsule at `p`, and the mean weight
  `sum over capsules at p of c[r, j, i]`; per class and per label. The span mapping uses the
  stem and primary kernel and stride of the lock and is written next to the map.
- **Motif windows.** Mass of the class-1 weights inside the −35 window (−41 to −24) and the −10 window
  (−16 to −3) relative to the TSS, which `specs/sequence_window_policy.md` does not define: the
  −10 window of pilot U plus a spacer of 15 to 19 nt (R-597), against the share those windows take of the input span
  (a uniform map gives the ratio 1); on promoter rows and on control rows.
- **Concentration.** Effective support `1 / sum_i c[r, j, i]^2` and the weight of the largest
  input, beside `k`, so a support that is large but dominated by a few inputs is visible.
- **Channels.** Share of the support taken by each primary channel; channels never in any
  support on the fold's training rows are counted as dead inputs.
- **Over training.** `k` median per epoch on the validation rows, from the per-epoch record,
  to read whether the support shrinks before or after the validation MCC rises (the late
  starts of W4 on E. coli, R-589 and the pilot W readout).
- **Softmax reference.** For T0 and T2 the same map is computed with the softmax weights
  (the effective support and the positional mass only, since `k = N`), so the sparse and dense
  pooling are compared on the same rows.

Every quantity is descriptive, reads validation rows of train(D) only, and enters no
promotion rule. The records go to a `support.json` per plan, next to `decide.json`.

## 7. Relations to other models and representations

- **G3 lock.** Remains the proposed model of the primary contrasts. SparseCapsProm is a
  candidate for E14; it enters no Holm family and no test contrast without a separate owner
  decision.
- **Uniform-routing CapsProm.** The dense extreme; uniform, softmax, and sparse pooling form one
  axis for the thesis. E8 found uniform routing equivalent to dynamic routing at the G3 locks
  (R-457, R-461), so the dense end of the axis is already measured.
- **Pilot W (OrthCaps).** Its arm W4 (W3 with the entmax-1.5 pooling of T1 in place of dynamic
  routing, a learned class gain starting at 1, under F1 at twice the lock rate) is the first
  run of the sparse pooling of this proposal (R-566, R-589). Its readout (R-591, exploratory):
  - W4 − W0 is harmless (+0.010, −0.004, −0.006), with no collapse; the pilot keeps no OrthCaps
    mechanism.
  - W4 − W3, the closest reading of the entmax pooling, is −0.005, −0.010, −0.001: the sparse
    pooling adds nothing over dynamic routing in that head.
  - The pooling is sparse only on the two larger datasets: share of kept capsules at zero
    weight, classes 0/1, 0.009/0.005 (*C. pneumoniae*, 646 rows), 0.22/0.09 (*E. coli*),
    0.37/0.22 (*P. putida*). On the smallest set entmax behaves almost as softmax.
  - W4 starts late in all 25 *E. coli* fold jobs (W3: 1), and its class-1 pre-squash norm is
    low (median 0.56 against 2.92 for class 0), with learned gains near their start of 1
    (1.02 to 1.18).

  A check of the per-epoch histories on *E. coli* (R-592) reads the late start as slower
  class-symmetry breaking, not as a vanishing class-capsule scale: W4 lengths are 0.3 to 0.6
  from epoch 1, as in W3, and both capsules keep equal norms on promoter and control rows
  until the symmetry breaks. The first MCC ≥ 0.2 comes at epoch 2 (W0), 5 (W3) and 7 (W4);
  most of the delay is in the W3 head (orthogonal votes, pruning, gain started at 1), and the
  entmax pooling adds about two epochs.

  Consequences for this pilot: entmax pooling is viable at the lock, so T1 and T3 still run;
  the start-of-learning epochs of section 6 are read against W4's, and T1 − T0 isolates the
  delay of the entmax pooling without orthogonal votes and pruning; the gain start (D3) is not
  supported as the cause, since W3 shares W4's gain of 1 and breaks symmetry earlier; the
  capsule symmetry-breaking pilot (R-578, R-593) bears on this delay; and the support measurement
  (section 6.1) tests whether the support narrows as the training set grows, as W4's zero
  shares suggest. W4 differs from T1 in its votes (orthogonal, pruned), its gain start (1,
  not `log(N / J)`; decision D3), and its full, not separable, primary convolution, but not in its learning rate
  (both at twice the lock's rate, D7), so it informs T1 without replacing it.
- **Matched CNN (G2a).** If T3 is promoted, its CNN comparator is matched by rule D3 to the T3
  count, not to the G3 lock.
- **Representations.** Sparse support is positional, so it reads directly on one-hot `k = 1`.
  It applies unchanged after an embedding or physicochemical stem. It does not apply to k-mer
  frequency features (G0).
- **Reverse complement.** The supports of the two strands need not agree; recorded, not
  enforced, in this pilot.
- **251 nt.** N grows about threefold; the parameter saving of W grows with it. Out of scope
  until a 251-nt model contract exists (M-13).

## 8. Limits and forking paths

- The base, the datasets, and the motivation come from pilots Q and S on these three datasets.
  A positive pilot supports only a search study under a new contract.
- Three datasets, one near a ceiling (P. putida, R-418), give little power near δ.
- The arms are not tuned; W changes the effective capacity at a fixed learning rate, so a null
  T2 or T3 may reflect a training mismatch, as Q and S did (R-418).
- Sparsemax with near-equal early logits can yield very small supports and concentrated
  gradients; entmax-1.5 is the safer map if only one is run.

## 9. If the pilot is positive

A local search study of T3 with the protocol of the Efficient study (K = 50, rule B of M-17),
then the step to the 36 datasets of training contract v2. Each step needs its own contract.

## 9a. Content-dependent pooling (draft, R-616)

Drafted 2026-12-05 at the owner's request after the pilot T readout. It lists what must change
for SparseCapsProm to select primary capsules by their content, and how a study would choose
among the options. The owner answered D8 to D10 on 2026-12-05 (R-618): content dependence is a
goal, and stage 1 is the adjusted design below. Stage 1 ran (R-619 to R-622); stage 2 ran
(R-633, R-641) and kept no content arm (R-691). Each stage needs its own contract and release.

### Why pilot T is not content routing

Pilot T's pooling map is one fixed map per fold, identical on every row, in every arm, T0
included (R-610, R-611). The cause was measured (R-612):

- The gain `exp(g)` starts at N/J (383 to 882) and ends within 14 % of it.
- Training sets the pre-squash norm near 1.5. The pooled vote therefore stays near 0.002 to 0.004,
  and the votes near 0.004 to 0.027.
- The agreement term of the logit goes with the square of the vote norm. It ends near 1e-5,
  while the per-position bias spreads 0.015 to 0.19.

So the bias decides the map, and entmax-1.5 turns it into a fixed sparse mask. The gain of T3
over T0 is a gain of a learned positional mask with shared votes.

### What must change: six levers

Fixing the logit scale is necessary but not enough. The sections below list every part of the
layer that keeps the map input-independent, or that would make a content-dependent map
uninformative.

**L1. Scale of the content term.** The content term must sit on the scale of the bias,
independently of the gain.

- *L1a, cosine with learned temperature.* `tau[j] · cos(û[j,i], q[j])`, already in the code
  (`cosine=True`, S2c; temperature from 10, R-411). Pilot S v3 ran it with softmax and
  per-capsule votes (R-418): the attention was active (`H / log N` 0.56 to 0.73), the training
  rows were fitted faster, and validation MCC did not improve (S2c − S2g +0.003, −0.009,
  −0.006). It never ran with entmax or shared votes. Its per-row dependence was not measured;
  `H / log N` is a mean entropy and cannot tell a fixed map from a varying one.
- *L1b, scaled dot product.* Compute the agreement on gain-scaled votes, `exp(g) · û`. This
  multiplies the term by about (N/J)² and keeps the vote norm in the logit (see L4).
- *L1c, normalized votes.* LayerNorm, or unit-normalized votes, before the agreement.

**L2. Query of the agreement.** The query is the mean of all N votes, `q[j] = mean_k û[j,k]`.
Most inputs in a promoter window are background, so this query is the background average; a
sparse map should agree with what it selects, not with the average.

- *L2a, iterated query.* `q⁽ᵗ⁺¹⁾ = Σ_i c⁽ᵗ⁾[j,i] û[j,i]`, two or three iterations. This is
  dynamic routing over the inputs with entmax in place of softmax. E8 found dynamic routing
  inert at the locks (R-457, R-461), but that was with dense couplings over two outputs and a
  vanishing agreement term; both change here.
- *L2b, learned class query.* One learned vector per class, `q[j]`, as in attention pooling with
  learned seeds (Set Transformer PMA, Lee et al. 2019). This is the simplest content
  attention, and it reads as a learned motif detector per class.

**L3. Positional bias.** The free per-position bias `b[j,i]` (J · N parameters) lets the model
learn a fixed mask whatever the content term does; S2c kept it.

- *L3a,* bias per channel only (J · C).
- *L3b,* no bias.
- *L3c,* a smooth positional prior: a few basis functions of the offset from the TSS.
- *L3d,* keep the bias but report the share of logit variance it explains (see the diagnostics
  below).

With shared votes and no positional bias, the class layer is translation-equivariant up to
the pooling. Position then enters only through the primary capsules' receptive fields, which
may cost accuracy on TSS-aligned windows. That trade-off is the question, not a defect.

**L4. Presence signal.** The primary capsules are weak: their norms are 0.04 to 0.18 after the
Hinton squash (R-612), so presence, which a capsule norm is meant to carry, is compressed.

- A cosine logit (L1a) discards the norm, so a strong motif instance and a weak one get the
  same weight.
- A dot-product logit (L1b) keeps it as a squared norm.

Options:

- *L4a,* `logit = tau · cos + beta · log |û|`.
- *L4b,* the exponential squash of Efficient-CapsNet (`exp_squash`, already in the code), which
  gives larger norms to small inputs.

**L5. Gain and normalization under sparsity.** The weights sum to 1, so the pooled vote is a
mean and the gain must be about N/J. That is the root of R-612. Under a content-dependent sparse
support of size k, the natural scale is k, which varies by row.

- *L5a,* gain initialized from the expected support instead of N/J.
- *L5b,* pool a sum over the support scaled by `1 / sqrt(k)` in place of a weighted mean, so the
  class norm can grow with the number of selected instances (a presence count).
- *L5c,* keep the mean and fix the logit scale only (L1).

D3 (R-594) kept `log(N / J)`. R-612 shows that this choice, together with the weighted mean,
is what silences the agreement term, so D3 would be reopened for the content arms only.

**L6. Spacing between selected instances.** A content-selected support says which inputs
matter, not how far apart they are. On the synthetic spacing benchmark only the spacing
capsules of R-346, whose pose carries position, recovered the planted −35/−10 spacing (median
accuracy 0.942). The motif-capsule prototype (R-608) and a pooled convolution stayed at chance.
Content pooling alone is not expected to solve that benchmark. Spacing is a separate component
(option D), and the levers above do not cover it.

Levers that do not need to change:

- *Shared votes (W).* They keep votes content-only, and T3 gained from them.
- *Entmax-1.5 (P).* With a content term on the bias's scale, its sparsity follows the logits;
  a learnable α (adaptive entmax) is a later refinement.
- *Rank-2 votes (R).* They did not help (R-609) and add position.

### Diagnostics: what counts as content-dependent

Every arm of a content study reports, on validation rows, from the best checkpoint (the
measurements of R-611 and R-612, made standard):

1. **Row dependence.** The mean total-variation distance of each row's map to the fold-mean
   map, and its 90th percentile (pilot T: at most 1.1e-4).
2. **Class dependence.** The total-variation distance between the promoter-mean and the
   control-mean maps (pilot T: at most 7.5e-5).
3. **Logit decomposition.** The variance across rows of the content term, against the variance
   across positions of the bias.
4. **Support stability.** For entmax arms, the Jaccard index of each row's support with the
   fold's majority support (pilot T: 0.9993 or more).
5. **Scales.** Primary-capsule norm, vote norm, gain, and pre-squash norm.
6. **Shift consistency (primary criterion on project data, R-618).** Shift each validation
   row by s nt, a whole number of primary-capsule strides in both directions, and fill the
   vacated edge with random bases drawn from the validation base composition (no data beyond
   the window). With m(x) the map and S the shift of the map by the matching number of
   positions, compute `D_stay = TV(m(Sx), m(x))` and `D_follow = TV(m(Sx), S m(x))`, and the
   index `D_stay / (D_stay + D_follow)`: 0 for a fixed mask, 1 for a map that moves with the
   sequence.
7. **Localization (synthetic data only).** The share of the weight mass on the capsules whose
   receptive field covers a planted motif.

Why the row distance is not the criterion: on TSS-aligned windows the motifs sit at similar
positions, so a pooling that does read content can still have a small row distance, and a
large one can come from noise. The row distance stays reported.

Content threshold (D10, R-618): an arm is *content-dependent* if its median shift-consistency
index reaches a threshold, reported beside a median row distance of at least 0.1. Both
thresholds are calibrated in stage 1, on arms whose localization is known, and fixed in the
stage 2 contract before any stage 2 fit. An arm that passes the MCC rule but not the
threshold is a positional-mask model and is reported as such.

### How to choose the best version: a staged study

Each stage needs its own contract and an owner release. Test partitions are never read.

1. **Stage 1, synthetic screen (CPU, no project data; D9, R-618).**
   - Why presence alone is not enough: a weighted mean with a gain, as in T0, also detects one
     strong motif, so accuracy on a present-or-absent task cannot separate content pooling
     from averaging. Three conditions, from a generator adapted from R-346 (81 nt):
     - (a) *fixed position:* one hexamer at a fixed offset; controls without it. The control
       condition, where a mask should tie or win.
     - (b) *random offset with decoys:* one hexamer at a random offset; controls carry several
       decoys with four of six bases right. Selecting one instance competes here with summing
       weak evidence spread over the window.
     - (c) *two motifs:* −35 and −10 boxes, each at a random offset; controls carry only one of
       the two. The support must hold more than one instance per row, where L5b matters. Spacing
       is not the label (L6 stays out).
   - Arms, on T3 (shared votes, entmax-1.5):
     - content term × bias: {L1a cosine, L1b scaled dot product, L2b learned class query with
       a cosine logit} × {free bias, L3a per-channel bias}, six arms;
     - L1a + L4a (the cosine discards the norm, so only L4a tells a strong instance from a
       weak one);
     - L5b on the two best of the six, reusing the sum scaled by the square root of the kept
       count of W4 (`capsprom_orth.py`);
     - L3b (no bias) on the best content term, synthetic only.
   - References: T0, T3, uniform pooling (the plain mean), and a CNN with global max pooling
     (the ceiling for presence detection).
   - Left out: L2a (dynamic routing was inert in E8 and costs iterations) and L4b (the
     exponential squash changes the whole primary layer and would confound the reading).
   - Design: three seeds, two training-set sizes near the trio (about 650 and 5,000 rows),
     validation rows only. The CPU cost is estimated at a few hours and is not measured.
   - Readout: localization, shift consistency, validation accuracy, and diagnostics 1 to 5.
     Stage 1 calibrates the thresholds of D10 and chooses the stage 2 arms.
2. **Stage 2, pilot on the pilot P trio (bioserver03).**
   - Base and protocol: T3 at the lock and twice the lock's rate, with the protocol, rule, and
     δ of pilot T.
   - Arms: two to four content arms chosen from stage 1 (for example L1a + L3a, L2b + L3a,
     L1b + L5b), each 45 fits, about 25 min each from the pilot T fit times.
   - Drafted (R-633, `configs/sparse_content_stage2_v1.yaml`, pending approval): C8 (L1a + L5b),
     C10 (L2b + L5b), and C12 (L1b + L3b) of stage 1 at d_out 16, with T0, T3, and the plain mean
     (R2) rerun as references, and d_out 8 and 32 for T3 and the three content arms (pilot Y,
     R-626): 14 arms, 630 fits. The content threshold of R-622 (shift consistency and row
     distance both at least 0.1, over folds with validation MCC at least 0.2) is fixed in it.
   - Rule: the MCC rule against T3 (is content better than the mask?) and against T0, with
     the content threshold reported beside it.
   - Positional analysis: the −35 and −10 window mass is then read per row, by label.
3. **Stage 3, the search study of section 9** on the version stage 2 keeps, or on T3 if no
   content arm passes. A null at stage 2 is informative: on TSS-aligned windows, a learned
   positional mask may be all the class layer needs.
   - Drafted (R-694, `configs/sparse_capsprom_search_study_v1.yaml`) and approved with D1 to
     D5 as recommended (R-695): stage 2 kept no content arm (R-691), so T3 is searched with the protocol of the T0
     capsule-dimension search, d_in 4 to 16 and d_out 16 or 32, against that search's lock.
   - Searched on homegpu01 (R-764); its rule-B locks are recorded (R-783, R-793), and the
     readout that refits both locks is drafted as `configs/sparse_capsprom_search_readout_v1.yaml`
     (R-793, R-795). Run on bioserver03 (R-827); screen positive: the T3 lock keeps or exceeds
     the T0 lock (median D − E +0.010, +0.021, +0.016) with 0.10 to 0.73 of its parameters, no
     degenerate fit; exploratory, no promotion (R-828).
4. **Optional robustness check.** Read the stage 2 models on validation windows shifted
   with real flanking sequence, not random fill. A content model should degrade less than a
   positional mask. This needs sequence context beyond the 81-nt windows and a data-policy
   check before it is designed; the in-window shift test (diagnostic 6) does not.

### Relation to pilot Y and to option D

- Pilot Y varies the capsule dimensions of T0 and T3, whose pooling is positional. The owner
  ran it now, with a caveat in its contract that its readout describes a positional-mask model
  and that its best d_out does not transfer to a content-dependent pooling; a d_out sweep on a
  content version that passes stage 2 is recorded as a follow-up interest (R-614; launched
  R-615).
- Spacing (L6, R-346) is orthogonal to content pooling. Combining both is a step after
  stage 2.

### Owner decisions for this section

Decided 2026-12-05 (R-618, "Sim, com os ajustes"):

- **D8. Scope.** Content dependence is a goal: stages 1 and 2 run before the search study.
- **D9. Stage 1 arms.** The recommended L1a, L1b, L2b, L3a, and L5b, extended with L1a + L4a,
  L3b on the synthetic data, the four references, and the three conditions of stage 1.
- **D10. Content threshold.** The shift-consistency index is the primary criterion on project
  data, with the median row distance of 0.1 reported beside it; both are calibrated in stage 1
  and fixed before stage 2.

Settled: pilot Y runs as a mask-model study, with the caveat and follow-up interest of R-614.

## 10. Owner decisions

Decided (R-483):

- **D1. Base.** S2g at the G3 lock.
- **D2. Sparse map.** entmax-1.5.
- **D6. Rank-2 arms.** T4 and T5 join the pilot.

Decided (R-594, owner answers of 2026-12-04):

- **D3. Gain initialization under sparse pooling.** Keep `log(N / J)`. R-592 does not tie W4's
  late start to its gain start of 1, so no evidence favored a change.
- **D4. Host.** bioserver03; T0 is rerun there.
- **D5. Dimension sweeps (section 4a).** Not in this pilot; section 4a needs its own contract
  after the pilot T readout.
- **D7. Learning rate (section 2).** Twice the lock's rate, as pilot W (T0 rerun, 45 more
  jobs). The owner chose it against the recommendation of the lock's rate, whose reasons after
  the pilot W readout (R-591) are kept here for the record:
  - Comparability with W4 is worth less than it seemed: W4 mixes entmax pooling with pruning,
    orthogonal votes, and a gain start of 1, no OrthCaps mechanism was kept, and W4 − W3 is
    already within δ, so T1 at twice the rate would be compared with a reading that has no
    single cause.
  - The doubled rate did not prevent W4's late starts (25 of 25 on *E. coli*, where W3 had 1),
    so it is not a reason to expect fewer late starts in T1 and T3.
  - Neither pilot isolates the rate under entmax. If T1 or T3 starts late as W4 did, a rate
    arm is a follow-up with its own contract, not part of this pilot.

## 11. Cost

Pilot S v3 fold jobs took about 36 s on homegpu01 at the lock (R-418). A CPU benchmark of the
reference configuration (N = 1,056, batch 64; homegpu01 was busy) gave, as ratios of the
training-step time against S2g (absolute times varied with host load):

| Arm | Parameters | Step ratio |
|---|---|---|
| T0 S2g | 350,274 | 1.00 |
| T1 entmax | 350,274 | 1.00 |
| T2 shared | 88,130 | 0.96 |
| T3 SparseCapsProm | 88,130 | 1.00 |
| T5 rank 2 | 123,970 | 1.09 |
| T4 SparseCapsProm rank 2 | 123,970 | 1.19 |

270 jobs at 36 to 45 s with these step ratios: about 3 to 3.5 h on bioserver03 (RTX 3060,
assumed at least as fast as the GTX 1080), rough. The dimension sweeps of section 4a, outside
this pilot (D5), would add about 720 to 810 jobs, about 8 to 11 h. No GPU benchmark was run;
the first units of the release replace the estimate.

Trainable parameters at the three G3 locks (contract counts, from `efficient_parameter_count`):

| Dataset | G3 lock | T0, T1 | T2, T3 | T4, T5 |
|---|---|---|---|---|
| *C. pneumoniae* | 818,479 | 329,839 | 64,431 | 99,011 |
| E. coli σ70 | 1,172,096 | 533,962 | 89,546 | 147,786 |
| *P. putida* | 1,294,456 | 478,412 | 113,356 | 161,196 |

T3 has 17% to 24% of T0's parameters and 8% to 9% of the lock's.

## 12. Code

Done (commit `803493d`): in `capsprom_efficient.py`, exact entmax-1.5, the pooling-map,
shared-votes, and positional-rank options of `SelfAttentionRoutingCapsules`, the model names of
T1 to T5, and `efficient_parameter_count` for them, with tests; the `entmax15` gradient fix
and its regression test in `a49001d` (R-588).

Still needed:

- Drafted (R-594): the pilot contract `configs/modeling_pilot_t_v1.yaml` and
  `tests/test_modeling_pilot_t_v1.py` (pins, arms, doubled rates, parameter counts, closed
  gates).
- Done (R-597): the runner `capsprom.modeling_pilot_t`, `scripts/run_modeling_pilot_t.py`
  (prepare, run, decide, support), and `tests/test_modeling_pilot_t.py`, including the support
  measurement of section 6.1 with a test against a direct count. The support over training is
  not measured: the engine keeps only the best checkpoint of each fold job.
- Tests: both maps sum to 1, are non-negative, give exact zeros, and match softmax shape; the
  shared-votes layer has `C · J · d_in · d_out` vote parameters and equals the per-capsule layer
  when its per-capsule weights are tied; every arm builds at the largest N of the G3 space.
- Dimension sweeps: no model code; the models already read `primary_dim` and `output_dim`
  from `CapsPromConfig`. The pilot contract lists one arm per dimension value. Test: every arm
  of section 4a builds and its parameter count equals `efficient_parameter_count`.
  Drafted (R-601): `configs/modeling_pilot_y_v1.yaml` and `tests/test_modeling_pilot_y_v1.py`
  (pins, grid, fit count, pilot T datasets and seeds, the 120 cell counts against
  `efficient_parameter_count`, closed gates). Done (R-605): the runner `capsprom.modeling_pilot_y`,
  `scripts/run_modeling_pilot_y.py` (prepare, run, decide, norms), and `tests/test_modeling_pilot_y.py`.
