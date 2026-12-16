# Tuned CapsProm consolidation and a promoter-grammar capsule network (proposal)

## Status

Drafted 2026-12-05 at the owner's request (R-655): compare the recent CapsProm studies,
name the most promising options, choose a "best version" of Tuned CapsProm (G3), and propose
a capsule architecture designed for promoter recognition. This is a proposal only. Nothing
here is approved, versioned, or run. No gate, contract, release, dataset, or split changed.
That sentence describes the proposal as drafted: both proposals have since been approved in
stages and run, and sections 2.0 and 3.0 record where each line stands (added 2026-12-16).
Owner decision D1 (R-655): wait for the content-pooling stage 2 and capsule-dimension readouts
before freezing the best version. D3 (R-666): Proposal B starts at the synthetic stage only
(`configs/pgcaps_synthetic_stage_v1.yaml`). D2 and D4 remain open.
No test partition was read. Every number is an inner-validation MCC on train(D) of an
exploratory run (all runs before the final protocols are exploratory and not binding).

## 1. Cross-pilot comparison on the shared trio

### 1.1 What can be compared

Pilots Q, R, S, T, U, W and Y share the same three training identities
(`cdbprom-chlamydophila-pneumoniae`, `cnnprom-ecoli-sigma70` and
`ipro-mp-15-pseudomonas-putida-kt2440`, all `orig-common-v1`), the same five inner folds,
the same per-fold criterion (best validation MCC), and seeds 42 to 44 (U and W add 45 and
46). That makes their absolute five-fold means comparable seed by seed, with these limits:

- Training settings differ. Q, R and S ran at the lock's learning rate without F1. T and Y ran
  at twice the lock's rate (the Efficient models do not read F1). U and W ran under F1 at twice
  the rate.
- Hosts differ (homegpu01 against bioserver03), which moves single seeds (R-644).
- Each pilot's own rule was set before its run; this cross-pilot reading was not, so it is
  descriptive and it chooses nothing by itself.
- Pilot P used an older data identity (`cdbprom-prokaryotic-…`) and is not in the table.

Anchor: the G3 lock with dynamic routing under F1 at twice the lock's rate (W0, identical to
U0), the training of the G3 refit v2 and v3. Seed SD of W0's five-fold mean: 0.006, 0.007,
0.002 (R-591).

### 1.2 Paired differences against the G3 lock (W0)

Median over shared seeds of (arm − W0), five-fold mean MCC. Columns: *C. pneumoniae* /
*E. coli* σ70 / *P. putida*. Computed from the returned `plan_state.json` files in
`outputs/remote_snapshots/` (script in the session scratchpad, not committed).

| Arm | Family | Δ vs W0 | Collapses (folds < 0.05) | Parameters vs lock |
| --- | --- | --- | --- | --- |
| W3, orthogonal votes + pruning | OrthCaps, dynamic routing | +0.013 / +0.008 / −0.005 | 0 | lower |
| T3-i6-o16 | SparseCapsProm, smaller capsules | +0.008 / +0.001 / +0.002 | 0 | ≈ 0.2 to 0.3 |
| Q0, the G3 lock at its own rate, no F1 | dynamic routing | +0.015 / −0.004 / −0.005 | 1 | 1.0 |
| R0, the same | dynamic routing | +0.009 / +0.002 / −0.001 | 1 | 1.0 |
| T3, SparseCapsProm at the lock dimensions | sparse mask | +0.008 / −0.004 / −0.004 | 0 | 0.17 to 0.24 of T0 |
| W4, full OrthCaps head | entmax pooling | +0.010 / −0.004 / −0.006 | 0 | lower |
| U1, oriented RC head | dynamic routing | −0.022 / −0.006 / +0.006 | 0 | — |
| T0-i4-o4, dense S2g, smallest capsules | attention pooling | −0.007 / −0.016 / −0.013 | 0 | 0.18 to 0.24 of T0 |
| S2g, T0 (the Efficient base) | attention pooling | −0.021 to −0.032 / −0.026 to −0.031 / −0.011 to −0.020 | 0 | — |
| T2, shared votes alone | sparse votes | −0.107 / −0.001 / +0.027 | 0 | — |
| W1, pruning alone | OrthCaps | −0.097 / −0.007 / −0.011 | 0 | — |
| R1, R3, R4, U2, U3 (RC and signed heads) | — | −0.02 to −0.17 / −0.04 to −0.17 / −0.01 to −0.16 | up to 4 | — |

From the stem normalization (10 seeds), symmetry (10 seeds) and F1 rate pilots, on the two
datasets they share with W0: F1 at the lock rate +0.011 / +0.003, SB2 (learned class bias)
within ±0.005 of SB0, N0 (stem normalization) collapses on *P. putida* (15 of 50 folds).

### 1.3 Readings

1. **No arm beats the G3 dynamic-routing lock by δ = 0.01 on two of three datasets.** The
   closest are W3 (+0.013, +0.008, −0.005), Q0 at the lock's own rate (+0.015, −0.004,
   −0.005) and the T3 family (within ±0.01). All are inside about two seed SDs of W0.
2. **The Efficient attention-pooling base (S2g, T0) is the weakest live family**: 0.02 to 0.03
   below the lock on all three datasets, at every capsule dimension of pilot Y. SparseCapsProm
   (T3) closes that gap with a fifth of the parameters but does not pass the lock.
3. **The capsule-dimension search (R-629 to R-650) tunes that weaker base.** Its readout
   compares the new lock (D) with the Efficient lock (E), not with G3. To matter for the best
   version, D would need to gain about +0.03 over E. Pilot Y found differences of at most
   +0.027 across the whole T0 grid. Expect a parsimony result, not a gain over G3.
4. **Training fixes, not architecture, removed the failures**: F1 removed collapse (0 of 800
   folds, R-485, R-636) and SB2 removed most late starts (129 to 21 of 350, R-593) at no MCC
   cost. Twice the rate makes training faster, not better.
5. **The second input is the only signal of a gain above noise.** Pilot P's A4 (one-hot plus a
   3-mer and GC branch fused at the capsule set) gave +0.010, +0.030, +0.026 against A0
   (R-239). It ran on the older data identity and was never combined with the G3 lock. E10
   plans it only as an ablation.
6. ***P. putida* sits at a ceiling of 0.38 to 0.42** for every arm. The ceiling is consistent
   with label noise (F-227, F-228), so no architecture can be read there.
7. **Against the CNNProm reimplementation (G1)**, the G3 refit v2 is ahead on all 36 datasets
   of contract v2. The median seed-paired difference of the five-fold mean is +0.031 (range
   +0.003 to +0.117; at least +0.01 on 33 of 36). The G3 lock was chosen on the same folds and
   G1 was not tuned, so the gap is optimistic. E3 and E4 settle it with the test protocol.

## 2. Proposal A: the best version of Tuned CapsProm (G3)

### 2.0 State of the line (added 2026-12-16; the proposal below is as drafted)

Everything from 2.1 on is the proposal as written on 2026-12-05 and is left unchanged. This
section records what has been run since. The research log governs. **Every ranked addition and
every lever that was run came back negative, so the v3 lock of 2.1 stands — now by measurement
and not only by argument.**

- **The consolidation pilot of 2.2 was run as pilot K and no arm helps (D2 accepted R-825,
  contract approved R-829, readout R-839).** Arms K1 to K4 on the shared trio, seeds 13, 29, 42,
  71 and 101, 300 of 300 fold jobs, no collapsed fold. Median paired difference against the K0
  anchor on *C. pneumoniae* / *E. coli* σ70 / *P. putida*:
  - **A1, the 3-mer and GC second input (K1):** −0.038 / +0.012 / +0.023. Up on the two larger
    sets with the information control met (K1 − K2 is +0.050 / +0.026 / +0.028), but down on the
    small set, so the rule is not met and it is not adopted. It is the one descriptive lead the
    pilot left: the vector branch carries information beyond the one-hot input on the larger
    sets, and any further use is a new question read on GC-matched negatives (F-203).
  - **X2, shift augmentation (K3, ±2 nt):** −0.051 / +0.005 / −0.040. It blurs the position
    signal the lock uses, which is the risk 2.3 named. (A ±10 nt shift later became the W0s arm
    of the PGCaps shift control and costs 0.03 to 0.12 unshifted MCC, R-989.)
  - **X3, exponential first layer (K4):** −0.099 / −0.046 / −0.007, with median best epochs 47,
    42 and 16 against 27, 15 and 5, so it trains slowly and near the 50-epoch cap.
- **A2 was never run as proposed, and its line was stopped.** T3-i6-o16 was not an arm of the
  approved pilot. Content-pooling stage 2 kept no content arm, the search study gave locks t48,
  t24 and t22 (R-783), and the owner stopped the SparseCapsProm 36-dataset search on both hosts
  (R-851, R-852). **A3 was never re-tested**; it rests on the pre-proposal evidence (R-591).
- **The levers that were run.** X1, seed ensemble: **stability only** — median gain +0.0002 at
  k = 2 to +0.0026 at k = 10 over the 36 datasets, with the gain sitting on the low-MCC iPro-MP
  sets (R-670). X4, lock boundary: descriptive, **the locks sit on frozen-space edges mostly
  through rule B** (a median of 3 edges, only 1 of 36 locks is the best trial, best minus lock a
  median 0.007), and the search criterion points only weakly past them (R-780). X5, label noise:
  pilot Z ran, **no arm helps** and the G3 loss stays as it is (R-777). **X6 was never run** and
  remains a proposal. Beside them, the primary-kernel pilot J, proposed after this document,
  also found nothing: kernel 5 does not help, the frozen space's lower bound is not binding
  (R-826).
- **D1 stays open by the owner's decision, and now waits for a dimension search (R-996).** The
  two readouts it waited for have landed, and in practice the G3 refit v3 is the tuned CapsProm
  the thesis experiments use: the routing ablation (E8, R-864) and the token-representation
  ablation (E9, R-867, test reading R-960) run at its locks, with test partitions read under
  their own releases. Put to the owner on 2026-12-16 with that cost stated, the answer was
  "Espere a busca": the v3 refit is not frozen as the best version until a G3 search with
  capsule-dimension axes has run, the step R-838 points to and that nobody has drafted yet. The
  lead behind it is parsimony — the same MCC at 28 % to 42 % of the lock's parameters — not
  accuracy. What was declined is the formal freeze, not the configuration.

### 2.1 Recommendation: freeze the G3 refit v3 as the best version

The G3 lock with dynamic routing, F1 and SB2 at twice the lock's rate
(`configs/capsprom_g3_local_final_v3.yaml`, approved R-635). It already carries everything the
pilots kept, and nothing that they rejected:

| Component | Status | Evidence |
| --- | --- | --- |
| Per-dataset lock from the frozen space (rule B) | kept | F-219, R-335 |
| Dynamic routing (uniform routing is equivalent) | kept | R-457, R-461 |
| F1, vote sum over √N | kept | R-485, R-636, M-20 |
| SB2, learned per-class bias | kept | R-593, R-637 |
| Twice the lock's rate, Adam, no decay, no dropout, patience 15 | kept | R-497, R-527, R-538 |
| Residual stem blocks | rejected (b0 stays) | R-647 |
| N0 stem normalization | rejected | R-485 |
| OrthCaps pruning, orthogonal votes, entmax head | not kept | R-591 |
| RC equivariance, oriented and signed heads | not kept | F-226, R-565 |
| Embedding and physicochemical inputs | not promoted | R-239 |

Freezing it does not need the dimension study, stage 2 of content pooling, or the Efficient
readout to finish: none of them can change the G3 lock without a separate contract.

### 2.2 Candidate additions, ranked

Each is one factor on top of the v3 lock and needs a trio pilot with the usual rule
(δ = 0.01, two datasets up, none below −δ, no added collapse) before any 36-dataset change.

| Rank | Addition | Expected gain | Cost | Main risk |
| --- | --- | --- | --- | --- |
| A1 | Second input: the A4 3-mer + GC branch fused at the capsule set | +0.01 to +0.03 on two of three (pilot P) | small; code exists | A4 was measured on the old identity and at the reference configuration, not at the lock; the gain may come from GC, which F-203 equalizes in recon |
| A2 | SparseCapsProm head (T3 at d_in ≤ d_out, e.g. i6-o16) as a parsimony variant | none in MCC; 0.2 to 0.3 of the parameters | one trio pilot | collapses when d_in > d_out (R-626); a positional mask, not routing (R-610 to R-612) |
| A3 | W3 (orthogonal votes + pruning) | +0.01 on two datasets, below the rule | one trio pilot | labelled harmless, not helpful (R-591); slower symmetry breaking |

Recommended: a single "consolidation pilot" with arms v3 (anchor), v3 + A1, v3 + A6 (the A4
information control) and T3-i6-o16 under v3 training, seeds 42 to 46, on the trio. That is 4
arms × 3 datasets × 5 seeds × 5 folds = 300 fits, about 3 to 4 h on bioserver03 (from pilot T
and W fit times).

### 2.3 Further levers for G3 (added R-655, owner request)

Levers beyond the additions of section 2.2, none run yet (X1, X2, X3, X4 and X5 have since been
run, all negative or descriptive; see 2.0). Each needs its own versioned contract
and is read on inner validation of train(D) only.

| Rank | Lever | Rationale and evidence | Cost | Main risk |
| --- | --- | --- | --- | --- |
| X1 | Seed ensemble and weight averaging: mean prediction of the final fits' seeds; EMA or SWA over the last epochs | Between-seed SD of the lock reaches 0.06 (F-193); the late plateau is noisy (F-150); the 10 final fits per dataset exist | very low; scoring is CPU, on bioserver04 | gains mostly stability, not inner MCC; needs a rule for comparing an ensemble with single models |
| X2 | Shift augmentation of ±1 to 3 nt | Never tested; RC augmentation hurt because windows are oriented (F-226), while a small shift keeps orientation and mimics TSS uncertainty | low; one arm in the consolidation pilot | blurs the position signal the lock uses (F-203) |
| X3 | Exponential activation in the first layer | Cleaner, more robust motif filters in genomic CNNs (Koo and Ploenzke 2021); also the stem of Proposal B | low; one line | may slow the start; check late starts |
| X4 | Check whether the G3 locks sit on the boundary of the frozen space | The Efficient locks hit kernel 9, stride 2 and batch 64 (R-450); not checked for G3 | descriptive; no training | widening an axis is a new search contract |
| X5 | Label-noise handling on low-MCC sets: label smoothing, a robust loss, co-teaching, or PU learning with intergenic negatives as unlabeled; scored with the original labels | Low-MCC iPro-MP sets have 4 to 30 times more suspect labels (F-227); suspect positives lack the −10 box (F-228) | medium; own contract on all 36 datasets | confusing noise with a weak model; must not cost the clean sets (iPro-MP 01, 09, 11) |
| X6 | Pretraining on the cross-organism recon pools, then per-dataset fine-tuning | Small sets (646 rows for *C. pneumoniae*) could gain; pools of 165 to 193 thousand records already exclude cross-dataset neighbours (F-208); E15 is the starting point | high; a new model identity, not a G3 change | transfer may dilute organism specificity; leakage audit of the pools against each dataset's test partition |

Already tested and not to be repeated without new evidence: residual stem blocks (R-647), stem
normalization N0 (R-485), weight decay (R-497, R-527), dropout, OrthCaps pruning and orthogonal
votes (R-591), RC equivariance and oriented or signed heads (F-226, R-565), embedding and
physicochemical inputs (R-239), learning rates above twice the lock's.

Suggested order: X1 first (nearly free); then X2 and X3 as arms of the consolidation pilot of
section 2.2; X4 as a descriptive check; X5 and X6 last, as separate contracts with a thesis-scope
decision.

## 3. Proposal B: a promoter-grammar capsule network

### 3.0 State of the line (added 2026-12-16; the proposal below is as drafted)

Everything from 3.1 on is the proposal as written on 2026-12-05 and is left unchanged. This
section records what has been run since, so the design is not read as untested. The research
log governs; the glossary entry "Promoter-grammar capsule network (PGCaps)" holds the full
chronology with every contract path.

- **The synthetic stage took five versions to pass.** v1 (approved R-667): neither arm passed
  the gate (R-690). v2 with the agreement-layer corrections C1 to C3 (R-705): the probe sat at
  chance, because √N scaling made the layer dead (R-709, R-714). v3 adding the vote-sum scale
  normalisation C4 (R-717): the promoter layer was fixed but C10 saturated, probe P1 failed
  (R-719). v4 adding the class-sum normalisation C5 and pairwise type agreement C6 (R-725): the
  geometry trains, but the class loss does not identify the TSS (R-742, R-750). **v5 adding a
  TSS term to the training loss, C7 (R-757): both tested arms pass, PG2v5 and PG2pv5, with the
  TSS within 2 nt in about 96 % of accepted positives (R-773).** So stage 1 of 3.5 is cleared,
  by the v5 contract and not by the v1 one.
- **The trio pilot was run and is negative (R-791, readout R-818).** Arms PG1, PG2v5, PG2pv5
  and PG2v5m against W0, pilot W's G3 lock under F1 at twice the lock's rate, seeds 42 to 46,
  inner folds only. **Every arm is below the lock, by 0.08 to 0.28 mean MCC.** The pose layer
  moves PG1 by +0.028 and −0.017, so the gap sits below the geometry: PG1, with no pose layer,
  is already far below W0. *P. putida* collapses (PG2pv5 in 13 of 25 folds). Under 3.5 item 3,
  a negative trio means the search and the 36 datasets are not entered.
- **The shift robustness read in the trio is the training regime, not the architecture
  (R-989).** The PGCaps arms trained with a ±10 nt shift and W0 did not. The shift control
  (contract R-919, release R-933) added W0s, the same W0 trained with that shift: it retains
  under shift as well as the PGCaps arms or better, and all four contracted comparisons label
  as "the training shift explains the robustness". Nothing in the trio supports a claim of
  translation tolerance for the grammar head.
- **On synthetic data the head learns absolute position.** PGCaps v5 learns its TSS band as an
  absolute position: trained on block offsets 10 to 16 it scores about 0 on offsets 25 to 31,
  with or without the C10 bias (R-880). The fixes tried since have not resolved it — relative
  pair binding in place of C6 (R-907), the cosine learning-rate decay that worked for MotifCaps
  (R-983), and the dilation study, which passed no arm and keeps window 9 with dilation 4
  (R-881). Padding alone carries the bounded model across the shifted offsets (R-984) — and what
  that leaves open, as the session that ran it puts it, is whether the padding corrects the
  mechanism or only moves the boundary far enough not to bite at those offsets; the two are
  different things for whoever picks this up. That is the open design problem of the line;
  `docs/motif_capsule_architecture_review.md` section 3.3 carries the diagnosis and the test plan.
- **Not run.** PG0, PG3 and PG4 of the ladder in 3.4 were never run on project data; stage 3 of
  3.5 was never entered. All PGCaps runs are exploratory, on inner validation folds or
  synthetic rows; no test partition has been read at any point.

### 3.1 What a promoter model must capture

- **Motifs**: degenerate boxes (σ70 −35 and −10, the extended −10, the discriminator, TATA in
  archaea) at different strengths. F-203 places the largest class difference on these
  elements.
- **Grammar**: the relative position of two motifs (σ70 spacer 15 to 19 nt), tolerant to
  shifts. A fixed positional mask cannot represent it, and neither can a single motif.
- **Context**: coding versus non-coding background (F-204), GC, and oriented windows (F-226).
- **Heterogeneity**: iPro-MP sets mix sigma factors and internal TSSs (F-227, F-228), so the
  grammar must be learned, not hard-coded.

Capsules fit this naturally if the pose of a motif capsule is its position: lower capsules can
then vote for where the promoter's TSS is, and agreement between a −35 vote and a −10 vote is
exactly the spacing rule. The project's capsule heads have not used pose this way: dynamic
routing at the lock votes on content vectors, S2g and T3 learn a fixed positional mask
(R-610 to R-612), and the only head that followed content (C10) has no explicit geometry.

### 3.2 Evidence the design rests on

| Finding | Source |
| --- | --- |
| A dilated motif-capsule layer reaching ≥ 38 nt learns planted spacing (0.96 to 0.99) when read by max + linear | R-621 |
| A content-dependent class head (learned query, cosine, sum over √k: C10) learns spacing in 9 of 10 seeds; 1 in 10 collapses to a fixed map | R-623, R-644 |
| Heads that average over the full support stay at chance on spacing; the plain mean dilutes one informative capsule | R-623 |
| Learned query and sum over the support make pooling content-dependent on the synthetic shift test; content did not beat the plain mean on presence tasks | R-622 |
| Saturated squash marks collapse in every family; F1-type scaling prevents it | R-636 |
| A small learned class asymmetry removes late starts | R-593 |
| Exponential first-layer activations give cleaner, more robust motif filters in genomic CNNs | Koo and Ploenzke 2021 |
| Max pooling and filter size control what first-layer filters learn | Koo and Eddy 2019 |
| One filter per unit (ExplaiNN) or attention that exposes motif instances and syntax (ARGMINN) make motif grammar readable | Novakovsky et al. 2023; ARGMINN 2024 |
| Pose agreement as routing: matrix capsules with EM routing | Hinton, Sabour and Frosst 2018 |
| Sparse attention routing with pruning (OrthCaps) did not help here | Geng et al. 2024; R-591 |
| Capsule promoter predictors in the literature (CapsProm, Depicter, iPromoter-CLA) use content routing, with no explicit spacing | Moraes et al. 2021; Zhu et al. 2021; docs/related_work.md |

### 3.3 Architecture

Working name: promoter-grammar capsule network (PGCaps). Input: an oriented 81-nt one-hot
window.

1. **Motif stem.** A convolution with exponential activation in the first layer only
   (Koo and Ploenzke), kernel 9 to 13 as in the G3 space.
2. **Motif capsules.** The dilated motif-capsule layer of `src/capsprom/models/motif_caps.py`
   (window 9, dilation 4, reach 38 nt), K motif types, one capsule per (type, position). Each
   capsule's length is presence. Part of its vector is pose: a learned offset per type that
   predicts the TSS position, and the rest is content.
3. **Pose-agreement layer (new).** Each motif capsule votes for a TSS position
   `p_i + Δ_type ± σ_type` (Δ and σ learned per type, σ ≥ 1 nt). The promoter capsule at
   candidate TSS position t gathers the votes whose predicted positions fall near t (Gaussian
   kernel), weighted by presence. Agreement between two different types at the same t is the
   spacing rule, learned with its tolerance. This is routing by agreement in which the
   agreement is geometric, in the spirit of EM routing, and in one dimension.
4. **Class layer.** Over candidate positions t: the content-dependent head C10 (learned query,
   cosine logit, sum over √k), with max over t + linear as the reference head that worked in
   R-621. The pose of the winning promoter capsule is a TSS estimate and is read out for
   interpretation, not trained against a label.
5. **Context branch (optional).** The A4 3-mer + GC branch fused at the class layer, so the
   model can use background without hiding it in motif capsules.
6. **Stability kit, from the start.** Sums scaled by √N or √k (F1, L5b); learned class bias
   (SB2); class-capsule saturation logged each epoch (R-636); no residual blocks, or the
   `bn_branch` form only (R-647).

### 3.4 Ablation ladder

| Arm | Content | Question |
| --- | --- | --- |
| PG0 | motif capsules + max + linear | Does the motif layer reach the G3 lock on project data? |
| PG1 | PG0 with the C10 class head | Does a capsule class head add to max + linear? |
| PG2 | PG1 with the pose-agreement layer | Does explicit geometric agreement add to content pooling? |
| PG3 | PG2 with the exponential first layer | Cleaner motifs, same MCC? |
| PG4 | PG3 with the context branch | Does background add once grammar is explicit? |
| PG2p (variant, added R-662) | PG2 with a scalar presence per motif capsule in place of the squashed length | Does separating presence from pose help the geometric agreement? |
| References | G3 v3 lock; T3-i6-o16; G1 CNNProm; the max-pooled CNN of stage 1 (R3) | — |

**Variant PG2p: scalar presence (owner request, R-662).** In PG2 one squashed vector carries
both presence (its length) and pose (the TSS offset and content), so the squash also rescales
the offset that the pose-agreement layer reads. PG2p gives each motif capsule a separate
presence `a = sigmoid(w·h + b)` and an unsquashed pose; the votes are weighted by `a`, as the
logistic presence unit of EM routing (Hinton et al. 2018) and the part and object presences of
stacked capsule autoencoders (Kosiorek et al. 2019). Only the motif-capsule layer changes: the
class layer stays C10 as in PG2, so PG2p − PG2 isolates the presence form. It runs beside PG2
in the synthetic stage under the same gate and enters the trio pilot only if it passes. Two
cautions: a presence head bounded only by a sigmoid can saturate like the squash did (R-636),
so presence saturation is logged with the stability kit; and a readout that becomes a linear
map of an unconstrained pose weakens the "capsules beyond the stem" contrast (E4), which is why
the class layer is left unchanged. Squash-free readouts checked in the literature (R-657):
self-routing (Hahn et al. 2019) and LayerNorm poses with a linear head (Tsai et al. 2020).

### 3.5 Staged study

1. **Synthetic (CPU, bioserver04).** The R-346 generator with σ70-like boxes, spacer 15 to 19
   with a tolerance, decoys, shifted windows, and controls carrying one box. Gate: PG2 above
   PG1 on spacing with a tolerance, PG2's TSS estimate within ±2 nt in most rows, no fixed-map
   collapse in ≥ 9 of 10 seeds.
2. **Trio pilot (bioserver03).** The ladder against the v3 anchor, seeds 42 to 46, the usual
   rule. Read *P. putida* only for collapse (ceiling).
3. **Search and 36 datasets.** Only after a positive trio, each under its own contract.

Where this stands: stage 1 passed under the v5 contract (R-773), stage 2 was run and is
negative (R-818), so stage 3 is not entered. See 3.0.

### 3.6 Benefits and risks

| | Proposal A (G3 v3 + additions) | Proposal B (PGCaps) |
| --- | --- | --- |
| Expected MCC | parity now; A1 may add 0.01 to 0.03 | unknown; the synthetic evidence is strong, project evidence is none |
| Cost | ready; one trio pilot of about 3 to 4 h | new code (pose layer), synthetic stage, then trio pilot; days |
| Interpretability | low: dynamic routing on content | high: motif types, spacing Δ and σ, a TSS estimate per row, testable against F-203 positions |
| Thesis value | settles the primary contrasts (E3, E4) on a stable model | a capsule design argued from promoter biology, which answers "why capsules" |
| Main risks | A4's gain may not survive at the lock or on recon; dimension study may distract | 1 in 10 seeds collapsed to a fixed map (R-644) and start depends on the host; small sets (646 rows) may not feed a pose layer; non-σ70 promoters need several learned grammars; designed after seeing the trio (forking paths) |
| Mitigation | one-factor trio pilots; A6 information control | seed-collapse rate as a stop rule; K ≥ 8 motif types; stability kit; held-out datasets beyond the trio for the decision |

### 3.7 Suggested improvements (added R-676; not adopted)

Suggestions drawn from the motif-capsule findings of R-644, R-652, R-654, and R-669. None is
tested, and none changes the approved synthetic-stage contract
(`configs/pgcaps_synthetic_stage_v1.yaml`); adopting any of them needs a new contract version or
a separate stage.

1. **Start and collapse.**
   - *Max shortcut from the start.* Add to the class logit a `Linear(K, 1)` on the maximum
     presence of each motif type, as the shortcut arm of R-654, where the built-in class layer
     learned only with it and then classified on its own. Report accuracy with and without the
     shortcut, or anneal it.
   - *Sparse presence before the vote sum.* Sum only the votes of the k most present capsules
     per type (k of 1 or 2) or apply sparsemax to presence; top-k routing fell to chance from
     k = 4 (R-669) and averaging heads died (R-652).
   - *Bound the class gain.* Three of four C10 failures were saturated collapses (norm 19 to
     41, R-652); cap `log_gain` or start it low, beyond logging saturation.
2. **Pose-agreement layer.**
   - *Pairwise agreement.* Combine presences of different types at the same candidate t by a
     product or minimum rather than a sum, so that two boxes of one type do not pass as a
     promoter.
   - *Initialization.* Start σ wide (about 5 nt) so that early votes meet, and spread the Δ
     starts over the window so that types do not start alike.
   - *PG2 without C10.* An arm with max over t + linear isolates the geometry from C10's
     collapse rate.
3. **Ablation ladder.**
   - Put PG0 (max + linear) back in the synthetic stage as the stable reference.
   - Add the max-pose routing arm of R-654 as the simplest capsule decision layer; PG2 should
     beat it to justify the pose layer.
   - Fix PG3 only after the fair comparison of class layers reports whether the exponential
     nonlinearity hurts C10 (R-654).
4. **Generator and gate.**
   - Separate sub-tasks: ideal boxes with hard spacing, and degenerate boxes with easy spacing,
     to tell motif failure from geometry failure.
   - Measure the within-2-nt TSS share also on rows with decoys.
   - With 10 seeds, one collapse has a 95 % Clopper-Pearson interval of about 0.3 % to 45 %;
     use 20 seeds or read the collapse gate as a screen.
5. **Project data.** K ≥ 8 types and Δ per sigma factor or per strand for mixed sets (F-227);
   a dilation fitted to the 251-nt eukaryotic window, where a 38-nt reach holds the TATA box
   and Inr but no distal elements.

First candidates: the shortcut, sparse presence, and pairwise agreement, which address the two
observed failure modes (dilution and a stalled start) with small changes.

## 4. Owner decisions

- D1. Freeze the G3 refit v3 as the best version of Tuned CapsProm (recommended), or wait for
  the dimension study and stage 2 readouts. Answered twice and still open: "Esperar os readouts"
  (R-655), then, once both readouts had landed, "Espere a busca" (R-996) — the freeze waits for
  a G3 search with capsule-dimension axes.
- D2. Run the consolidation pilot of section 2.2 (v3, v3 + A4, v3 + A6, T3-i6-o16).
- D3. Start Proposal B at the synthetic stage (code of the pose-agreement layer, CPU on
  bioserver04), or defer it after E3 and E4. Decided R-666: the synthetic stage only, under
  `configs/pgcaps_synthetic_stage_v1.yaml`; the trio pilot needs its own decision.
- D4. Whether the dimension study keeps its GPU slot ahead of the consolidation pilot.

## 5. References

- Moraes et al. 2021. CapsProm: a capsule network for promoter prediction. arXiv:2112.03710.
- Zhu et al. 2021. Depicter: computational identification of eukaryotic promoters based on
  cascaded deep capsule neural networks. Briefings in Bioinformatics, bbaa299.
- iPromoter-CLA (capsules with a Bi-LSTM); see `docs/related_work.md`.
- Mazzia, Salvetti and Chiaberge 2021. Efficient-CapsNet. Scientific Reports.
- Geng et al. 2024. OrthCaps: an orthogonal capsule network with sparse attention routing and
  pruning. arXiv:2403.13351.
- Hinton, Sabour and Frosst 2018. Matrix capsules with EM routing. ICLR.
- Kosiorek, Sabour, Teh and Hinton 2019. Stacked capsule autoencoders. NeurIPS.
- Hahn, Pyeon and Kim 2019. Self-routing capsule networks. NeurIPS.
- Tsai, Srivastava, Goh and Salakhutdinov 2020. Capsules with inverted dot-product attention
  routing. ICLR.
- Peters, Niculae and Martins 2019. Sparse sequence-to-sequence models (entmax). ACL.
- Koo and Ploenzke 2021. Improving representations of genomic sequence motifs in
  convolutional networks with exponential activations. Nature Machine Intelligence 3:258–266.
- Koo and Eddy 2019. Representation learning of genomic sequence motifs with convolutional
  neural networks. PLoS Computational Biology.
- Novakovsky et al. 2023. ExplaiNN: interpretable and transparent neural networks for
  genomics. Genome Biology.
- ARGMINN 2024. A mechanistically interpretable neural network for regulatory genomics.
  arXiv:2410.06211.
- Mallet and Vert 2021. Reverse-complement equivariant networks for DNA sequences. NeurIPS
  (R-439).
