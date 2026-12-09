# Negative-condition transfer matrix (proposal, the negative-condition pilot, NC)

**Arm codes.** This pilot's arms are `NC0` to `NC3`. They were drafted as `X0` to `X3`
(R-579), which collided with the further G3 levers X1 to X6 of
`specs/capsprom_consolidation_and_promoter_capsules_proposal.md` §2.3 (R-655) — a different
scheme, pinned in `configs/g3_seed_ensemble_readout_v1.yaml` and
`configs/modeling_pilot_z_v1.yaml` and therefore not renamed. The letters P to Z are all in
use as pilot names, so this pilot takes a subject prefix instead of a letter. R-579 and any
earlier log entry keep the old codes as written.

## Status

Drafted 2026-12-04 at the owner's request (R-579), from the side-chat decisions of
2026-12-04 on negative-control conditions. Nothing here is approved, versioned, built, or run.

Owner decisions of 2026-12-04 (side chat), carried here unchanged:

- a training condition that combines the genomic GC-matched controls with
  DeePromoter-style self-composition negatives (`dp_selfcomp`) is worth a pilot;
- all four further candidate conditions of section 3 are included, the motif pair among
  them;
- the `multi_negative` weights of `specs/negative_control_protocol.md` stay as written
  (section 4);
- hard-negative mining, cross-organism negatives, and `antisense_locus` are set aside
  (section 8).

Owner decision of 2026-12-06: a second matching caliper on the genomic controls is set
aside in all three proposed forms, on the capacity measured in F-205 (section 8, R-689).

Owner decision of 2026-12-07: question 1 of section 10 is answered. The trio is not
changed; CDBProm *S.* Typhimurium is added as a fourth dataset so that the motif pair
runs on three datasets, and iPro-MP 15 *P. putida* keeps no motif panel and is read as
the dataset-level control cell of the motif 2x2 (sections 2, 5 and 9).

Owner decision of 2026-12-07: question 2 of section 10 is answered. The distance series is
±200, ±300 and ±1000 nt, with each sign read apart, and the near step is 200 rather
than 150 because 150 is inadmissible downstream by the protocol's own margin (section 5).

Owner decision of 2026-12-07: question 3 of section 10 is answered. The four training
arms stand and no panel is promoted; the rule by which a successor pilot could promote one
is declared in section 2 and must be fixed before any panel column is read (sections 2
and 9).

Recorded 2026-12-07: the `genomic_offset` admissibility inventory has run on the four
datasets, and section 12 carries its table, the two findings that keep it from fixing a
coverage floor, and the order of work they imply. Those findings are the control protocol's
to answer, not this pilot's; nothing in section 12 is approved.

The design direction and the condition list are approved. No contract, build, code, or run
is. A data change needs a new versioned build and contract
(`specs/data_provenance_policy.md`); every gate stays closed until the owner answers
section 10.

## 1. Question

The first two exploratory rounds (R-564, R-582) found that **negative types do not
transfer**: a k-mer model trained on source negatives reaches AUROC 0.52 on `dp_selfcomp`
and 0.50 on the mononucleotide shuffle, and GC alone reaches 0.770 on the published
DeePromoter negatives against 0.500 on `dp_selfcomp` (sd 0.006 over 13 datasets).

**That premise was then narrowed, and the rest of this section says what survives it.** The
cross matrix over the 13 prokaryotic datasets (R-583) reproduced the non-transfer for k-mer
models, but the CNNProm round (R-721) found it to be a property of the k-mer
representation rather than of the conditions: a mismatched training condition costs the
CNNProm reimplementation 0.046 to 0.071 mean AUROC, against 0.113 to 0.313 for gradient
boosting on k-mers. For the positional models this project compares, `dp_selfcomp` is
therefore a harder version of the same axis, not an orthogonal one.

Two findings carry into the design instead:

- **Training on `dp_selfcomp` was the most robust of the three conditions tested**, by worst
  AUROC over the three evaluation panels: 0.835 against 0.782 for source training and 0.773
  for `deepromoter` training, with the same ordering under the one-hot regression and the
  k-mer model. This is the exploratory case for arm NC2, and for NC3 over NC0.
- **The published DeePromoter construction has no role.** It leaks composition (GC alone
  0.770), it is close to interchangeable with the source negatives for a positional model
  (0.865 and 0.905 across the two directions), and it was the worst of the three training
  conditions by worst case. It is not an arm or a panel of this pilot.

The rounds behind this section are exploratory, used linear, tree and CNNProm models on
81 nt prokaryotic windows only, and never read a test partition. They bound no claim here.

This pilot asks: **what does a model trained under one negative condition score on every
other?** The object of interest is the full train-by-test matrix, not any single number.

## 2. Training arms

Four arms, at the G3 lock with F1, on the pilot R trio and on CDBProm *S.* Typhimurium:

| Arm | Training negatives | Role |
| --- | --- | --- |
| NC0 | `source` (the dataset's own negatives) | Anchor; the current protocol |
| NC1 | `genomic_gc_matched` (`recon`, negative-control protocol v2) | Composition-matched genomic control |
| NC2 | `dp_selfcomp` | Composition-neutral self-substitution |
| NC3 | NC1 and NC2 together, under `multi_negative` | The combined condition the owner asked about |

Training is what costs; panels are inference. Every other condition of section 3 therefore
enters as an **evaluation panel only**, which gives the whole matrix for the price of four
trainings. Making a panel into a training arm is a larger and separate commitment.

**No panel is promoted (owner decision of 2026-12-07).** The four arms stand.
`genomic_offset` is not GC-matched by construction, so its residual composition gap is a
diagnostic only (section 9, R-066); training against it would train a composition detector
in part, which is the confounder this protocol exists to avoid. The two motif conditions
exist on three of the four datasets after the decision above, so a motif arm would be
absent on the fourth and would break the pairing the pilot is read by. `profile_sampled` is
the one clean candidate, and the question it raises is answered by reading its panel column
under the four arms; promoting it would ask a different question, which is not this
proposal's. R-721 also already identifies `dp_selfcomp`, which is NC2, as the most robust
training condition of the three measured there, with `deepromoter` redundant for this
model. A panel may become an arm only in a successor pilot, and only if its column shows
that no arm reaches a threshold written down before that column is read; a promotion chosen
after the reading is selection on the outcome.

The fourth dataset of the owner decision of 2026-12-07 carries the same four arms, so the
pilot is 16 trainings and not 12. It is added for the motif pair, which needs a trained
model of its own on that dataset; a panel cannot be read from a model trained elsewhere
without turning the question into cross-dataset transfer.

One generation seed is enough: seed spread of AUROC was at most 0.017 in the second round.

## 3. Evaluation panels

Seven panels per arm:

| Panel | Construction | What it isolates |
| --- | --- | --- |
| `source` | The dataset's own negatives | The current reading |
| `genomic_gc_matched` | Protocol v2 §3 | Genomic context at matched composition |
| `dp_selfcomp` | The positive cut into 20 blocks, 12 substituted by sampling the positive's own bases | Everything except the positive's own composition |
| `genomic_offset` | Same replicon and strand as the positive, window slid so the TSS leaves the anchor; distance series ±200, ±300, ±1000 nt, each sign a panel of its own | Positional specificity, with genomic context and local composition held |
| `profile_sampled` | Each position sampled from the per-column base distribution of the training positives | First-order positional composition, and only that |
| `motif_decoy` | Genomic windows with a strong motif by PWM but no TSS | Motif without promoter |
| `motif_ablated` | The positive with only the motif hexamer substituted | Promoter without motif |

`motif_decoy` and `motif_ablated` form a 2x2 with the positives and the genomic control, and
together answer whether the model does more than match a motif. They are the training-side
counterpart of what `specs/substitution_sensitivity_protocol.md` already reads as
explainability (E11).

An 81-nt window is disjoint from its positive at any `genomic_offset` shift above 81, but
disjointness is not the binding limit: the TSS margin is (section 5). The ±200 step is the
nearest admissible one in both directions. The value of `genomic_offset` is a
curve over distance, not one number.

`profile_sampled` needs no genome and no annotation, so it is the cheapest panel of all. It
completes the null ladder beside GC-matched, mononucleotide shuffle, dinucleotide shuffle
and `dp_selfcomp`, and isolates why the positional one-hot advantage over k-mers (+0.062 on
`source`) vanishes on `dp_selfcomp` (+0.009).

## 4. Ratio and loss weight

For NC3 the ratio is **1:2 in record count** (one genomic control plus one `dp_selfcomp` per
positive, since protocol v2 §3.1 fixes exactly one genomic control per positive) but **1:1
in effective loss weight**: the `multi_negative` rule of
`specs/negative_control_protocol.md` gives 50% of batch weight to positives and splits the
remaining 50% equally across negative families, so 50/25/25. The same rule forbids repeating
the positive once per family. Making the weight 1:2 would change `multi_negative` and needs a
new protocol version with its own justification; the owner did not ask for that.

### 4.1 Candidate: a PU-weighted second arm (NC3p)

Proposed, not approved. 50/25/25 stays the anchor; this would be **one further arm beside
NC3**, not a replacement, and it is the only alternative split with a justification already
written into the project.

The genomic controls carry positive-unlabeled uncertainty: absence from the TSS inventory
does not prove inactivity (`specs/negative_control_protocol_v2.md` §8, F-189, F-232; the `no_map` chain itself is closed,
every prokaryotic dataset having a primary map since E9 audit v7 and v7_1, F-235, R-803). NC3p would therefore give the genomic family **less**
weight than the source family — because it is the less reliable negative, never because it is
the easier one — with the two negative shares fixed before any run. The reading is the paired
difference NC3 − NC3p within each dataset and seed: it measures what that uncertainty costs,
which no panel of section 3 isolates.

- **Precedent.** Arm Z3 of `specs/label_noise_pilot_proposal.md` already weighs intergenic
  negatives by w = 0.5 against positives and CDS negatives at 1, citing Elkan and Noto (2008)
  and Kiryo et al. (2017). NC3p is that rule applied across negative families rather than
  within one.
- **Code.** None new. `margin_loss` in `src/capsprom/models/capsprom.py` takes
  `sample_weights` and returns the weighted mean over rows; pilot V uses it through
  `negative_class_weight` (R-658), and Z3 already requires the row's negative family in the
  training batch.
- **Where the shares may come from.** For NC3p they are declared a priori, so that the
  paired difference against NC3 reads the PU argument alone. That is this arm's design, not
  a limit of the protocol: `specs/negative_control_protocol.md` lists mixture weighting
  among the steps that use **training data only**, and forbids a held-out outcome from
  deciding anything. So a share derived inside the training partition — from row counts,
  from a declared difficulty statistic recomputed within each inner fold, or from the
  training loss itself — stays admissible; a share derived from a test panel does not. Any
  such derivation must sit inside the fold, or it leaks across folds, and it is a different
  arm from NC3p, with its own justification.
- **Cost.** One extra training arm per dataset, so five arms instead of four: 20 trainings
  over the four datasets of section 5.
- **Blocking.** A weight split other than 50/25/25 changes the output policy, so it needs a
  successor of `specs/negative_control_protocol.md` with its own version and state path
  (`specs/data_provenance_policy.md`), not a parameter change inside this pilot. The nnPU
  risk, the stronger form of the same argument, is already set aside in the label-noise
  pilot for cost.

### 4.2 Candidates: deriving the shares inside the training partition

Proposed, none approved. These are the alternatives to declaring the shares a priori, each
a **different arm** from NC3p (§4.1), and all four admissible only under the same two
conditions: the derivation reads no test panel, and it is recomputed **within each inner
fold**, since a share fitted once over the whole training partition leaks across folds. Each
would still need the protocol successor of §4.1, because the split itself changes. The `NCW`
prefix carries the pilot's own prefix because W1 to W4 are the arms of pilot W
(`specs/sparse_capsprom_proposal.md`).

| Candidate | Where the share comes from | What it assumes, and its failure mode |
| --- | --- | --- |
| NCW1 counts only | Family row counts: inverse frequency, or the effective number of samples (Cui et al. 2019) | That size is the only asymmetry. No outcome of any kind enters, so it is the cheapest and the safest. With one control per positive per family the result is close to 50/25/25, so it may measure nothing |
| NCW2 declared difficulty statistic | A statistic fixed before the run and computed on the fold's training rows: the inner-fold AUROC of a k-mer model per family, or a compositional overlap between the positives and each family | That difficulty is estimable without the model under test. Needs the statistic, its direction and its mapping to a share all declared in the contract, or it becomes selection by outcome through the back door |
| NCW3 axis of the frozen search space | Per-family share as a searched hyperparameter, selected on the inner folds like every other axis | That the share is a hyperparameter like any other. **Not recommended:** Rule B of M-17 locks the smallest configuration within δ of the best inner MCC, so the lock would trade parameter count against weighting in one criterion and stop meaning what it means today |
| NCW4 learned during training | The shares as parameters fitted from the training loss itself: uncertainty weighting (Kendall and Gal 2018) or GradNorm | That the training loss carries the information. The most defensible under the protocol, since no held-out quantity is read at all, and the most fragile: the degenerate solution is to drive the hard family's share to zero. Needs the 50% negative budget as a reparameterization, a softmax over families, and a declared floor per family |

NCW4 is the only one that turns "which family is harder" into a quantity the run estimates
rather than one the contract assumes. It is also a new mechanism with its own failure mode,
so it belongs on a synthetic benchmark first, the way the content-pooling levers were
screened before any real dataset (R-618, R-619). NCW1 is the cheap control that bounds how
much any of the others can matter.

**How much room there is, after the narrowed premise.** The CNNProm round (R-721, the
renumbered entry of the 2026-12-04 side chat) found that non-transfer between negative types
is a property of the k-mer representation rather than of the conditions: a mismatched
training condition costs that positional architecture 0.046 to 0.071 mean AUROC, against
0.113 to 0.313 for gradient boosting on k-mers, and the two directions between `source` and
`dp_selfcomp` are nearly symmetric (0.068 and 0.049). For the positional models this pilot
compares, the families are therefore not orthogonal, and the headroom any reweighting can
recover is bounded by those same small gaps. Two consequences for this section:

- Run NCW1 first and read it as the bound. If shares from counts alone move nothing, the
  three derived candidates are measuring inside the noise of a non-orthogonal axis, and the
  cost of NCW2 to NCW4 is not justified on this evidence.
- Those figures are declared a floor, not an estimate: 12 fixed epochs with no validation or
  early stopping, one seed, three folds, prokaryotic 81 nt, and no capsule model. A capsule
  run could widen the gaps and with them the room for a share to matter, so the bound is
  provisional and is re-read, not assumed, if the architectures of §2 are measured under
  mismatched conditions.

## 5. Scope

- **Datasets.** The pilot R trio: CDBProm *C. pneumoniae*, CNNProm *E. coli*, iPro-MP 15
  *P. putida*; and CDBProm *S.* Typhimurium, added by the owner decision of 2026-12-07 so
  that the motif pair runs on three datasets.
- **Motif panels do not cover the trio.** F-203 puts the largest positive-control
  per-position difference on the -10 box in 23 bacterial datasets, on the TSS in iPro-MP 08,
  09, 19 and 23, on the TATA region in the two archaea (iPro-MP 11, 21), and on the **-35
  box in CDBProm *C. pneumoniae***. iPro-MP 15 *P. putida* is one of the five weak-signal
  datasets of F-203 (largest difference at most 0.19, at 0 to +2), and F-198 also lists it
  among the four with no TSS signature at index 60 (purine 0.53). So:

  | Dataset | Motif for `motif_decoy` and `motif_ablated` |
  | --- | --- |
  | CNNProm *E. coli* | -10 box |
  | CDBProm *C. pneumoniae* | -35 box (F-203), with -10 as a secondary read |
  | CDBProm *S.* Typhimurium | -10 box |
  | iPro-MP 15 *P. putida* | **none; no motif panel** |

  The motif panels therefore run on 3 of the 4 datasets. Question 1 of section 10 is
  decided: the trio stays and *S.* Typhimurium is added, rather than a dataset of the trio
  being replaced. Declared before any run, as the reason for that choice: *S.* Typhimurium
  is in none of the exception lists of F-203, so its largest positive-control difference
  sits on the -10 box like the other 23 bacterial datasets; E9 audit v6 verified all 981
  of its positives at offset 0 (F-233); it is already the third member of the recon pilot
  trio (R-449); and it uses no RegulonDB row, so its build and its panels may both run on
  bioserver03 (section 7 of the control protocol v2). F-203 is a training-only descriptive
  statistic and this is the only use made of it here, which is why the reason is written
  down before the pilot runs. Its `source` negatives carry 7 records of 99 nt (F-034,
  F-035, an off-by-one in the authors' sampling), which the NC0 arm inherits.
- **`genomic_offset` admissibility, and why the near step is 200 nt.** The machinery exists
  for all 36 datasets: build config v3 produced every `recon` panel and audit v2 passed all
  36 (F-202) using the 100-nt margin around every positive locus and every E9 v4 map TSS.
  But a fixed offset removes the freedom to re-draw a candidate, so admissibility must be
  measured per positive and per offset. The window is not centred on the TSS: it is 60 nt
  upstream, the TSS, and 20 downstream, which is where the 100-nt margin comes from (60
  upstream plus 40, R-036, control protocol v2 section 3.2). A window displaced by *d*
  therefore spans [d - 60, d + 20] and must fall entirely outside [-100, +100], so the
  admissible range is *d* > +160 downstream and *d* < -120 upstream. The proposed +150
  fails: its window spans +90 to +170 and crosses the margin. -150 passes, with 29 nt to
  spare. The series is therefore ±200 (39 nt of clearance downstream), ±300 and
  ±1000. Verified in the code as well as in the protocol: `excluded_intervals` builds
  [t - r, t + r + 1) around each TSS and `non_overlapping_slots` fits whole windows inside
  the free runs, so the whole window must clear the margin.
- **Two rules this panel needs before any build.**
  - *Collision between neighbours.* Control protocol v2 section 3.2 rejects a window that
    overlaps another selected control. At a fixed offset there is no redraw, and two
    positives less than 81 nt apart produce overlapping windows. Declare the rule first:
    drop both, drop one by a fixed order, or relax that exclusion for this panel and
    report the overlap. Without it the admissibility check has no answer to give.
  - *The statistic to report.* F-195 measured disjoint slots per positive under a free
    search with the GC caliper (2.92 in iPro-MP 10 to 128 in CNNProm *B. subtilis*). At a
    fixed offset there is one candidate per positive per offset, so the quantity is the
    fraction of positives whose single window is admissible, per dataset, per replicon and
    per offset. That check reads coordinates only, is cheap, runs before the panel is
    built, and its result may still cut the series. Measured on 2026-12-07 for the four
    datasets of this section (R-822): section 12 carries the table and the reason it cannot
    yet fix a coverage floor.
- **The four TSS-only and the two archaeal groups** are out of scope here; they matter only
  if the pilot is ever extended past the four datasets of this section.

## 6. Reusable code

- **The -10 PWM builder already exists:** `build_pwm` in
  `src/capsprom/modeling_pilot_u.py:210` (log2 odds, hexamer search at offsets -16 to -8 via
  `MINUS10_STARTS`), built per fold from training positives only, so it is already fold-safe.
  `minus10_symmetry` and `minus10_pwms` sit beside it. Both motif panels reuse it; no new
  motif code is needed for a -10 panel. A -35 panel for *C. pneumoniae* needs its own offset
  range, which is the only motif code this pilot adds.
- `dp_selfcomp` generation exists only in `dp_negatives2.py` (`bee3a4cd…`), which is not in
  the repository. A pilot needs it inside `src/capsprom/`, with the inheritance rule of
  section 7.

## 7. Leakage rule (the largest risk in the design)

Every condition derived from a positive (`dp_selfcomp`, `motif_ablated`, `profile_sampled`)
or from its locus (`genomic_offset`) **inherits that positive's homology group and
partition, and the pair is indivisible.** A `dp_selfcomp` negative keeps about 40% of its
positive; without this rule any number it produces is leakage, not performance.

## 8. Set aside, with reasons

- **Hard-negative mining** (scan the genome with a first-pass model, keep the top-scoring
  non-TSS windows): it couples the negative set to a model, so each architecture would get
  its own set and the comparison would stop being paired. If it is ever used, the mining
  model must be fixed, single, and declared before any run.
- **Cross-organism negatives:** the cluster-out transfer design already answers organism
  generalization.
- **`antisense_locus`** (same coordinates, opposite strand): ranked below the four chosen
  conditions because its value overlaps pilot V's orientation work, and F-129 means it is
  already implicit in the native condition of the CNNProm datasets. If it ever enters, it
  needs the divergent-TSS exclusion of `specs/strand_label_augmentation_proposal.md` §4
  (Warman et al. 2021: 19% of *E. coli* TSSs have an opposite-strand TSS at 7 to 25 bp,
  mostly 18).
  - **That window is bacterial and does not carry to the two archaeal datasets.** The same
    paper puts the divergent offset at 17 to 19 bp in proteobacteria and actinobacteria,
    15 to 17 bp in *H. pylori*, and 10 to 12 bp in *B. subtilis* and *B. amyloliquefaciens*,
    all inside 25 bp; in archaea it is tens of bp, its extended data giving 34 to 62 bp for
    *H. volcanii* (iPro-MP 11) and a predominant 52 bp, less often 36 bp, for
    *T. kodakarensis* (iPro-MP 21). A 25-bp exclusion would find no divergent partner in
    either archaeal dataset and would silently exclude nothing. If this condition, or any
    other reuse of that exclusion, ever covers them, the window is set per taxon and
    recorded before the run. Pilot V ran on bacteria only, so no result of its is affected
    (R-688).
  - **Citation caution.** The paper's discussion assigns 34 bp and 36 bp to *H. volcanii*
    and *T. kodakarensis* in the reverse order from its results, so an archaeal number is
    taken from the typeset article and not from the author manuscript read here.
- **A second matching caliper on the genomic controls** (owner decision, 2026-12-06, R-689),
  in any of the three forms proposed: CpG observed/expected, soft-masked repeat fraction, or
  genic fraction. F-205 measured the capacity of controls matched on GC (caliper 4) **and** on CDS
  class over the 28 annotated `recon` datasets: that one extra caliper drops disjoint
  intergenic slots per intergenic positive below 1 in iPro-MP 02, 04, 05, 06, 10, 16 and 21
  (0.33 to 0.93), and on one replicon of iPro-MP 03, 17 and 19, against 3.0 to 128 slots
  under GC alone. The binding limit is disjoint intergenic windows, not the existence of a
  matched candidate. With roughly three slots per positive in the tightest datasets, a second
  caliper exhausts the candidate space and changes the positive composition of the
  dRNA-seq-rich iPro-MP sets. The genic-fraction form is additionally impossible in the
  eukaryotic datasets, where 4 of 14,515 Human negatives are non-genic
  (`specs/eukaryotic_annotation_covariates.md` §3), so there is no fraction to match.
  The settled route for a compositional confound is an evaluation reference, not a
  construction constraint: GC-only (R-052), the CDS base-fraction reference that replaced the
  CDS-matched build (R-211, `specs/negative_control_protocol_v2.md` §6), and GC with CpG
  observed/expected for the eukaryotic windows (R-225). A CpG caliper is therefore already
  answered by that last reference. If a caliper is ever reconsidered, the static capacity
  check of `specs/negative_control_protocol_v2.md` §3.4 must run first and report admissible
  windows under the full caliper set, per dataset and per replicon.

## 9. Reading rules

- MCC per panel, never over concatenated panels.
- The GC-only reference (R-052) and the CDS-only reference (R-211) beside every panel, with
  a paired bootstrap on shared test indices.
- The coding and non-coding strata, and the intragenic and intergenic positive split, of
  R-223.
- **Each sign of `genomic_offset` is its own panel,** never pooled: downstream the window
  lies in the 5' UTR and the CDS, upstream in the region above the promoter, where another
  promoter may sit. iPro-MP 15 *P. putida* is read as a sensitivity on this panel and not
  as part of the main curve, because the panel is defined by displacement from an anchor
  and iPro-MP 15 is one of the four datasets with no TSS signature near index 60 (F-198,
  anchor classes of control protocol v2 section 2; the same ground as the R-197 filter).
- `genomic_offset` is not GC-matched by construction, so its residual GC gap is reported as
  a diagnostic only (R-066).
- **Predeclared difficulty order,** so the pilot can confirm or refute it: `profile_sampled`
  and `dp_selfcomp` hardest for the GC-only model; `genomic_offset` hardest for the full
  model; `source` easiest. If `genomic_offset` is not hardest for the full model, the signal
  learned is not positional, which contradicts what the null ladder suggests today.
- **Predeclared expectation on the motif axis.** iPro-MP 15 *P. putida* has no usable -10
  box (F-203 weak signal, F-198 purine 0.53), so it carries no motif panel and is read as
  the control cell of the 2x2 at dataset level: if its models still beat the genomic
  control there, the motif explanation is already insufficient without any decoy. A
  motif panel built on a PWM that does not discriminate would collapse `motif_decoy`
  into `genomic_gc_matched` and leave `motif_ablated` close to the positive, with no
  warning in either number.
- Exploratory. Outside every Holm family of M-16, no p-value, and never used to select a
  model, a threshold, or a configuration.

## 10. Questions for the owner

1. **Motif scope.** *Decided 2026-12-07: accepted, with a fourth dataset.* The motif pair
   keeps the -10 box for *E. coli* and the -35 box for *C. pneumoniae*, iPro-MP 15 keeps no
   motif panel, and CDBProm *S.* Typhimurium is added on the -10 box, so the pair runs on
   three datasets and the trio is unchanged. The pilot is 16 trainings (section 2).
2. **Distance series.** *Decided 2026-12-07: accepted with the near step moved to 200 nt.*
   ±200, ±300 and ±1000 nt, each sign a panel of its own, still subject to the
   admissibility check of section 5, which may cut the series further. That check has now
   run (section 12), and the downstream halves of +200 and +300 are the part at risk.
3. **Arms.** *Decided 2026-12-07: four arms, no panel promoted.* The other conditions stay
   evaluation panels, and the rule under which a successor pilot could promote one is
   written in section 2, to be fixed before any column is read.
4. **PU-weighted arm.** Add NC3p beside NC3 (section 4.1), with the two negative shares
   declared before any run, or keep 50/25/25 as the only split? Adding it needs a successor
   of the negative-control protocol, not only a decision here. It shares the cost axis of
   question 3: with the four arms now fixed, NC3p is a fifth arm and 20 trainings over the
   four datasets.
5. **Order.** The draft proposes this pilot after pilot W, since both want the GPU.
6. **Host and budget.** Not estimated. A dry run measures the cost per arm before any gate
   opens.

## 11. Next steps after approval

1. The per-positive, per-offset admissibility check for `genomic_offset` has run on the
   four datasets (section 12, R-822); what is left is the re-inventory against the
   consolidated map registry (step 3 of section 12.4), still coordinates only, with
   no build.
2. `dp_selfcomp` and `profile_sampled` generation inside `src/capsprom/`, with the
   inheritance rule of section 7 and its test.
3. The -35 offset range beside `build_pwm`.
4. One versioned contract with its own state path, then the build, then the release.

## 12. The map registry, and what it costs this pilot

Written 2026-12-07 after the `genomic_offset` admissibility inventory was read (R-822,
F-236, R-824).
Nothing in this section is approved. It is recorded here because the pilot cannot set a
coverage floor, and cannot defend the NC1 arm's data, until the question it raises is
answered, and because the answer belongs to the control protocol rather than to this pilot.

### 12.1 What the inventory measured

Four datasets, the three offsets of the decision of 2026-12-07, admissibility per positive
and per offset on coordinates only (no build, no control generated). The fraction below is
the share of positives whose single window is admissible at **every** offset of the series.

| Dataset | Map TSS in the run | Usable at every offset |
| --- | --- | --- |
| CNNProm *E. coli* sigma70 | 34397 (RegulonDB) | 109 / 837 = **13.0%** |
| CDBProm *C. pneumoniae* | 570 (graphpro) | 286 / 404 = 70.8% |
| CDBProm *S.* Typhimurium | **0** | 816 / 981 = 83.2% |
| iPro-MP 15 *P. putida* | **0** | 3336 / 6668 = 50.0% |

For *E. coli* the TSS margin alone blocks 735 of 837 at -200. The `verdict` of the
inventory is a waterfall — outside contig, invalid DNA, TSS margin, native-negative
overlap, in that order — so every count after the first is conditional on clearing the
ones before it, and the four are never four independent mechanisms. Any reading of the
table has to say which rejection it means.

### 12.2 Finding A: the four columns were measured with different rulers

The inventory pins `e9_config: configs/prokaryotic_eligibility_audit_v4.yaml`
(`configs/recon_capacity_inventory_v1.yaml`). In E9 v4, CDBProm *S.* Typhimurium and
iPro-MP 15 *P. putida* both carry `maps: []`, and the reports confirm it with `map_tss: 0`.
Their map definitions were acquired later: `darrigo2016-pputida` in v5,
`kroger2012-typhimurium` in v6.

So 83.2% and 50.0% are **upper bounds, not measurements**, and the only column measured
against its complete anchor set is the one that looks catastrophic. The natural reading of
the table — that *E. coli* is the problem dataset — is in part an artefact of how much
annotation each dataset had when v4 was written. A coverage floor fixed on this table would
apply one ruler to four columns measured with different ones (F-236).

The floor therefore stays unfixed here. Two further rules for when it is fixed: it is fixed
**before** the column it governs is read, by the same argument section 2 makes about
promoting a panel; and because the table above has already been read, the proposal must
record that the floor was fixed with this table known.

### 12.3 Finding B: the same pin is in the protocol text, and the NC1 arm inherits it

`specs/negative_control_protocol_v2.md` §3.2 binds the margin to "every TSS of the primary
maps acquired for that organism in E9 v4". The E9 audit configs are **incremental, not
cumulative**: v4 holds most definitions, v5 adds `darrigo2016-pputida`, v6 adds
`mitschke2011b-nostoc` and `kroger2012-typhimurium`, v7 covers six datasets and v7_1 adds
`xh7-gene2015-bamyloliquefaciens`. **No config holds the complete list.** The same v4 pin
is in `recon_genomic_build_v1`, `v2` and `v3` and in `negative_control_evaluation_v3`.

The consequence for this pilot is direct: the `recon` panels already built — which are the
NC1 arm's data — were built against an anchor set from a time when ten datasets had no
primary map, and two of this pilot's four datasets are among them. The builds **comply with
the protocol as written**, because the protocol names v4. The defect is the protocol's, for
freezing a version and so ceasing to mean "every TSS known". That is both fairer and far
cheaper to repair than declaring the builds invalid.

Underneath both findings is one missing rule. The exclusion machinery is bound to a
snapshot of knowledge the project has since improved four times, with the pins spread over
five configs and no union anywhere. Every negative-control artefact downstream inherits
that snapshot, and today each new map acquisition silently invalidates what was built
before it. The project has no transition rule, and that gap is larger than any question
this pilot asks.

### 12.4 Proposed order of work

Steps 1, 2, 5 and 6 touch no GPU and need no new contract; step 3 is a CPU run. This is the
second reason for the answer to question 5 of section 10: the critical path of this pilot
was never the GPU.

1. **A consolidated map registry.** One new config that is only the union, per dataset, of
   the map definitions of E9 v4, v5, v6, v7 and v7_1, hashed. No re-audit, no new
   acquisition, no model. Mechanical, and the artefact that unblocks the rest. Not verified:
   whether every v5 to v7_1 map already has its coordinate-mapping step, without which this
   step stops being mechanical.
2. **Amend §3.2 of the control protocol in the same pass as its §8**, which already awaits
   the owner. Two changes: the margin binds to the registry instead of to "E9 v4"; and the
   transition rule the project lacks is written down — *an artefact built under an earlier
   map set stays valid as built, carries the label of the set it used, and is rebuilt only
   when a decision depends on the difference*. Without that sentence the next acquisition
   repeats all of this.
3. **Re-inventory admissibility against the registry**, same four datasets, same offsets.
   Only then does the owner fix the coverage floor. One rule collision to declare here: the
   *E. coli* part reads RegulonDB coordinates and so must stay on the workstation, while
   the other three go to bioserver04. It is the one point where the project's two standing
   rules meet.
4. **Decide the NC1 arm's data.** Either accept the `recon` panels as built under the v4
   set, labelled, with the residual margin violation **quantified** against the registry (a
   coordinate check, no rebuild); or rebuild the panels of the two affected datasets. The
   first, with the quantification, is the recommendation, and a rebuild only if the count is
   material. The decision cannot be taken today because that number does not exist.
5. **The pilot's own corrections** in one pass over this proposal: the NC0 ratio rule in
   section 4, the order of the motif argument in section 2, and the metric and aggregation
   of the promotion rule.
6. **Provenance.** R-822 records the admissibility and placement work; what is left is the
   F-number for the admissibility measurement itself.

**Not now:** do not fix the floor; do not promote a panel; do not open a successor of the
control protocol for NC3p alone (question 4 of section 10); and do not rebuild the `recon`
panels before the quantification of step 4.

### 12.5 One correction already made, kept here for the reader

A first pass of the inventory placed the CDBProm native negatives about 465 nt too far
downstream, by applying the positive crop's `tss_index: 500` to negative records of 100 nt.
Corrected in R-822, which measures the mapped interval instead of an anchor and asks §3.2 of
a negative only where its record is the 81-nt window. The admissibility counts of section
12.1 were never affected. The corrected placement matters to this pilot for one reason: on
CDBProm *S.* Typhimurium the median native negative starts at +189 nt with quartiles at +93
and +291, and the +200 window spans +140 to +221, so on the median positive the downstream
offset panel is the `source` negative's own neighbourhood rather than an independent
condition. The +300 window (+240 to +321) is still inside the third quartile. Only the
1000-nt magnitude is clear of it, and by a maximum rather than a percentile: the furthest
paired negative starts at +402 (*S.* Typhimurium) and +399 (*C. pneumoniae*), so its
interval ends by +501 while the +1000 window starts at +940. The reading rule of section 9
that each sign is its own panel therefore has a measured reason; the two downstream steps of
the CDBProm datasets must either leave the series or be reported with the overlap declared
and the panel's independence denied in writing.
