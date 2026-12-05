# Oriented reverse-complement capsule head (proposal, pilot U)

## Status

Drafted 2026-12-03 at the owner's request ("Vamos desenvolver esta ideia"), from improvement
option 4 of R-434 and the reading of Mallet and Vert (2021) in R-439. The prerequisite of
R-434 and R-439, a fix for the fold collapse, is met: F1 (vote sum over the square root of the
primary-capsule count) was adopted in R-485.

Owner decisions of 2026-12-03 (R-535, "Aceito as recomendações das seis perguntas"): the
pilot R trio (orig-common-v1); seeds 42 to 46; `b = 8` of 16; the decision rule of section 6;
after the approved strong weight decay, dropout, and revised residual block pilots and before
pilot V; the lock's widths for the RC arms. The design is approved. The model code and its
tests exist (R-537); the diagnose step and the −10 symmetry diagnostic come with the runner.
The contract, `configs/modeling_pilot_u_v1.yaml`, is approved (R-553; drafted in R-545,
answers in R-549, R-551, R-552): F1 at twice each lock's learning rate in every arm, the
guard U2 − U3 ≥ +δ (section 6), and homegpu01 as host. The runner (R-556) and the release
(R-559) followed; the run ended on 2026-12-04 with 300 of 300 fits (R-561, R-565).

Readout (R-565): U2 passes the β guard (U2 − U3 from +0.047 to +0.089) but falls short of U1
on all three datasets (U2 − U1 from −0.031 to −0.022), so it is not kept; U1, the oriented
head, stays the RC candidate. U3 trails U1 by 0.07 to 0.11, so the head needs orientation.
The host copy of the training rows is kept for now by owner decision (R-653).

## 1. Question

Pilot R (F-226, R-430, R-434, R-523) showed three things at the G3 lock:

- sharing weights between the strands (R2) keeps validation MCC within about 0.02 of the lock;
- removing orientation, by RC augmentation (R1) or an invariant head (R4), costs 0.02 to 0.12;
- positives score higher as given than as their RC (+0.26 / +0.23 / +0.12), so the labels
  carry orientation.

Pilot U asks: **how much orientation does a promoter window need?** It tests a capsule head
whose strand-free part is exactly RC-invariant and whose only strand-breaking parameter is
one vector per class. If that head matches the unconstrained oriented head (R2), orientation
is a low-rank correction to a strand-free representation, and the head shows, position by
position, where the oriented evidence comes from.

In the terms of the literature (section 10), U2 is an approximately RC-invariant score with a
learned, bounded invariance error: an exactly invariant capsule head plus one input-independent
breaking vector per class, which is the bias on "−1" channels that exact equivariance forbids
(Mallet and Vert 2021, Theorem 3). It is not "relaxed equivariance" in the technical sense of
Kaba and Ravanbakhsh (2023), which concerns symmetric inputs mapped to less symmetric outputs;
an oriented binary label is a mis-specified invariance, not that case.

The data predict where the invariance should hold. Warman et al. (2021) show that σ70 −10
elements are often read the same on both strands at an 18 bp offset, so that 19% of E. coli
TSSs have a divergent partner, while the −35 element is directional. A score that is invariant
except along one learned direction fits that structure; U2 tests whether it is enough.

## 2. Why the decomposition must be built in

For any scalar score f, `f(x) = c(x) + g(x)` with `c = (f(x) + f(RC x)) / 2` (invariant) and
`g = (f(x) − f(RC x)) / 2` (antisymmetric). The R-430 diagnostic already reads `g` post hoc
from R0 and R2. Building the split into the model adds something only if it (a) restricts
how much the model can use orientation, and (b) attributes `g` to sequence positions without
a gradient approximation. The head below does both. A design that gave only the global split
of a score would add nothing over the post hoc diagnostic.

## 3. Model

### 3.1 Body: unchanged from R2

The stem and primary capsules of `CapsPromRC` (`src/capsprom/models/capsprom_rc.py`): RC
parameter sharing (the regular representation), so an RC of the input permutes the primary
capsules, `(+, c, t) <-> (−, c, T−1−t)`, with each pose unchanged. The stem keeps ReLU and its
bias. R-439 noted that "−1" channels inside the stem would need an odd activation and no bias;
this design puts them only in the class capsules, where squash and routing allow them (squash
depends only on the norm; routing agreement `u · v` is invariant under a signed diagonal map).

### 3.2 Signed tied routing

Each class capsule pose (`output_dim` = 16 at every lock) splits into `a` components of type
"+1" and `b` of type "−1", with `D = diag(+1 × a, −1 × b)`. The routing weights of mirrored
capsules are tied with a sign:

    W[(−, c, T−1−t)] = D · W[(+, c, t)]

(R4's tie is the case `D = I`.) Then, for an RC of the input, every vote maps to `D` times the
vote of its mirror, agreement is unchanged, the coupling is permuted, and the final pre-squash
sum satisfies `s(RC x) = D s(x)`. With F1, `s` is the coupled sum times `N^(−1/2)`.

### 3.3 Oriented bias at readout

After the last routing iteration, each class capsule gets a learned vector `β_j` in its "−1"
components only (`b` parameters per class), initialized at zero so that U2 starts as U3 and
leaves invariance only as far as training pushes it (the zero start of the G-Biases of Wu et
al. 2025), with no penalty on `β`. The class score is

    v_j = squash(s_j + β_j),   score_j = ||v_j||.

Routing iterations use `squash(s_j)` without `β_j`, so the coupling stays exactly equivariant.
Because squash is monotone in the norm, the score order of a window and its RC is fixed by

    ||s_j + β_j||² = ||s_j||² + ||β_j||²  +  2 ⟨s_j⁻, β_j⟩,
                     (invariant, c)           (antisymmetric, g)

where `s_j⁻` is the "−1" part of `s_j`. Consequences:

- with `β = 0` the score is exactly RC-invariant; `||β_j||` measures how much orientation
  class `j` uses;
- the oriented evidence is one direction per class, whatever `b` is (`b` only sets how much
  antisymmetric information routing agreement can carry);
- `⟨s_j⁻, β_j⟩ = N^(−1/2) Σ_i c_ij ⟨u_ij⁻, β_j⟩` is exactly additive over primary capsules, so
  it maps to positions (each capsule's receptive field) and types without any attribution
  method. The invariant part is quadratic and is not mapped.

The margin loss, squash, routing iterations, and training rules are unchanged; the decoder
stays unsupported, as in `CapsPromRC`.

## 4. Arms

All arms at the G3 lock of each dataset with F1, the current protocol (pilot R ran before F1).

| Arm | Model | Role |
| --- | --- | --- |
| U0 | The lock (`capsprom_basic`, F1) | Anchor |
| U1 | `capsprom_rc`, oriented head (R2 with F1) | Unconstrained oriented reference |
| U2 | `capsprom_rc`, signed tied head with oriented bias | The variant |
| U3 | U2 with `β` fixed at 0 | Invariant control: what `β` recovers |

R1 (RC augmentation) is not repeated: it removes orientation by design, and R-434 found its
loss with and without collapses. Post-hoc conjoining, the default that Zhou et al. (2022)
recommend before RCPS, is excluded for the same reason: averaging the scores of a window and
its RC gives an invariant score, the wrong prior for oriented labels. Sizes are unmatched and
reported: U2 and U3 have about the
routing weights of R4 (pilot R: R4 had 0.45 to 0.54 of R0's parameters), plus `2b` for `β` in
U2.

## 5. Readings

- **Primary.** U2 − U1, median over seeds of the paired 5-fold mean validation MCC, per
  dataset.
- **Secondary.** U2 − U3 (orientation that one direction per class recovers); U1 − U0 (R2's
  result under F1); collapse rate per arm (best validation MCC below 0.05, R-485).
- **Diagnostics, from the best checkpoint of each fold (validation folds of `train(D)` only).**
  - `||β_j||` and the share of the oriented term, `2⟨s_j⁻, β_j⟩ / ||s_j + β_j||²`, by class.
  - The R-430 diagnostic for U1 and U2, so the restricted head's `g` can be set against the
    unconstrained one.
  - Position maps of the oriented term by class, averaged over validation rows. Expectations,
    stated before the run:
    - for positives, oriented mass at the −35 box and the initiation site more than at the
      −10 box, since the −10 is often strand-symmetric and the −35 directional (Warman et al.
      2021); in human PRO-cap, ProCapNet likewise finds orientation carried by position-fixed
      core elements while most motifs act symmetrically (Cochran et al. 2024);
    - for negatives on the CNNProm E. coli set, a broad antisense-CDS signal (F-129), since
      every negative there is an opposite-strand CDS window.
  - **−10 symmetry against the oriented term.** For each positive validation row, the
    strand-symmetry score of its −10 region (the σ70 −10 PWM match of the window and of its RC
    at the 18 bp offset, after Warman et al. 2021), set against `|⟨s⁻, β⟩|`. Expectation: a
    negative rank correlation. The PWM is fixed before the run from the training rows of
    `train(D)`; no label of a validation row enters it.

These are inner-validation MCCs, never reported as performance, and no test partition is read.

## 6. Decision rule (proposed)

Pilot U does not promote a model to the lock. U2 is **kept as the interpretive variant** of
the RC family if U2 − U1 ≥ −δ (δ = 0.01) on all three datasets and `||β||` is not near 0
(otherwise U2 has become U3). Otherwise pilot U is an exploratory null, like pilot R. Any use
of U2 beyond these datasets needs a separate owner decision.

**Changed in the contract (R-551).** The guard "`||β||` is not near 0" became U2 − U3 ≥ +δ on
all three datasets. The score gap between a window and its RC is 4⟨s⁻, β⟩, and ‖β‖² enters
both orientations alike, so the norm of β does not measure the orientation it adds; the MCC
difference against U3 does, with no new constant. If U3 − U1 ≥ −δ on all three datasets, the
reading is that the head needs no orientation there. `||β||` stays a diagnostic.

## 7. Code needed (after approval, before any contract)

- `CapsPromRC` accepts F1: pass `vote_scale` to the routing layer; N0 stays refused.
- A head `signed` in `RC_HEADS`, with `rc_minus_dims` (`b`) and `oriented_bias` (on for U2,
  off for U3): the sign on the mirrored weights in `TiedRCRoutingCapsules` and `β` added after
  the last routing iteration.
- Tests in `tests/test_capsprom_rc.py`: `s(RC x) = D s(x)` on random weights (strides 1 and 2);
  exact invariance with `β = 0`; `score²` identity of 3.3 against the computed norms;
  additivity of the position map; F1 equal to the base layer's scaling.
- A `diagnose` step for section 5, on the pilot R runner pattern.

## 8. Cost

Pilot R ran 225 fits in 1 h 43 min. Four arms × three datasets × S seeds × five folds:
180 fits with S = 3, 300 with S = 5, 600 with S = 10 (about 1.4, 2.3, and 4.6 h, rough).

## 9. Questions for the owner

1. **Datasets.** The pilot R trio (C. pneumoniae, E. coli σ70, P. putida; orig-common-v1),
   for direct comparison with pilot R and its RC diagnostic; or the recon pilot trio
   (C. pneumoniae, S. typhimurium, P. putida) on homegpu01. Recommended: the pilot R trio,
   because the E. coli negatives are the one set where the antisense-CDS expectation can be
   checked.
2. **Seeds.** R-434 measured a seed SD of 0.038 on C. pneumoniae against δ = 0.01, with
   collapses; under F1 it should be lower. Recommended: S = 5 (seeds 42 to 46).
3. **Split of the class pose.** `b` of 16 components of type "−1". Recommended: `b = 8`.
   Mallet and Vert found ¾ "+1" best, but on tasks assumed invariant; here only agreement
   capacity depends on `b`. Fixed before the run, as R-439 advises.
4. **Decision rule.** Section 6 as written, or the pilot P rule of pilots Q and R.
   Recommended: section 6. The P rule decides promotion to the lock, which pilot U does not
   seek; its question is whether one breaking direction per class matches the unconstrained
   head (U2 against U1), and `||β||` guards against a U2 that has become U3.
5. **Order.** After the pilots already approved on the same hosts (strong weight decay,
   dropout, revised residual block), or before them. Recommended: after them, and before
   pilot V (R-543). Pilot U needs code, tests, a contract, and a release first, so it cannot
   start sooner than the approved pilots anyway, and they share its hosts.
6. **Widths of the RC arms.** At the lock's widths the RC arms have half the stem and
   primary filters (R2: 0.71 of the lock). Zhou et al. (2022) report that halving RCPS
   filters hurt test performance. R3, the capacity-matched form, collapsed before F1 and tied
   the lock on non-collapsed folds (R-434). Recommended: keep the lock's widths, as in pilot
   R, and report sizes; the decision rule compares U2 with U1, which share the body, so the
   capacity question does not bias the primary reading.

## 10. Literature check (2026-12-03, R-532 and R-533)

Two passes after the first draft: a first check (R-532) and a deeper one (R-533) that read the
closest precedents. The search was web-based and not systematic. "Read in part" means the
first part of the text verbatim; "abstract" means the abstract and indexing only.

### 10.1 RC handling in DNA models

- **Invariant or strand-mirrored targets.** RCPS (Shrikumar et al. 2017), the irrep theory of
  Mallet and Vert (2021, read in full in R-439), and the equivariant Bayesian CNN of Brown and
  Lunter (2019, abstract) build exact RC symmetry for targets assumed invariant or mirrored.
  Zhou, Shrikumar and Kundaje (MLCB 2022; bioRxiv v2 read in part) recommend post-hoc
  conjoining as the default and attribute the weaker results of models conjoined in training
  to overfitting; they report that halving RCPS filters hurt test performance (question 6).
  Per an extracted summary not checked against the text, they name TSS-oriented promoter
  elements as a case where strands should merge late.
- **Strand-specific profile models** (ProCapNet, Cochran et al. 2024, read in part; Borzoi,
  not confirmed in the sources read) predict two strand tracks, train with RC augmentation,
  and average the prediction with that of the RC at inference. They are not equivariant by
  architecture. The analogue for oriented windows (the RC of a positive as a "promoter on the
  other strand" label) changes the labels and the negatives and is outside pilot U.
- **Promoters treated as invariant.** Ma (arXiv 2025, read in part) calls promoter
  classification RC-invariant (human 300 bp windows) and shows that an RC-consistency penalty
  lowers MCC on strand classification. Pilot R is evidence against invariance for TSS-oriented
  windows.
- **Capsule networks on DNA.** CapsProm (the project's predecessor), iPromoter-CLA, and a
  cascaded capsule network for eukaryotic promoters (abstracts) have no RC structure. No
  RC-equivariant capsule network for DNA was found.

### 10.2 Symmetry in bacterial promoters

- Warman et al. (Nature Microbiology 2021; PMC author manuscript read in part) find that 19%
  of E. coli TSSs have an opposite-strand TSS 7 to 25 bp away, most often 18 bp, because the
  σ70 −10 hexamer reads the same on both strands at that offset; the −35 element is
  directional, and adding one on one side shifts initiation to that side. Divergent pairs
  occur in all bacteria they examined (proteobacteria and actinobacteria at 18 to 19 bp,
  firmicutes without one preferred offset). In a lacZ test of 33 horizontally acquired σ70
  sites, more than half were active in either orientation, the reverse at about half the
  forward activity.
- Consequences adopted: the expected position map puts oriented mass at the −35 and the
  initiation site more than at the −10, and a new diagnostic sets the −10 strand symmetry
  of each positive against its oriented term (section 5). The RC of a positive is not a
  TSS-anchored promoter even when divergent, since the partner TSS sits 18 bp away; the
  labels of pilot R stand.
- Human core promoters (ProCapNet) show the same pattern: orientation carried by
  position-fixed core elements (initiator, TCT, TATA spacing), most other motifs symmetric.

### 10.3 Soft, approximate, and relaxed equivariance

- **Closest mechanism: G-Biases** (Wu et al., arXiv 2408.12454 v3, 2025; read in part).
  Input-independent learnable biases are added to each group-rotated copy of every
  group-convolution filter, initialized at zero so the network starts strictly equivariant;
  groups C2 to C8; gains of 0.5 to 1.4 points on CIFAR and VOC, single runs. The equivariance
  error is governed by the non-invariant part of the bias, but the learned biases are not
  measured or interpreted. U2 differs in place (readout only, so body and routing stay exact)
  and in purpose (the breaking is one vector per class whose effect is an exact positional
  map). U2 adopts their zero start.
- **Learning the amount of symmetry.** Residual pathway priors (Finzi, Benton and Wilson,
  NeurIPS 2021, abstract) add a penalized non-equivariant path to each equivariant layer;
  relaxed group convolutions (Wang, Walters and Yu, ICML 2022, abstract) mix equivariant
  kernels with learned weights that can be read to locate breaking; non-stationary filters
  (van der Ouderaa, Romero and van der Wilk, NeurIPS 2022, abstract) learn the degree of
  equivariance by gradient. All break symmetry inside the network, with input-dependent
  effects; none gives an exact map of where the breaking acts.
- **Theory.** Petrache and Trivedi (NeurIPS 2023, read in part) bound generalization when the
  model's equivariance error differs from the data's and argue that the best model matches
  the data's; the bounds cover finite groups such as Z2 but give no constants usable in
  practice. `||β||` is a direct handle on the model's invariance error, which this pilot reads
  rather than tunes. Kaba and Ravanbakhsh (2023, read in part) define relaxed equivariance
  for symmetric inputs that must map to less symmetric outputs; for a label on which RC acts
  trivially, it reduces to plain invariance, so it does not describe U2. Smidt, Geiger and
  Miller (2021, abstract) recover breaking parameters by optimization in equivariant networks.
- **Equivariant capsules.** Lenssen, Fey and Libuschewski (NeurIPS 2018, abstract) build
  capsules with equivariant poses and invariant activations; U3 is that construction for the
  RC group.

### 10.4 Reformulations

Adopted (the model's mechanism and the arms are unchanged):

- the question is framed as an approximately invariant score with a learned invariance error,
  not as relaxed equivariance in Kaba and Ravanbakhsh's sense (section 1);
- the strand symmetry of σ70 promoters (Warman et al. 2021) motivates the design (section 1);
- `β` starts at zero, so U2 starts as U3 (section 3.3);
- the expected position map is refined (−35 and initiation site over −10), and the −10
  symmetry diagnostic is added (section 5);
- post-hoc conjoining is named and excluded (section 4);
- the width of the RC arms is question 6.

Considered and not adopted:

- breaking inside the network (G-Biases on every layer, relaxed kernels, residual paths):
  input-dependent breaking removes the exact positional map, the reason for U2, and U1
  already covers unrestricted breaking;
- a penalty on `β` (as residual pathway priors penalize their residual path): the zero start
  already makes invariance the default, and a penalty adds a weight to choose without data
  to choose it;
- an RC-consistency penalty (Ma 2025): it pushes toward invariance, which pilot R rejects;
- labeling the RC of positives as a second, opposite-strand class (the two-strand outputs of
  profile models): it changes the labels and negatives, a data question outside this pilot; it is
  now proposed on its own as pilot V (`specs/strand_label_augmentation_proposal.md`, R-530).

### 10.5 Gap and limits

No source found tests a learned, input-independent strand-breaking parameter on oriented
promoter windows, or reads oriented evidence as an exact positional map; the closest mechanism
(G-Biases) works in vision and does not interpret its biases. The search was not systematic:
web search; Mallet and Vert in full (R-439), seven sources read in part, the rest by abstract; Borzoi's strand handling and the
full text of Zhou et al. (the MLCB PDF was password-protected) were not read. A close precedent
may have been missed.
