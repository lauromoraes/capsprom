# Modeling Methodology

## Status and scope

Draft for owner review (2026-11-15, log R-205). Only M-17 is decided.
This document authorizes nothing: no configuration, contract, state file, run, or gate
changes, and no dataset or partition is touched.

It organizes the modeling side of the thesis in one place: which models exist and what
each is for, which inputs and architectures are combined, how hyperparameters are
optimized, and which comparisons answer which question. It consolidates decisions that
are spread over other specs and the research log, and it adds proposals where nothing is
decided. Every statement carries one of three labels:

- **Decided**: approved by the owner, with the log entry or spec named.
- **Implemented**: code and tests exist; "executed" is stated separately.
- **Proposed** or **Open**: new in this document, or still awaiting an owner decision.
  Open items are collected under "Open decisions" as M-1 to M-17.

Where this document and an approved spec disagree, the approved spec and the research
log win. Known lags between approved specs and later log decisions are listed under
"Documents that lag behind the log".

## Division of work and dependencies

Dataset preparation runs in another work stream. The final list of eligible datasets,
their identities (`orig-common-v1`, `recon`), partitions, inner folds, dependency
clusters, and exclusion ledgers are **inputs** here. This document never redefines them.

| Id | Input from the data stream | State on 2026-11-15 | Blocks |
| --- | --- | --- | --- |
| DEP-1 | Training contract under evaluation protocol v6 for the 36 prokaryotic datasets (successor of `configs/prokaryotic_orig_common_training_v1.yaml`, which covers 13) | Not written | Every confirmatory fit on the 23 iPro-MP datasets; E3, E5 at full scope |
| DEP-2 | The 36 `recon` builds with `genomic_gc_matched` controls (negative-control protocol v2, R-199 to R-204) | Build authorized and running (R-203, R-204) | Pretraining pools, zero-shot tests (E6, E7) |
| DEP-3 | Exclusion v2 ledger E(C) and the residual test-dependence audit (R-188) | Design approved, not run | E6, E7, E12 |
| DEP-4 | Materialization of the 13 datasets under the approved training contract | Gate closed | E2 (screening), E1 |
| DEP-5 | Eukaryotic 251-nt builds and their protocol | Unresolved (builds v5 and recon v3, R-171) | E13 |
| DEP-6 | Execution gates of evaluation protocol v6 | All false | Any test evaluation |
| DEP-7 | RegulonDB consent for publication of results that use the *E. coli* controls | Pending (`docs/regulondb_license_compliance.md`) | Publication only |

Training rows per scope (counted from the `partition` column of grouped builds v3 and v6;
read only): 28,981 in the 13 datasets of eligibility manifest v4 and 256,559 in the 23
iPro-MP datasets, 285,540 in total. Cost estimates below scale from these counts.

## Part 1: Models and the role of each

### Three kinds of comparison

The thesis uses three kinds of comparison. They answer different questions and must not
be reported under one name.

| Kind | What varies | What it can claim | What it cannot claim |
| --- | --- | --- | --- |
| **Reproduction** (`orig`, protocol `pub`) | Nothing by design: the source study's data, partitions, and metric are replayed | That the implementation reaches the published numbers within the declared range | Anything about model merit under leakage-controlled partitions |
| **Common-protocol comparison** (`orig`, protocol `common`) | The model group; data, partitions, seeds, epoch rule, and metric are shared | How model A stands against model B under this project's protocol | Which component of A causes a difference |
| **Ablation** | One named component of one locked configuration | The effect of that component, given the rest | The best configuration with the component removed |

The comparison of CapsProm with the published CNNProm is a common-protocol comparison,
not a reproduction: the architecture follows the article, the partitions, negatives, and
criterion do not (`specs/cnnprom_published_architecture_baseline.md`, caveats 1 to 7).

### Roster

| Model | Role | Kind | Decided | Implemented | Executed |
| --- | --- | --- | --- | --- | --- |
| **CapsProm, reference configuration** (below) | Starting point of every G3 study; the fixed CapsProm of the pilots | Common protocol | R-151 (enqueued as trial 0), R-176 | `models/capsprom.py`, runner contract 7 | 900 inner folds and 180 final fits on the earlier 18-dataset v4 campaign; E. coli pilot; final-fit pilot. All exploratory |
| **CapsProm, locked G3** | "Best CapsProm" per dataset; the proposed model of the primary contrasts | Common protocol | R-149 to R-151 | Screening runner only (`g3_screening.py`); no search runner | Nothing |
| CNNProm `cnnprom_table2`, `cnnprom_usual` (**G1**) | Literature baseline; comparator of both primary contrasts | Common protocol | R-122, R-123, R-149, R-173 | `CnnProm`, `CnnPromLayered` | E. coli pilot folds and final fits; final-fit pilot |
| Logistic regression and XGBoost on k-mer features (**G0**) | Cheap floor, with cost | Common protocol | R-147 (per-dataset grids) | Classical runners | Fixed-hyperparameter runs only; no grid contract |
| GC-only reference | Composition floor for each panel | Diagnostic | R-052, pilot contract | `pilot_classical.py` | E. coli pilot folds |
| Matched CNN (**G2a**) | Same stem as the locked G3, no capsules, matched parameters: attributes a difference to the capsule part | Ablation | R-149; anchor moved to the local lock (R-180); matching rule deferred (R-148) | No | No |
| Uniform-routing CapsProm | Routing-by-agreement against equal coupling | Ablation | Kept as an ablation (R-151) | `routing_mode: uniform` | Development diagnostics only |
| `cnn_control` | Minimal CNN of the learnability diagnostics | Diagnostic | Development only | Yes | Learnability runs |
| Legacy CapsProm-1C | The original one-output-capsule model | Reproduction (historical) | Roadmap decision; `specs/capsprom_reproduction.md` | Yes | Smoke runs |
| Embedding-CapsProm (`k=1`, `k=2`) | Learned token representation in place of one-hot | Ablation, possibly a candidate variant | Boundary and naming (`specs/capsprom_canonical_experiment.md`) | No | No |
| Physicochemical-table CapsProm (frozen, initialized) | Biological prior on the token representation | Ablation | Three-arm design (same spec) | Encoder only | No |
| Multi-branch CapsProm | A second input beside the sequence | Ablation, possibly a candidate variant | Interface requirement (`specs/feature_architecture.md`) | Feature builder only | No |
| SparseCapsProm, A-CapsProm | Proposed extensions | Not defined | Listed in `specs/project_spec.md` and the roadmap | No | No |
| Fine-tuned DNA-BERT | Baseline classifier | Common protocol | Listed; role boundary in `specs/feature_architecture.md` | Feature encoder only | No |
| iPro-MP | Baseline | Common protocol | Released weights excluded on every build-v6 test set (E12, R-160) | No | No |
| EDEN | Baseline | Not defined | Listed in `specs/project_spec.md` only | No | No |

### Reference configuration of CapsProm

Decided and implemented (`configs/capsprom_basic_canonical_gpu_execution_v4.yaml`; R-176):

- Input: one-hot, `k = 1`, `81 × 4`.
- Stem: one unpadded convolution, 256 filters of length 9, ReLU.
- Primary capsules: 32 channels of dimension 8, kernel 9, stride 2, squashed.
- Class capsules: 2 capsules of dimension 16, dynamic routing with 3 iterations and
  final-iteration gradients.
- Decoder disabled; capsule margin loss only.
- Adam, fixed learning rate 0.0001, batch size 64, ceiling 50 epochs, patience 15.
- Score: relative capsule length `a_1 / (a_0 + a_1)`; prediction by `argmax` of the raw
  lengths, ties to class 0.
- 869,888 trainable parameters.

This is the reference, not the proposed model. The proposed model of each dataset is its
locked G3 configuration. Results of the reference are reported as "CapsProm, reference
configuration" wherever both appear.

### Reproductions

- Decided: `bhandari-history-arabidopsis.orig-pub-v1` replay (R-026), and the legacy
  CapsProm-1C as a historical reproduction.
- Open (M-1): whether CNNProm gets an `orig-pub` replay (the article's random 70/10/20
  partitions and Sn/Sp on the released files). Without it the thesis has no check that
  the reimplemented CNNProm reaches the published numbers; with it, the replay must be
  labeled as not comparable with the common-protocol results.

### Baselines listed in the project spec without a design

Fine-tuned DNA-BERT, iPro-MP, and EDEN are listed in `specs/project_spec.md` but have no
contract. iPro-MP released weights cannot be evaluated (E12), so iPro-MP would need
retraining under this protocol. DNA-BERT (`zhihan1996/DNA_bert_6`) was pretrained on the
human genome; its relevance to 81-nt prokaryotic windows and the reading of the
pretrained-weights rule of protocol v6 for self-supervised pretraining are open. M-2 asks
for a decision per baseline: keep with a design, defer to a named later stage, or drop
from the project spec.

## Part 2: Inputs and architectures

### Vocabulary

The repository uses `input_mode: multi_head` for a model with several named inputs. In
neural-network literature "multi-head" also names attention with several heads and
models with several output heads. This document therefore uses three separate terms and
never the bare word:

| Term here | Meaning | State |
| --- | --- | --- |
| **Single-input** | One representation, one trunk | The only implemented neural form |
| **Multi-branch (multi-input)** | Two or more representations, each with its own branch before a named fusion point. This is what `input_mode: multi_head` means in `specs/feature_architecture.md` | Feature builder implemented; no model |
| **Multi-output heads** | One trunk with two or more outputs trained jointly (for example classification plus reconstruction, or plus an auxiliary task) | The decoder was the only case; it is disabled (roadmap). None proposed |
| **Multi-head attention** | An attention layer with several heads, inside a branch or as a fusion mechanism | Not designed; A-CapsProm is undefined |

M-3 asks whether thesis text adopts "multi-branch" and keeps `multi_head` only as the
existing configuration key. Frozen contracts are not edited either way.

The two class capsules of CapsProm are one output head with one capsule per class, not
two heads.

### Representations

`L` is 81 (prokaryotes) or 251 (eukaryotes); `L_k = L - k + 1`.

| Code | Representation | Shape | Alignment | Trainable | State |
| --- | --- | --- | --- | --- | --- |
| R1 | One-hot, `k = 1` | `L × 4` | Per base | No | Implemented, executed |
| R2a | Token embedding, `k = 1`, dimension `d` | `L × d` | Per base | Yes | Not implemented |
| R2b | Token embedding, `k = 2` (or 3), dimension `d` | `L_k × d` | Per overlapping k-mer | Yes | Not implemented |
| R3a | Dinucleotide physicochemical profile | `L_2 × 38` (or a named subset) | Per dinucleotide | No | Encoder implemented |
| R3b | Trinucleotide physicochemical profile | `L_3 × 12` | Per trinucleotide | No | Encoder implemented |
| R3c | Embedding initialized from R3a or R3b values | as R2b | as R2b | Yes | Not implemented |
| R4a | k-mer frequency vector | `4^k` | Global | No | Implemented; used by G0 with `k = 3` |
| R4b | GC content and skew | small vector | Global (or windowed) | No | Implemented; used by G0 |
| R4c | PseKNC (PseDNC, PseTNC) | `4^k + λ` | Global | No | Implemented |
| R5a | DNA-BERT pooled embedding, frozen | 768 | Global | No | Encoder implemented, no cache |
| R5b | DNA-BERT token states, frozen or trainable | `L_6 × 768` | Per 6-mer | Optional | Not implemented |

Three facts constrain what a representation comparison can show. They follow from
linear algebra, not from any run:

1. **R2a adds no capacity over R1.** A bias-free embedding followed by a convolution is a
   convolution on one-hot input with composed weights (already noted in
   `specs/capsprom_canonical_experiment.md`). For `d ≥ 4` the function class is the same;
   only the parameterization and so the optimization path differ. R2a is a
   parameterization control with an expected null effect, not a new source of
   information.
2. **R2b does add capacity.** The first layer becomes a function of adjacent base pairs,
   which a one-hot convolution of any kernel length cannot express before its
   nonlinearity. The token count drops to `L_k`, and this is reported, not hidden.
3. **R3a is a frozen `k = 2` embedding of dimension 38.** The table has 16 rows, so its
   rank is at most 16. If the rank is 16, a convolution on R3a spans the same functions
   as a convolution on a one-hot dinucleotide input, and any difference from R2b is
   again parameterization and prior geometry. A named subset with rank below 16 is a
   real constraint. R3b (64 trinucleotides, 12 properties, rank at most 12) always is.
   The rank of each table and of each chosen subset must be computed and recorded before
   the ablation is frozen (M-4).

### Model by representation matrix

`E` executed (exploratory), `I` implemented, `P1` to `P3` proposed priority (P1 enters
the pilot), `L` later, `–` not applicable or not planned.

| Model | R1 one-hot | R2a emb k=1 | R2b emb k=2 | R3a physchem | R3c initialized | R4 global vectors | R5a DNA-BERT vector |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CapsProm, single-input | E (reference) | P1 (control) | P1 | P1 | P2 | – (no spatial axis) | – |
| CapsProm, multi-branch with R1 as the sequence branch | – | – | – | P2 (second sequence branch) | L | P1 (R4a `k=3` + R4b) ; P3 (R4c) | L |
| CNNProm (G1) | E | – | – | – | – | – | – |
| Matched CNN (G2a) | L (after the lock) | P3 (mirror of a promoted variant only) | P3 | P3 | – | P3 | – |
| Logistic regression, XGBoost (G0) | – | – | – | – | – | E (`k=3` + GC/skew) | L |
| Fine-tuned DNA-BERT | – | – | – | – | – | – | own tokens |

G1 is never given another representation: it is the published model. A representation
effect is measured on CapsProm, and mirrored on G2a only when a variant is promoted, to
check whether the effect is specific to capsules.

### Priority combinations: processing and fusion

Notation: `B` batch, `L'` positions after the stem, `N` primary capsules.

**A0. CapsProm on R1 (reference, single-input).** `[B, 81, 4]` → unpadded convolution
and ReLU → primary-capsule convolution, reshaped to `N` vectors of dimension 8 and
squashed → dynamic routing to 2 class capsules of dimension 16 → capsule lengths.

**A1. Embedding-CapsProm, `k = 1` (single-input, control).** Integer tokens in the
canonical order `A, C, G, T` → embedding table `4 × d` → the A0 trunk with `d` input
channels. Proposed `d = 4`, so that the parameter count differs from A0 by 16.

**A2. Embedding-CapsProm, `k = 2` (single-input).** Overlapping dinucleotide tokens in
lexicographic order, `[B, 80]` → table `16 × d` → the A0 trunk on 80 positions. Proposed
`d = 16`, the full-rank size, so that the arm tests the token change and not a
bottleneck.

**A3. CapsProm on R3a (single-input).** Dinucleotide tokens → frozen table `16 × 38`
from `normalized-dinuc.tsv` → the A0 trunk with 38 input channels. Same code path as A2
with a fixed table. A3 against A2 isolates the physicochemical prior from the token
change (subject to the rank note above).

**A4. Multi-branch CapsProm: R1 sequence branch plus a global-vector branch, fusion at
the capsule set.**

- Sequence branch: A0 up to and including the squashed primary capsules, `N_s` vectors
  of dimension 8.
- Vector branch: R4a (`k = 3`, 64 values) and R4b concatenated → one dense layer with
  ReLU → one dense layer reshaped to `N_v` vectors of dimension 8 → squash. Proposed
  `N_v = 8`.
- Fusion: the two capsule sets are concatenated along the capsule axis (`N_s + N_v`
  capsules) and routed together to the 2 class capsules. The class capsules, the margin
  loss, and the score rule are those of A0.
- Why here: the scorer stays identical to A0, so a difference is not confounded with a
  change of loss or output, and the coupling coefficients give the share of each branch
  per example.
- Fold safety: R4 features are deterministic functions of one sequence; any scaling is
  fitted on the training rows of the fold.

**A5. Same branches, fusion at the decision level (control for the fusion point).** The
sequence branch runs to its own 2 class capsules; their vectors are flattened (32
values) and concatenated with the dense output of the vector branch → one dense layer →
2 outputs with softmax and cross-entropy. `specs/capsprom_canonical_experiment.md` names
concatenation before a classification head as the minimal fusion control. Its cost is
that the output and the loss differ from A0, so A5 against A0 mixes fusion with the
scorer; A5 is read only against A4.

**A6. Information control for the second branch.** The A4 architecture with the vector
input permuted across the records of the training fold (and of the validation fold,
separately), with a seeded permutation. The model keeps the parameters and the routing
of A4 but the second branch carries no record-level information. A4 against A6 measures
the information of the second input; A6 against A0 measures the effect of the added
parameters alone.

Other fusion points, not in the pilot:

- *Input-level (early) fusion*: channels of position-aligned matrices concatenated before
  the stem (for example R1 cropped to 80 positions with R3a). One trunk; strictly a
  single-input model with more channels.
- *Feature-map (mid) fusion*: one stem per sequence-aligned input, feature maps
  concatenated along channels before the primary capsules.
- *Attention fusion*: learned weights over branches or positions; belongs with A-CapsProm
  and has no design.

### Multi-output heads

None is proposed. The reconstruction decoder is the only auxiliary output the project
has tested; it stays disabled (roadmap, 2 × 2 decoder ablation and the five-seed
no-reconstruction control). An auxiliary organism or source head during cluster-out
pretraining would be a new hypothesis and would change the approved transfer design; it
is out of scope unless the owner opens it (M-5).

## Part 3: Hyperparameter optimization

### Fixed for every group

Decided unless marked.

- Data: datasets, identities, partitions, inner folds, and dependency clusters of the
  active eligibility and dependency manifests (protocol v6).
- Seeds: selection seed 42 for every search trial (R-150); the ten run seeds for final
  fits; sampler and sampling seeds under `specs/seed_policy.md`.
- Selection data: the five inherited homology-grouped inner folds. Test partitions are
  never read before the lock.
- Neural epoch rule: ceiling 50, patience 15, best inner-validation MCC per fold, the
  lower median of the five fold-best epochs (R-098, protocol v6).
- Final fit: strategy A, refit on all training rows for the lower-median epoch; strategy
  C (mean score of the inner-fold best checkpoints) as a predeclared sensitivity (R-189).
- Decision threshold: 0.5 on the positive score, `argmax` for capsule lengths. A
  training-selected threshold is a secondary report.
- Primary metric: MCC. Secondary metrics, calibration, and uncertainty as in protocol v6.
- For CapsProm: 2 class capsules of dimension 16, dynamic routing, disabled decoder,
  margin loss, Adam with a fixed learning rate.
- For CNNProm: architecture as published; batch size 16, learning rate 0.001, and the
  other choices D1 to D10 of `specs/cnnprom_baseline_pilot.md`.

### Tuned, by family

| Group | Tuned | Method | Budget | State |
| --- | --- | --- | --- | --- |
| G0 | Proposed grid: logistic regression `C ∈ {0.01, 0.1, 1, 10}`; XGBoost `max_depth ∈ {3, 4, 6}` × `n_estimators ∈ {300, 600}` × `learning_rate ∈ {0.05, 0.1}`; features fixed at R4a `k = 3` plus R4b | Exhaustive grid per dataset, mean inner MCC | 4 + 12 configurations × 5 folds per dataset, CPU | Scope decided (R-147); grid open (M-6) |
| G1 | Nothing | – | – | Decided (R-149) |
| G2a | Nothing; derived from the local G3 lock | – | – | Matching rule open (D3, R-148; M-7) |
| G3 | Stem filters and kernel; primary channels, dimension, kernel, stride; routing iterations and gradient mode; learning rate; batch size | Screening (scrambled Sobol, 64 points, fold 0) to freeze the space, then Optuna TPE, multivariate, sequential, with fold pruning | K = 50 trials per study, S = 10 unpruned start-up trials, one study per dataset | Decided (R-151, R-152, R-155); screening not run; search runner not written; Optuna is not yet a declared dependency |
| Ablations and variants of Part 2 | Nothing by default (next section) | – | – | Proposed |

Screening ranges, the Sobol and sampler seeds, pruning rungs (2, 4, and 5 folds), the
criterion, and the tie rule (within 0.005 MCC, fewer parameters, then lower trial number)
are those of `specs/model_group_selection_protocol.md` and are not repeated here.

### Parsimony preference for G3 (decided, M-17, R-205)

Owner decision (2026-11-15, R-205): the capsule models should be as lean as possible.
Two rules apply it, with one tolerance δ = 0.01 MCC, the margin of the
final-fit pilot (R-174). Both rules must be fixed before any screening score exists.

Where the parameters are, in the reference configuration (869,888): the primary-capsule
convolution holds 590,080 (68%), the routing weights 270,336 (31%), and the stem 9,472
(1%). Size is therefore driven by `convolution_filters`, `primary_channels`,
`primary_dim`, `primary_kernel`, and, through the capsule count, `primary_stride`.
These are the *size axes*. The approved screening sample spans 78,920 to 3,563,232
parameters; it is not changed, so the screen still shows whether large models help.

**Rule A, screening analysis** (the analysis is still unspecified, so no approved
contract changes):

1. The score of a screened configuration is the median across datasets of its fold-0
   best inner MCC. A configuration that failed on any dataset has no score.
2. The equivalent set `E` holds the configurations within δ of the best score.
3. The lean set `E_lean` holds the members of `E` with a parameter count at or below
   the median parameter count of `E`. If it has fewer than 8 members, it is the 8
   smallest members of `E`, or all of `E` if `E` has fewer than 8.
4. Proposed frozen space: on the size axes, the per-axis range spanned by `E_lean`; on
   the other axes (`convolution_kernel`, `routing_iterations`, `routing_gradient_mode`,
   `learning_rate`, `batch_size`), the per-axis range spanned by `E`. An axis whose
   range is one value is fixed.
5. The report still gives inner MCC by axis and by parameter count for all 64
   configurations. The owner approves the space, as R-151 requires.

**Rule B, the lock** (replaces the tie rule of
`specs/model_group_selection_protocol.md`, "within 0.005 MCC, fewer parameters, then
lower trial number"): the locked configuration of a study is the completed five-fold
trial with the fewest trainable parameters among those whose criterion is within δ of
the study's best; equal counts go to the lower trial number.

Consequences to declare:

- "Best CapsProm" (R-149) becomes "the smallest CapsProm within 0.01 inner MCC of the
  best found". The selected trial's rank and the best trial's score and size are
  written in the lock record.
- Median pruning cuts by score alone, so a lean trial slightly below the median at a
  rung is pruned and cannot be locked. This is accepted, not corrected.
- If the reference configuration falls outside the frozen space, it is not enqueued as
  trial 0; it stays as the descriptive reference arm (E5, M-12).
- The rule was written for the 13 screened datasets. Whether it holds for the larger
  iPro-MP datasets is part of M-11.
- Every G3 against G1 contrast reports the parameter counts of both sides.

Not proposed: a hard parameter cap or smaller upper ranges in the screening sample.
That would need a new version of the screening config and would remove the evidence on
large models; it is worth it only if GPU cost becomes the constraint.

### Ablation against candidate variant (proposed rule)

A variant of Part 2 can enter the thesis in two ways, fixed before it runs:

- **Ablation at the lock.** The variant takes the locked G3 configuration of the dataset
  and changes one component. Nothing is re-tuned. New structural values that the lock
  does not define (`d`, `N_v`, the width of the vector branch) are fixed in the ablation
  contract, one value each. The result is an effect of the component given the rest. It
  has no confirmatory p-value and does not enter the Holm family of the primary
  contrasts.
- **Candidate variant.** The variant gets its own study with the same sampler, K, S,
  pruning, criterion, and seed as G3, with the new axes added to the frozen space. It
  then has its own lock and its own contrast against G3, declared in the campaign
  contract before any test result. This costs as much as G3.

Re-tuning only the variant, or tuning it with a different budget, is not allowed: the
variant would be favoured by search alone. A variant becomes a candidate only through
the promotion rule of the pilot (Part 4) and an owner decision.

### Separating the search from the final evaluation

| Stage | Data read | Output | Reported as performance? |
| --- | --- | --- | --- |
| Screening | Folds 1 to 4 for training, fold 0 for scoring | Frozen search space | No; exploratory |
| Search | The five inner folds | One locked configuration per dataset, with ledger and storage hashes | No; the inner MCC of the selected trial is optimistic, since it was chosen as a maximum over K trials on the same folds |
| Epoch selection | The five inner folds, per run seed | One epoch count per dataset, configuration, and seed | No |
| Final fit (A) | All training rows | One model per seed; the weights of the last trained epoch | – |
| Calibration and the secondary threshold | Out-of-fold training predictions | A calibrator and a threshold, labeled secondary | – |
| Test | The test partition, once, behind its gate | Row predictions and metrics | Yes |

Consequences that the contracts must state:

1. **Checkpoints.** A fold's best-MCC checkpoint only defines that fold's best epoch (and
   feeds sensitivity C). The evaluated model is never a checkpoint chosen on validation
   data: strategy A has no validation data and keeps the last epoch.
2. **Epochs are never a pruned resource** (R-149, F-150): a trial is cut by folds, and
   each fit trains under the full epoch rule.
3. **Thresholds.** The primary threshold is fixed at 0.5. The training-selected threshold
   comes from out-of-fold training predictions of the locked configuration and is applied
   to the test set once; it is never tuned on test predictions and never used to choose
   a configuration.
4. **One opening.** The test partition of a dataset is read only for locked
   configurations, after the lock record is hashed. No unlocked trial, ablation arm, or
   pilot arm produces test predictions.
5. **Reuse of folds.** Screening, the modeling pilot, and the search read the same inner
   folds. This is acceptable because none of their scores is reported as performance,
   and it is declared. The test partition is the only unbiased estimate.
6. **Stopping.** A study ends at K trials. A failed trial is kept and not rerun under
   its number. There is no early stop of a study on its best score, since that would
   make the budget depend on results.
7. **Budget disclosure.** Every G3 against G1 contrast states K, S, and the fits run,
   because G1 is not searched (caveat 5 of the G1 spec).

### Transfer setting

Decided: pretraining uses each target's locked local configuration (R-186), and the
final-fit rule is A with C as sensitivity (R-189). Open (R-163 points 2b and 3; M-8): the
pretraining epoch budget and its selection on the pool's inner folds, and for
fine-tuning the trained layers, learning rate, and epoch budget. No hyperparameter is
searched in the transfer setting.

## Part 4: Comparisons and order of execution

### What is held constant

| Effect to isolate | Varies | Held constant |
| --- | --- | --- |
| Model family (proposed against published) | G3 lock against G1 | Data, partitions, folds, seeds, epoch rule, final-fit rule, threshold, metric. Not constant, and declared: search budget, batch size, learning rate, parameters |
| Architecture component (capsules) | G3 lock against G2a | All of the above, plus stem, input, batch size, learning rate, and parameter count within the D3 tolerance |
| Routing | Dynamic against uniform at the lock | Everything else in the locked configuration |
| Representation | A1, A2, A3 against A0 | Trunk, training settings, folds, seeds; token count and parameter differences reported |
| Information of a second input | A4 against A6 | Architecture, parameters, fusion point |
| Fusion point | A4 against A5 | Branches, inputs, branch widths |
| Transfer | Fine-tuned against local, per family | Architecture, lock, fine-tuning data, final-fit rule |
| Negative definition | `recon` against `orig` test of one fitted model | The model and the test positives (R-185) |

### Scenarios

| Scenario | Design | State |
| --- | --- | --- |
| Intra-dataset | The local setting: one model per dataset, homology-grouped test partition | Decided (R-149) |
| Multiple sources | Cluster-out pretraining on the other clusters, fine-tuning on the target | Decided (R-180 to R-188); it supersedes the pooled global model |
| Between organisms | Zero-shot evaluation of the cluster-out pretrained model on the target's `recon` test, with the `orig` test as sensitivity | Decided, secondary (R-185) |
| Between studies (same organism, different source) | Proposed: inference only. The local final fit of dataset D scores the test partition of a same-cluster dataset D′ from another source, after removing the test records of D′ linked to any training record of D by the exclusion-v2 edges. No training. Descriptive, per pair | Open (M-9); needs DEP-3 |
| Between domains | Out of confirmatory scope (R-163, owner 2026-11-12) | Decided |
| Eukaryotic 251 nt | Same design in its own protocol; descriptive only, below the 10-cluster minimum | Decided; blocked by DEP-5 and by a 251-nt CapsProm contract |

### Prioritized experiments

Costs are rough, for one RTX 3060, before pruning and overhead, scaled by training rows
from the pilot timings (about 15 s per reference fit on the 13 v4 datasets). The 23
iPro-MP datasets hold 8.9 times the training rows of the 13, so each fit there is
several times longer. Every experiment also depends on its own contract and release.

| # | Question | Models compared | Inputs | Reference configuration | Fixed factors | Hyperparameters optimized | Main metric | Estimated cost | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E0 | Does the pipeline reproduce the E. coli pilot hypotheses H1 to H4 on test? | CapsProm reference, `cnnprom_table2`, G0 fixed, GC-only | R1; R4 for G0 | Reference | Pilot contract v4, evaluation v2 | None | MCC per panel | Inference only | Owner decision on the pilot test gate |
| E1 | What is the cheap floor, and at what cost? | Logistic regression, XGBoost, GC-only | R4a `k=3`, R4b | Current fixed values | Protocol v6 common factors | G0 grid (M-6) | MCC | CPU, under 1 day | DEP-1, DEP-4; G0 contract |
| E2 | Which G3 axes matter, and in which ranges? | 64 Sobol configurations | R1 | Reference in the sample space | Seed 42, fold 0, full epoch rule | None (range finding) | Inner MCC, fold 0 | 832 fits, at least 3.5 h | DEP-4; screening release |
| P | Does any representation or fusion variant deserve a place in the matrix? | A0 to A6 | R1, R2a, R2b, R3a, R4a + R4b | Reference (no lock exists yet) | 3 datasets, seeds 42 to 44, 5 inner folds, epoch rule, training rows only | None | Paired inner MCC against A0 | 315 fits, about 4 to 7 h | Variant code and tests (M-10); pilot contract and release; train-only copies as in R-178 |
| E3 | Local: how does the best CapsProm compare with the published CNNProm? (primary) | G3 lock against local G1 | R1 | Reference as trial 0 | Protocol v6 common factors | G3 frozen space, K = 50 per dataset | MCC, paired by seed, per cluster | G3: about 13.5 h for the 13 datasets; about 120 h more for the 23 iPro-MP datasets at the same K (M-11). G1: 6 fits per dataset, architecture, and seed | E2; DEP-1; search runner; G1 execution contracts; DEP-6 for test |
| E4 | Do capsules add anything beyond their stem? (secondary) | G3 lock against G2a | R1 | G3 lock | As E3, plus stem and parameter count | None | MCC | As the G3 final fits: 60 fits per dataset | E3 locks; D3 (M-7) |
| E5 | What does the search buy over the reference, and what does CapsProm gain over the floor? (secondary and descriptive) | G3 lock against the reference; G3 lock against the best G0 member | R1; R4 | Reference | As E3 | None beyond E1, E3 | MCC | Reference final fits: 60 fits per dataset | E1, E3; M-12 for the reference arm |
| E6 | Does data from other organisms help beyond the target's own data? (primary for G3 against G1 in the transfer setting; descriptive for transfer against local) | Transfer G3 against transfer G1; each against its local form | R1 | Local lock per target | Pool(C), E(C), fine-tuning on `orig-common-v1`, final-fit A | None | MCC, paired by seed, per cluster | Up to 30 pretrainings per seed and group on pools of about 250,000 rows, plus fine-tuning; the largest item of the campaign, not yet estimated | DEP-2, DEP-3; E3 locks; R-163 points 2b and 3 (M-8) |
| E7 | Does one model generalize to an unseen cluster? (secondary) | Pretrained G3 and G1, zero-shot | R1 | Local lock per target | `recon` test, shared positives; `orig` test as sensitivity | None | MCC with AUROC beside it | Inference only | E6 |
| E8 | Is routing by agreement doing work? | Dynamic against uniform at the lock; routing iterations and gradient mode read from the trial ledger | R1 | G3 lock | Everything but routing | None | MCC | 60 fits per dataset; ledger part free | E3 locks |
| E9 | Does a learned or physicochemical token representation change performance? | A1, A2, A3 (and R3c if promoted) against the lock | R2a, R2b, R3a | G3 lock | Trunk and training settings of the lock | None (ablation at the lock) | MCC | 60 fits per dataset and arm | P outcome; E3 locks; M-4 |
| E10 | Does a second input add information, and does the fusion point matter? | A4 against A6; A4 against A5 | R1 with R4a + R4b | G3 lock | Branch widths, parameters | None | MCC | 60 fits per dataset and arm | P outcome; E3 locks |
| E11 | Where does each model look? | Locked G3, G1, G2a | R1 | – | Substitution protocol v1 | None | Regional sensitivity profile | Inference only | E3, E4; `specs/substitution_sensitivity_protocol.md` |
| E12 | Does a model trained on one study hold on another study of the same organism? | Local final fits, cross-scored | R1 | Lock | Test records filtered by exclusion-v2 edges | None | MCC with AUROC | Inference only | E3; DEP-3; M-9 |
| E13 | Do the conclusions hold at 251 nt? (descriptive) | 251-nt CapsProm, `cnnprom_table2` | R1 | A new 251-nt reference | Its own protocol | To be defined | MCC | Not estimated | DEP-5; a 251-nt model contract (M-13) |
| E14 | How do contextual and later models compare? | Fine-tuned DNA-BERT, R5a branch, SparseCapsProm, A-CapsProm | R5, others | – | – | – | – | Not estimated | M-2, M-14 |

Inference follows protocol v6 and is not redefined here: the dataset effect is the
median of seed-paired MCC differences, the unit is the dependency cluster, the test is a
two-sided Wilcoxon signed-rank test, and Holm applies across the two primary contrasts
(E3 and E6) and separately across the secondary ones. Ablations (E8 to E10) and
sensitivities are read with the robustness criterion of R-183 and carry no confirmatory
p-value.

### Order of execution

1. E0 decision, E1 contract and run, and the G1 local execution contracts. None of them
   waits for the search.
2. E2: materialization, screening, the analysis by axis, and the owner approval of the
   frozen space.
3. Variant code (Embedding-CapsProm, the vector branch, both fusion points) with shape,
   gradient, and resume tests, then pilot P.
4. The G3 contract and search runner, then E3 searches, locks, and final fits.
5. E4, E5, E8, and the promoted arms of E9 and E10, all after the locks and before any
   test gate opens for them.
6. E6 and E7 once the data stream delivers DEP-2 and DEP-3 and R-163 is complete.
7. Test evaluation of the predeclared contrasts, then E11 and E12.
8. E13 and E14 as later stages.

### Modeling pilot P (proposed)

- **Purpose.** Decide which variants of Part 2 are worth the cost of the full matrix,
  before the matrix grows. It selects nothing for the primary contrasts.
- **Data.** The three datasets of the final-fit pilot, chosen there by size and fold
  balance only (R-176): CDBProm *C. pneumoniae* (646 training rows), CNNProm *E. coli*
  (3,071), iPro-MP 15 *P. putida* (16,477). Training rows only, the inherited inner
  folds, no test row read or sent.
- **Arms.** A0 to A6, all on the reference configuration, because no lock exists yet.
- **Replication.** Seeds 42 to 44, five folds: 7 × 3 × 3 × 5 = 315 fits.
- **Score.** For each arm and dataset, the median over seeds of the paired difference in
  mean inner-validation MCC against A0 (against A6 for the information reading of A4,
  against A4 for A5). Parameter count, token count, and training time are reported per
  arm.
- **Promotion rule, fixed before execution.** An arm is promoted to E9 or E10 if its
  paired difference is at least +0.01 MCC in two of the three datasets and not below
  −0.01 in the third. A1 is promoted only as a control beside A2. A4 is promoted only if
  it also beats A6 by the same rule. Arms that fail are reported as exploratory nulls
  and are not expanded. The margin mirrors δ = 0.01 of the final-fit pilot (R-174).
- **Limits.** Three datasets and three seeds cannot detect small effects, and the
  reference configuration is not the lock; a null in the pilot is not evidence of a null
  at the lock. The pilot folds are reused by the later search, so the pilot is
  exploratory and its scores are never reported as performance.

### Recommendation

Enter the pilot:

- **A0** (reference): the anchor of every paired difference.
- **A1** (embedding `k = 1`): cheap, and it measures how much a result can move from
  reparameterization alone, which calibrates the reading of A2 and A3.
- **A2** (embedding `k = 2`): the first representation that adds capacity.
- **A3** (physicochemical table, frozen): the physicochemical hypothesis in its simplest
  form, on the code path of A2.
- **A4, A5, A6** (one-hot plus k-mer and GC vector, two fusion points, and the
  information control): the multi-branch requirement of the project spec in its smallest
  testable form. The second input is the one G0 already uses, so the pilot also shows
  whether the composition signal that G0 exploits adds anything to a model that sees
  position.

Leave for later stages:

- **R3c** (initialized, trainable table) and **trinucleotide tokens**: only meaningful
  if A2 or A3 moves; they refine a positive result.
- **PseKNC and windowed GC branches**: more global vectors of the kind A4 already
  tests.
- **Mid and early fusion of sequence-aligned inputs**: needs A3 to show that the
  physicochemical profile carries something beyond one-hot.
- **DNA-BERT vector branch and fine-tuned DNA-BERT**: highest cost, an unresolved
  pretraining-overlap reading, and weak prior relevance at 81 nt in prokaryotes.
- **Attention fusion, A-CapsProm, SparseCapsProm**: no design exists; each needs a spec
  first.
- **Multi-output heads**: no hypothesis on the table.
- **251-nt models**: blocked by the eukaryotic builds.

The reason for this cut is that every pilot arm reuses one trunk and one training rule,
so 315 fits separate four effects (parameterization, token capacity, physicochemical
prior, second input and its fusion point), and each later item either refines one of
these or needs a design that does not exist.

## Open decisions

| Id | Decision | Proposal |
| --- | --- | --- |
| M-1 | CNNProm `orig-pub` replay | Add one for the two prokaryotic Table 2 datasets, labeled not comparable with common-protocol results |
| M-2 | Fine-tuned DNA-BERT, iPro-MP, EDEN | Defer DNA-BERT to a named later stage; decide whether iPro-MP is retrained; drop EDEN unless a design is written |
| M-3 | Vocabulary | "Multi-branch" in text; `multi_head` only as the existing key |
| M-4 | Rank of the physicochemical tables and subsets | Compute and record before freezing A3; choose all 38 properties for the pilot |
| M-5 | Auxiliary output heads | None |
| M-6 | G0 grid | The grid of Part 3, features fixed |
| M-7 | G2a matching (D3 of the selection protocol) | Decide before any G3 test result; the anchor is the local lock (R-180) |
| M-8 | R-163 points 2b and 3 | Pretraining epoch budget; fine-tuning layers, learning rate, epochs |
| M-9 | Between-studies scenario | Inference only, descriptive (E12) |
| M-10 | Variant implementation | A separately named model per variant; the basic CapsProm class and its contracts unchanged |
| M-11 | G3 search scope under protocol v6 | Whether all 36 datasets get a K = 50 study (about 133 h before pruning, if time scales with training rows), and whether the screening on 13 datasets fixes the space for the 23 iPro-MP datasets |
| M-12 | Reference-configuration arm in the campaign | Keep it as a descriptive arm (E5), since the earlier v4 campaign used other partitions |
| M-13 | 251-nt CapsProm reference | A new versioned model contract when the eukaryotic builds exist |
| M-14 | SparseCapsProm and A-CapsProm | A spec each before any code |
| M-15 | Pilot P | Arms, datasets, seeds, δ, and the promotion rule as written; host as in R-175 |
| M-16 | Where the Holm families end | Confirm that E8 to E10 stay outside both families, including when a variant is promoted to a candidate |
| M-17 | Parsimony preference for G3 | **Decided (R-205):** rules A and B of Part 3 with δ = 0.01; no parameter cap |

## Documents that lag behind the log

These approved documents still describe a state that later log entries changed. They are
listed so that this document is not read as contradicting them; each update belongs to
its own versioned change.

- `specs/model_group_selection_protocol.md` still describes the pooled global setting,
  the 13 datasets, and protocol v5. R-180 replaced the pooled setting with cluster-out
  transfer and moved the G2a anchor to the local lock; R-162 extended the scope to 36
  datasets under protocol v6. R-180 defers the spec update until R-163 is complete. Its
  tie rule (within 0.005 MCC) is superseded by rule B of M-17 (R-205).
- `specs/cnnprom_published_architecture_baseline.md` and
  `specs/prokaryotic_orig_common_training.md` still carry the pooled `cnnprom_usual`
  entry.
- `specs/capsprom_canonical_experiment.md` describes the 30-epoch, 26-dataset contract;
  the reference configuration used since then has a 50-epoch ceiling and runner
  contract 7.
- `specs/project_spec.md` lists baselines (iPro-MP, EDEN, fine-tuned DNA-BERT) and
  SparseCapsProm without a design (M-2, M-14).
- `specs/substitution_sensitivity_protocol.md` names "basic CapsProm versus the matched
  CNN" as its primary contrast; under R-149 and R-180 the capsule side is the local G3
  lock.

## Log entry

R-205 records this draft and the M-17 decision. Later decisions on M-1 to M-16 each get
their own entry.

## What this document does not authorize

No materialization, screening, search, training, final fit, transfer, or test
evaluation, and no change to any dataset, partition, contract, or gate. Each step needs
its own versioned contract and a separate owner authorization.
