# MotifCaps and PGCaps: state of the evidence, diagnosis, and what to test next

Review written 2026-12-09 at the owner's request ("atualize o contexto e avalie a fundo as
questões da MotifCaps e PGCaps ... busque na literatura possíveis soluções e correções").
It is a reading aid, not a spec: nothing here changes a contract, gate, or decision. Results are
cited by research-log entry; all MotifCaps runs are exploratory and synthetic, and the only
project-data run is the PGCaps trio pilot (R-818, validation rows only).

## 1. What the two names mean here

- **MotifCaps** is the synthetic prototype: stem convolution (kernel 6), primary capsules, and a
  dilated motif-capsule layer (window 9, dilation 4, 38-nt reach, four motif types), followed by
  one of several class layers. It is the lab in which the mechanism is diagnosed
  (`src/capsprom/models/motif_caps.py`; R-608 to R-866).
- **PGCaps** (promoter-grammar capsule network) is the application on the same motif-layer
  family: motif capsules vote for a TSS position through learned per-type offsets Δ and widths
  σ, promoter capsules gather the votes per candidate position t, and the C10 head classifies
  over t (`src/capsprom/models/pgcaps*.py`; proposal in
  `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` section 3).

## 2. What has been established

| Finding | Entries |
| --- | --- |
| The original motif layer stays at chance: the motif capsules die (norm 0.005 falling to 0.001) and the loss sits at log 2 from epoch 2 | R-608, R-617 |
| The squash stops the gradient at both ends: dead with a small start, saturated with the default class gain log(N/2) | R-617, R-636, R-652 |
| A 38-nt dilated motif layer learns planted spacing when read by max + linear (0.96 to 0.99); the class layer, not the motif layer, was the blocker | R-621 |
| Heads that average over all positions (T3, plain mean) die at every capsule dimension; C10 learns in about 9 of 10 seeds, its failures mostly saturated | R-644, R-652, R-703 |
| Max-pose routing and an early max-length shortcut make capsule routing learn in 10 of 10 seeds on the spacing task; top-k pooling fails from k = 4 | R-654, R-669, R-703 |
| The shortcut helps the built-in class layer by training the motif detectors early: without it the layer first exceeds 0.8 at a median epoch of 34; with the shortcut removed after epoch 5 to 10, the layer stays above 0.8 from epoch 8 to 11 | R-806, R-846 |
| Class layers with a per-position bias (C10, built-in) solve a long-range order task by absolute position: on positions shifted out of the training range they score 0.07 to 0.22, below chance | R-846 |
| Without that bias, C10 still learns the spacing task (9 of 10) | R-846 |
| Only a pose-relative head transfers to shifted positions, but it learns in 3 of 10 seeds | R-846 |
| Detectors pretrained on motif identity and frozen let a 9-parameter position readout solve the order task in 10 of 10 seeds | R-846 |
| The relative head fails through a first-epoch collapse of the motif capsules into a log-2 plateau. Learners escape it at random; soft-argmax and pairwise offsets make it worse; initial-weight scaling only reshuffles which seeds learn | R-866 |
| With pretrained detectors fine-tuned at learning rate 0.01, the relative head is at 0.96 after one epoch in 6 of 10 seeds, then loses it | R-866 |
| PGCaps pose agreement: v1 saturated and Δ never moved (R-690); √N scaling made it dead (R-709, R-714); scale normalisation fixed the promoter layer but C10 saturated (R-719); without C10 the geometry trains but learns "a box is present" (R-722); class-sum normalisation and pairwise type agreement made it learn (R-741) | R-690 to R-741 |
| The class loss does not identify the TSS: the agreement point lands at a seed- and start-dependent offset; a TSS term in the loss (C7) anchors it (96 % within 2 nt on synthetic rows) | R-742, R-750, R-773 |
| On the trio every PGCaps arm is below the G3 lock (W0) by 0.08 to 0.28 mean MCC; pose agreement adds +0.028 and −0.017 over PG1; *P. putida* collapses (PG2pv5 13 of 25 folds) | R-818 |
| The shift robustness of the R-818 arms is the training shift, not the architecture: W0 trained with the same ±10 nt shift (W0s) retains as well or better, and all four contracted comparisons label as "the training shift explains the robustness" | R-989 |
| Host float differences flip borderline seeds (seed 8 of the relative arm learned on bioserver02 and not on bioserver04) | R-866 |

## 3. Diagnosis: five problems, ranked by how much they block the architecture

### 3.1 Start collapse: the capsules die before the task signal arrives

This is the recurring failure (R-608, R-617, R-621, R-709, R-714, R-866) and the side-chat
inventory also finds it in pilot S (R-400, R-401). The mechanism, as far as the probes show:

- In the first epoch the cheapest way to cut a random output's loss is to shrink it, so every
  capsule norm falls toward zero and the loss settles at log 2.
- Near zero the Sabour squash maps a norm s to about s², and two squashes in series (motif then
  class) compound this to s⁴ (R-714 measured class lengths below 1e-11). The gradient that
  would revive the detectors is then of order 1e-5 to 1e-6 (R-866 probe 2).
- Escapes happen when a seed's start already holds a usable detector, which is why the learned
  share is a seed lottery and why host float order can flip it.

Literature agrees that this is a known capsule pathology rather than a quirk of our data.
Mitterreiter et al. (AAAI 2023) prove that capsules starve under small activations and weights
and that a dead capsule does not recover. Everett et al. (2023) show that the number of dead
capsules grows with depth and tracks accuracy. Tsai et al. (ICLR 2020) find that removing
LayerNorm from capsule poses makes predictions uniform, i.e. the same collapse. The remedies
reported there are a normalised pose (LayerNorm), a presence separate from the pose (stacked
capsule autoencoders; our PG2p), and avoiding squash chains (Efficient-CapsNet's
`exp_squash`, which is linear near zero).

What we have *not* tried, and what the literature suggests:

1. **A normalised pose with a separate presence before the class layer.** The pose is divided by
   its norm (or LayerNorm), and presence is passed as a scalar (sigmoid or the pre-squash norm
   through a softplus). This removes the s² chain at its source. Tsai et al. warn of training
   jitter when LayerNorm acts on low-dimensional poses (ours are 8-dimensional), so a plain
   unit-norm pose is the safer first form. Untested anywhere in the network for MotifCaps (the
   side-chat search of the glossary, 2026-12-09).
2. **Learning-rate warm-up (F4).** The collapse happens in the first epoch, when Adam's
   adaptive step is noisiest. Liu et al. (ICLR 2020, RAdam) attribute warm-up's benefit to that
   early variance; a follow-up argues that RAdam itself is Adam with a fixed warm-up. Either
   way a few epochs of small steps is the standard, cheap guard against an early collapse.
3. **A companion loss on the motif layer (deep supervision).** Lee et al. (AISTATS 2015) attach
   a classifier to intermediate layers precisely against vanishing gradients. Our early
   shortcut (R-703, R-846) is an instance of this and is the best-supported fix we have. It
   works only where motif presence carries class information. That holds on real promoters and
   on the PGCaps generator, which has one-box negatives, but not on the pure order task,
   which was built so that presence carries none.
4. **An output bias that starts away from the log-2 plateau.** Lin et al. (focal loss, ICCV
   2017) set the final bias from the class prior to stabilise early training. For a balanced
   binary task this does not apply directly, but the same idea for the *presence* units of
   PG2p (start presence at a moderate value, not 0.5 of a dead input) is worth noting.
5. **A restart rule (F2) and the floor-patience rule (F3, R-713, R-796).** These do not fix the
   cause, but they turn a seed lottery into a bounded cost. F3 already met its adoption test on
   the residual v2 collapses (R-796). Both read only training loss or validation MCC per fold,
   which the contracts already allow.

Not worth repeating: scaling the initial motif weights (R-617, R-866), the class gain start
(R-617), J/N or mean vote scaling (pilot S), and `exp_squash` inside C10 (R-703; it may still
help the max-pose or relative heads, untested there).

### 3.2 Saturation at the other end

C10 failures are mostly saturated (R-652). PGCaps v3 saturated through an unbounded C10 gain
(R-719), and v4's class-sum normalisation (C5) removed that. The fix is known and in PGCaps.
For MotifCaps heads, bounding or normalising the class sum is the same lever. Saturation
logging (R-636) should stay in every new arm.

### 3.3 Absolute position: the heads learn a template, not a grammar

This is the most consequential new finding for PGCaps.

- R-846 shows that a per-position bias lets C10 and the built-in layer solve an arrangement
  task by absolute position, and that the rule they learn inverts on shifted positions.
- PGCaps uses C10 with that default bias (`bias="position"`, one bias per candidate TSS position
  t; `src/capsprom/models/pgcaps.py` line 160).
- On the trio every positive has its TSS at index 60, so the C7 TSS term is constant on project
  rows (R-775). The ±10 nt training shift was added for exactly this reason.

So the hypothesis of the side chat (2026-12-09) is plausible but not measured: part of what
PGCaps learns on real windows may be a positional template rather than the motif geometry. The
R-818 shift test is not a clean check, because the PGCaps arms were trained with the shift and
W0 was not.

That confound has since been resolved against it (shift control, R-989). W0 trained with the
same ±10 nt shift — arm W0s, the lock otherwise unchanged — retains under shift as well as the
PGCaps arms or better: median retention inside the training range −0.059 / −0.050 / −0.012
against PG2v5's −0.068 / −0.056 / −0.032 (*C. pneumoniae* / *E. coli* σ70 / *P. putida*), and
all four contracted comparisons label as "the training shift explains the robustness". The
collapse of W0 under shift that R-818 showed (−0.30 to −0.41) is a property of how W0 was
trained, not of what PGCaps's geometry adds. So the R-818 shift test says nothing either way
about the positional template; the evidence for the template is the synthetic reading below.
One observation recorded and not acted on: PG1 retains more than W0s *outside* the training
range on both read datasets (−0.073 against −0.150, −0.121 against −0.181).

Measured since on the synthetic v5 generator (R-880): PGCaps v5 does learn its TSS band as an
absolute position. Trained on block offsets 10 to 16, it scores MCC 0.69 to 0.80 in range and
about 0 on offsets 25 to 31, with or without the C10 bias. The stem, primary and motif layers
are exactly translation equivariant; position enters at the motif-to-TSS kernel, where the
finite motif-centre range (18.5 to 61.5) and the spread of the learned offsets Δ leave C6 only
a narrow band of t where two types can agree. Bounding |Δ| ≤ 15 restores offsets 0 to 15 but
not the right side; padding the input lets Δ grow past the block and anchor on the padding.

What the literature uses instead of absolute bias is relative position: Enformer's attention
depends on the distance between positions, not on their indices, and translation-invariant
attention is reported to help language models. For our heads this means a bias that depends on
the *distance between* candidate positions or motif instances, or no bias at all, which R-846
showed is enough for C10 on the spacing task.

Where the two architectures already use relative position, and where they do not (point
raised by a side chat, 2026-12-09):
- **PGCaps, relative below the head.** In the pose-agreement layer each motif at position p
  votes for a TSS at p + Δ_type with width σ, so two types agree only when their distance matches
  the difference of their offsets, and C6 reinforces this. Unlike Enformer, the distance term is
  one learned offset per type, not a learned function of the distance between every pair.
- **PGCaps head, absolute.** C10 has one bias per candidate t, and C7 targets index 60.
- **MotifCaps, relative only within 38 nt.** The motif layer is convolutional, with weights
  shared over positions. The class heads in `src/` (built-in, C10, `position=True`) are
  absolute; the relative heads exist only in the diagnostic scripts (R-846, R-866).
- **Missing from both:** a learned distance bias b(d) in the head, in place of C10's
  `bias[j, t]`. It is a lighter variant of the relation-network head in section 4 and fits
  test A3.

### 3.4 The relative head needs live detectors, and a stable way to keep them

The pose-relative head is the only head that generalised to new positions (R-846), so it is the
head the architecture should be built on, but it inherits problem 3.1 in its worst form: on
the order task presence gives no signal, so nothing wakes the detectors.

- Soft-argmax (Levine et al. 2016; Finn et al. 2016 use a learned temperature) is the standard
  differentiable localiser. It needs a peaked map, so it cannot help while the maps are flat.
  R-866 is consistent with that: 0 of 10 seeds learned.
- A pairwise term that multiplies two tiny lengths is smaller still at the start (R-866).
- Detectors that already recognise motifs solve the task at once. The open question is how to
  keep that solution: freeze the detectors (R-846 test 3, stable), give them a lower learning
  rate, or keep a companion loss on them.
- On real data, identity labels do not exist. The label-free routes are:
  - the companion loss of 3.1;
  - stem filters initialised from published consensus boxes (TTGACA, TATAAT, the extended −10
    TG). Tools exist (eugene's `init_motif_weights`), but the literature does not show a
    general accuracy gain from motif initialisation, only interpretability and faster motif
    recovery;
  - self-supervised pretraining, which is already in the external-resource register.

### 3.5 PGCaps on project data: the gap is below the geometry

R-818 says more than "pose agreement does not help".

- PG1, with no pose layer at all, is already 0.08 to 0.28 below W0, and the pose layer moves it
  by only ±0.03.
- The motif layer itself has never been measured against W0 on project data: PG0 (motif layer +
  max + linear) was left out of the synthetic stage and of the trio pilot.
- Before more geometry, the question to settle is whether the stem and motif layer (kernel 6, 4
  motif types, 38-nt reach) can represent real promoters as well as the G3 stem (kernel 9 to 13,
  tuned).

Real σ70 promoters are richer than the two-hexamer benchmark:

- an extended −10 (TG at −14/−15);
- a discriminator near −6/−5;
- spacer sequence effects (T at −17/−18);
- an A/T-rich UP element of about 20 bp upstream of the −35;
- degenerate boxes;
- several sigma factors mixed in one set (F-227).

Four motif types and one 38-nt reach may simply be too little, which proposal 3.7 (K ≥ 8)
already anticipated.

### 3.6 Measurement noise

With 10 seeds, a learned share of 10 of 10 still allows a 28 % failure rate. Host differences
flip borderline seeds (R-866). Arms that will be compared should run on one host, and a gate on
the learned share should use 20 seeds or be read as a screen (proposal 3.7, item 4).

## 4. Candidate designs from the literature

| Design | Source | What it would fix | Cost |
| --- | --- | --- | --- |
| Unit-norm (or LayerNorm) pose + scalar presence before the class layer | Tsai et al. 2020; Kosiorek et al. 2019; our PG2p | Squash chain in the start collapse (3.1) | Small: one head option |
| `exp_squash` in the relative and max-pose heads | Mazzia et al. 2021 | Gradient near zero (3.1) | Small: option exists |
| Learning-rate warm-up, restart rule, F3 floor patience | Liu et al. 2020; R-713, R-796 | Early-epoch collapse; seed lottery (3.1) | Small: training only |
| Companion max + linear loss on motif presence, annealed | Lee et al. 2015; R-703, R-846 | Detectors that never wake (3.1, 3.4) | Small; the shortcut code exists |
| No per-position bias, or a relative (distance) bias, in C10 inside PGCaps | Avsec et al. 2021 (Enformer); R-846 | Positional template (3.3) | Small: `bias="none"` exists |
| Learned distance bias b(d) between motif instances or candidate positions, in place of C10's per-position bias | Enformer's relative positional encodings (Avsec et al. 2021) | Positional template (3.3), keeping C10 | Small to medium |
| Relation-network head: a shared MLP on pairs of top motif instances with their signed distance, summed | Santoro et al. 2017 | A translation-invariant grammar that does not depend on agreement geometry (3.3, 3.4) | Medium: new head, about 50 lines |
| Lagged cross-correlation of motif maps (a "spacing histogram": Σ_p a(p) b(p + d) for d in a range), then linear | gapped k-mers (Ghandi et al. 2014) as the classical analogue | A non-capsule control for any grammar claim: if this matches PGCaps, the capsule geometry is not what helps | Small |
| Stem filters initialised from consensus boxes | eugene `init_motif_weights`; Koo and Eddy 2019 | Label-free head start for detectors (3.4) | Small; no accuracy gain shown in the literature |
| Self-routing (a per-capsule routing network, no agreement loop) | Hahn et al. 2019 | Removes iterative routing as a collapse source | Medium |
| Readable-syntax baselines (ARGMINN, BPNet soft syntax, ExplaiNN) | Tseng et al. 2024; Avsec et al. 2021; Novakovsky et al. 2023 | Benchmarks for "interpretable grammar" claims, which are PGCaps's real strength (R-818 diagnostics) | Reading only, for the thesis |

## 5. Recommended test plan

The order is chosen so that each step decides whether the next is worth running. Steps A1 to A4
are synthetic, cheap, CPU on one host, and need no contract under the standing rule. Steps B1
to B3 use project data and each needs its own contract.

**A1. Keep the motif capsules alive (relative head, shifted order task, 10 seeds, bioserver04
only).** This is the four-arm batch proposed on 2026-12-09, extended by one arm:
- warm-up (F4);
- restart rule (F2);
- unit-norm pose + scalar presence;
- `exp_squash`;
- pretrained detectors with a 10× lower detector learning rate, the stable form of R-866's
  pretrained arm.

Reading: learned share in range, transfer when shifted, and the escape epoch.

Result (R-877): `exp_squash` learned in 8 of 10 seeds (reference 3), the restart rule and the
slower pretrained detectors in 6, warm-up in 4, the unit-norm pose in 0; learned seeds keep
their accuracy when shifted. Combinations were not tested.

**A2. Does PGCaps use absolute position?** On the PGCaps v5 generator, train with candidate
positions restricted to one range and validate with the promoter shifted beyond it, as in R-846.
Compare three arms:
- PG2v5 as is;
- PG2v5 with C10 at `bias="none"`;
- PG2v5m.

This directly tests the hypothesis of 3.3, reuses the v5 code, and is the most informative
single run for PGCaps.

Result (R-880): all three arms reject shifted positives (shifted MCC about 0), so the template
is not the C10 bias; see 3.3 for where position enters and the fixes tried.

**A3. Grammar heads against a non-capsule control.** On the same shifted PGCaps generator,
compare:
- the best head from A1;
- a relation-network head;
- the lagged cross-correlation control;
- PG2v5 (or its A2 winner).

If the cross-correlation control matches the capsule heads, "grammar through capsule agreement"
is not what earns accuracy, and the thesis argument for PGCaps should rest on interpretability.

**A4. Companion loss on a task where presence is partly informative** (the PGCaps generator, with
one-box negatives). Compare the shortcut as an annealed companion loss against the plain model.
This is the label-free fix that can transfer to real data.

**A5 (low priority, after A1 and A2). Multi-kernel stem.**
- **Task:** a synthetic extended −10 (TG before TATAAT against another dinucleotide), plus a
  version with degenerate boxes.
- **Arms:** kernel 6; kernels 6/9/15 at matched parameters; kernel 15 alone. 10 seeds, one
  host.
- **Branch alignment:** valid convolutions cropped to the grid of the largest kernel with
  centres aligned, one capsule type per scale. No 'same' padding, which leaks absolute position
  at the edges (R-806).
- **Readout:** accuracy, and whether the filters learn whole motifs.
- **Expected gain is modest.** Multi-kernel gains are reported outside promoters (4mC
  methylation, enhancers), without a single-kernel control at matched parameters. Promoter
  "multi-scale" models are mostly multi-scale tokenization. Koo and Eddy (2019) find filter size
  matters little when later layers can reassemble partial motifs, which the dilated motif layer
  can.
- The main reason to run it is interpretable whole-motif filters for PGCaps, or a stem deficit
  found by B1 (W0 uses kernel 9 to 13, PGCaps 6). On real data it enters only as a B3 arm with
  K = 8.
- Assessment by a side chat, 2026-12-09, from abstracts only.

**B1. PG0 on the trio** (motif layer + max + linear against W0), with K = 4 and K = 8 and with
the A1 stability fix. It locates the R-818 gap: if PG0 is already far below W0, the problem is
the stem and motif layer, not the head.

**B2. PGCaps with the A-stage fixes on the trio,** under a new contract (bias none or relative,
the A1 stability fix, the shift kept), with the shift test repeated for W0 trained under the same
shift so that the comparison is between architectures.

Half of B2 is done and does not need repeating: the shift test was run for W0 trained under the
same shift (shift control, R-989), and the architectures do not separate — the retention of the
R-818 arms is the training regime. Only the A-stage fixes on the trio remain.

**B3. Biology-informed motif layer.** This step only follows a positive B1 or B2. Its parts:
- K = 8 types;
- a reach that covers the UP element (−60 to −40) as well as the −35 and −10;
- stem filters initialised from consensus boxes, as a label-free arm.

**Execution plan for the A tests** (side chat, 2026-12-09; not yet approved).
- **Rule:** each test runs whole on one host (all arms, all seeds, and its reference), because
  host float differences flip borderline seeds (R-866).
- **Round 1:**
  - bioserver04: A1, about 50 fits plus 10 to rerun the R-846 relative reference on that host,
    at most 12 in parallel;
  - bioserver02: A2, about 30 fits, 8 in parallel, after a one-epoch smoke test of the PGCaps v5
    code in the Docker image. A4, about 20 fits on a PG2v5m base, can follow it there.
- **Round 2:** bioserver04: A3, about 50 fits, including PG2v5 rerun on that host. It depends on
  A1 and A2.
- **Later:** A5 only on its trigger.
- **Both rounds:** killed fits are retried automatically.

**Label-free routes to live detectors on real data** (the owner liked all three, 2026-12-09,
side chat: "Gostei das três opções"; none is approved to run). In suggested order:

1. **Annealed companion loss** (A4, then in B2).
   - A max-over-positions + linear output on motif presence, trained on the class label, with a
     weight λ that starts high and decays.
   - Report accuracy with and without it: a λ that does not decay leaves the model on PG0
     (R-806).
   - The shortcut code exists. It cannot work on the pure order task, where presence carries no
     class information, so it is tested on the PGCaps generator.
2. **Stem filters initialised from consensus boxes** (a cheap arm beside PG0 in B1, and in B3).
   - TATAAT and TTGACA as log-odds against background. The extended −10 TG needs kernel ≥ 9.
   - Only some filters are initialised, the rest random, and all stay trainable.
   - Use literature consensus, not RegulonDB PWMs (EULA).
   - σ70 only, given the sigma-factor mix (F-227).
   - The literature shows interpretability and faster motif recovery, not an accuracy gain.
3. **Self-supervised pretraining of the motif layer**, only if the first two are not enough.
   - Masked prediction, contrastive, or intergenic against coding from the annotation.
   - It needs the external-resource leakage discipline.
   - It must be paired with frozen detectors or a lower detector learning rate at fine-tuning:
     R-866 showed that full fine-tuning at 0.01 destroys pretrained detectors.

Not recommended now: more geometry in the pose layer, soft-argmax on its own, products of
presences while capsules are small, top-k pooling beyond k = 2, and changing the initial weight
scale.

## 6. Open questions for the owner

1. Should A1 to A4 run as one exploratory batch on bioserver04, or should A2 run first, because
   it tests the absolute-position hypothesis for PGCaps directly?
2. For B1, should PG0 be added to the existing trio pilot contract as a new version, or under a
   separate contract?
3. Should the relation-network head and the cross-correlation control be added to the PGCaps
   proposal (section 3.7), since they bear on the thesis argument for capsules?

## 7. Sources

Project entries are cited by number above. External sources:

- Mitterreiter et al. 2023. Why capsule neural networks do not scale: challenging the dynamic
  parse-tree assumption. AAAI. https://arxiv.org/abs/2301.01583
- Everett et al. 2023. Vanishing activations: a symptom of deep capsule networks.
  https://arxiv.org/abs/2305.11178
- Tsai, Srivastava, Goh and Salakhutdinov 2020. Capsules with inverted dot-product attention
  routing. ICLR. https://arxiv.org/abs/2002.04764
- Hahn, Pyeon and Kim 2019. Self-routing capsule networks. NeurIPS.
  https://papers.nips.cc/paper/8982-self-routing-capsule-networks
- Paik, Kwak and Kim 2019. Capsule networks need an improved routing algorithm. ACML.
  https://arxiv.org/abs/1907.13327
- Mazzia, Salvetti and Chiaberge 2021. Efficient-CapsNet. Scientific Reports (cited in the
  PGCaps proposal).
- Kosiorek, Sabour, Teh and Hinton 2019. Stacked capsule autoencoders. NeurIPS (cited in the
  PGCaps proposal).
- Liu et al. 2020. On the variance of the adaptive learning rate and beyond. ICLR.
  https://arxiv.org/abs/1908.03265 ; critique: https://arxiv.org/abs/1910.04209
- Lee, Xie, Gallagher, Zhang and Tu 2015. Deeply-supervised nets. AISTATS.
  https://proceedings.mlr.press/v38/lee15a.html
- Lin, Goyal, Girshick, He and Dollár 2017. Focal loss for dense object detection. ICCV.
  https://arxiv.org/abs/1708.02002
- Santoro et al. 2017. A simple neural network module for relational reasoning. NeurIPS.
  https://arxiv.org/abs/1706.01427
- Finn et al. 2016. Deep spatial autoencoders for visuomotor learning (spatial soft-argmax with
  learned temperature). https://arxiv.org/abs/1509.06113
- Avsec et al. 2021. Effective gene expression prediction from sequence by integrating long-range
  interactions (Enformer; relative positional encodings). Nature Methods.
  https://pmc.ncbi.nlm.nih.gov/articles/PMC8490152
- Avsec et al. 2021. Base-resolution models of transcription factor binding reveal soft motif
  syntax (BPNet). Nature Genetics. https://pmc.ncbi.nlm.nih.gov/articles/PMC8812996
- Tseng et al. 2024. A mechanistically interpretable neural network for regulatory genomics
  (ARGMINN). https://arxiv.org/abs/2410.06211
- NeuronMotif: interpreting motif combination rules of CNN neurons.
  https://pmc.ncbi.nlm.nih.gov/articles/PMC10104575
- Ghandi, Lee, Mohammad-Noori and Beer 2014. Enhanced regulatory sequence prediction using gapped
  k-mer features. PLoS Computational Biology. https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4102394/
- Koo and Eddy 2019. Representation learning of genomic sequence motifs with convolutional neural
  networks. PLoS Computational Biology (cited in the PGCaps proposal); motif initialisation
  tooling: https://eugene-tools.readthedocs.io/en/latest/api/eugene.models.init_motif_weights.html
- σ70 promoter elements (17-bp spacer, extended −10 TG at −14/−15, discriminator, spacer
  sequence, UP element): https://pmc.ncbi.nlm.nih.gov/articles/PMC3130263 ,
  https://academic.oup.com/nar/article/39/12/5109/2411244 ,
  https://pmc.ncbi.nlm.nih.gov/articles/PMC8088511
- Capsule models in regulatory genomics: CapsEnhancer 2024
  (https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11267569/), CapsNetYY1 2023
  (https://bmcgenomics.biomedcentral.com/articles/10.1186/s12864-023-09217-4), Depicter 2021
  (https://pmc.ncbi.nlm.nih.gov/articles/PMC8522485), CapsProm 2021
  (https://arxiv.org/abs/2112.03710). None of them models motif spacing explicitly.
