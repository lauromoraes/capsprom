# Modeling Methodology

## Status and scope

Draft for owner review (2026-11-15, log R-205; state updated 2026-11-17, log R-230).
Decided so far: M-4 (F-212), M-8 and M-11 (R-232), M-10, M-15 (R-226), M-17 (R-205),
and M-18, M-19, and M-19a in outline (R-207). The rest awaits owner review. This document authorizes
nothing: no configuration, contract, state file, run, or gate changes, and no dataset or
partition is touched. Pilot P runs under its own contract and release (R-227, R-228).

It organizes the modeling side of the thesis in one place: which models exist and what
each is for, which inputs and architectures are combined, how hyperparameters are
optimized, and which comparisons answer which question. It consolidates decisions that
are spread over other specs and the research log, and it adds proposals where nothing is
decided. Every statement carries one of three labels:

- **Decided**: approved by the owner, with the log entry or spec named.
- **Implemented**: code and tests exist; "executed" is stated separately.
- **Proposed** or **Open**: new in this document, or still awaiting an owner decision.
  Open items are collected under "Open decisions" as M-1 to M-19.

Where this document and an approved spec disagree, the approved spec and the research
log win. Known lags between approved specs and later log decisions are listed under
"Documents that lag behind the log".

## Division of work and dependencies

Dataset preparation runs in another work stream. The final list of eligible datasets,
their identities (`orig-common-v1`, `recon`), partitions, inner folds, dependency
clusters, and exclusion ledgers are **inputs** here. This document never redefines them.

| Id | Input from the data stream | State on 2026-11-17 | Blocks |
| --- | --- | --- | --- |
| DEP-1 | Training contract under evaluation protocol v6 for the 36 prokaryotic datasets (successor of `configs/prokaryotic_orig_common_training_v1.yaml`, which covers 13) | Approved in design as `configs/prokaryotic_orig_common_training_v2.yaml` (R-234, R-235); execution gates closed | Every confirmatory fit on the 23 iPro-MP datasets; E3, E5 at full scope |
| DEP-2 | The 36 `recon` builds with `genomic_gc_matched` controls (negative-control protocol v2) | **Delivered.** Build config v3 (`f0f2ce43…`); audit v2 passes all 36 panels (R-210, F-202). Eligibility manifest v6 (`d432ca78…`, R-213) admits the 36 `recon-genomic-v3` identities for pretraining and the zero-shot test panel only; `pretraining_enabled` and `zero_shot_use_enabled` stay false. Limitation: iPro-MP 10 loses 8.3% of its positives (F-200) | Pretraining pools, zero-shot tests (E6, E7); E15, E16 through DEP-8 |
| DEP-3 | Cluster-out exclusion ledger E(C) and the residual test-dependence audit | **Delivered** under exclusion contract v3 (R-214 to R-221): 110,038 cross-dataset edges, 7,471 across clusters (F-207); each pool(C) loses at most 0.23% of its records, and iPro-MP records are 84 to 88% of every pool (F-208); rule (ii) would drop 0.41% of the `orig-common-v1` and 0.14% of the `recon` test records, median pool Jaccard 0.93 (F-209). Still closed: `epoch_and_final_fit_rule_decided` (M-8, this stream), pretraining, and test evaluation | E6, E7 (also M-8); E12 |
| DEP-4 | Materialization of the 13 datasets under the approved training contract | Gate closed | E2 (screening), E1 |
| DEP-5 | Eukaryotic 251-nt builds and their protocol | **Protocol approved (2026-11-23, R-259, R-260):** `specs/eukaryotic_protocol.md` and `configs/eukaryotic_evaluation_protocol_v1.yaml`. Builds v5 and reconstructed v3 exist (R-171). Reconstructed v3 is the primary reading; local and cluster-out transfer settings; per-dataset G3 search in a 251-nt space fixed by its own screening; G1 Table 2 and S1, G0, the R-225 references; three organism clusters with an exclusion ledger; a 251-nt genomic control build for a pool sensitivity and a descriptive panel. Still missing: the eligibility and dependency manifests, the exclusion contract, the control build, M-13, the screening, and the training contracts | E13 |
| DEP-6 | Execution gates of evaluation protocol v6 | All false in v6. **Execution successor approved (2026-11-24, R-292, R-293):** `configs/evaluation_protocol_v6_execution_v1.yaml` sets the eight evidenced gates true, with the below-minimum cluster interval specified and tested; `confirmatory_ranking_enabled` and `test_evaluation_enabled` stay false until the E3 locks and final fits | Any test evaluation |
| DEP-8 | For the global configuration on `recon` (M-18): a training contract for the `recon` builds, with each dataset's train and test partition and its five homology-grouped inner folds | **Contract approved (2026-11-23, R-258, R-260):** `configs/prokaryotic_recon_training_v1.yaml` with eligibility manifest v7, which adds the use `global_configuration_recon_secondary`. It covers all 36 datasets, lets the *E. coli* panels go to bioserver03 as in R-172, and adds an `orig-common-v1` test sensitivity on shared positives and the rule (ii) sensitivity. M-18a to M-18f stay with the E15 and E16 study contracts. Background: the `recon` `records.csv` of build config v3 inherits `group` and `partition` (test, train:0 to train:4) from `orig-common-v1`, the column the `orig-common` training contract already reads, and the build enforces zero edges across all six partitions, controls included. Each fold is 1:1 (one control per paired positive, `specs/negative_control_protocol_v2.md` §3.1) and slightly smaller than its `orig` fold. The audit passes (R-210) and manifest v6 admits the identities (R-213). Missing: the `recon` training and evaluation contract that pins these records, owned by this stream and authorized separately. It must carry the reporting rules of manifest v6, the CDS-only reference (R-211), and the intragenic and intergenic strata (R-223). The two *E. coli* `recon` datasets are local-only and need run authorization to move to a host (R-198). Cross-dataset links can reach a test partition only through the choice of the shared configuration, which is declared, not removed | E15, E16 |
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
| **CapsProm, reference configuration** (below) | The fixed CapsProm of the pilots and the descriptive reference arm; not a starting trial of the local G3 studies, which start with none (R-280) | Common protocol | R-151 (enqueued as trial 0, withdrawn for local G3 by R-280), R-176 | `models/capsprom.py`, runner contract 7 | 900 inner folds and 180 final fits on the earlier 18-dataset v4 campaign; E. coli pilot; final-fit pilot. All exploratory |
| **CapsProm, locked G3** | "Best CapsProm" per dataset; the proposed model of the primary contrasts | Common protocol | R-149 to R-151; frozen space R-279; no starting trial R-280 | Screenings (`g3_screening.py`); search core `search.py` (R-261 to R-266) and local driver `g3_local.py` (R-282), no final-fit step yet; contract approved in design (`configs/capsprom_g3_local_study_v1.yaml`, R-280, R-281) | Screenings v1 to v3 (exploratory); no search |
| CNNProm `cnnprom_table2`, `cnnprom_usual` (**G1**) | Literature baseline; comparator of both primary contrasts | Common protocol | R-122, R-123, R-149, R-173 | `CnnProm`, `CnnPromLayered` | E. coli pilot folds and final fits; final-fit pilot |
| Logistic regression and XGBoost on k-mer features (**G0**) | Cheap floor, with cost | Common protocol | R-147 (per-dataset grids); M-6 (R-345) | Classical runners | Fixed-hyperparameter runs only; grid contract approved (`configs/g0_local_grid_v1.yaml`, R-345, R-350); grid runner `g0_grid.py` (R-349); v2 grid run (R-374, F-225) and final fits run (R-385, 396 models on bioserver04); test scoring pending with G1 and G3 |
| GC-only reference | Composition floor for each panel | Diagnostic | R-052, pilot contract | `pilot_classical.py` | E. coli pilot folds |
| Matched CNN (**G2a**) | Same stem as the locked G3, no capsules, matched parameters: attributes a difference to the capsule part | Ablation | R-149; anchor moved to the local lock (R-180, E4); a second instance on the global `recon` lock (E15-3, M-19d); matching rule D3 decided (R-263, R-264) | No | No |
| Uniform-routing CapsProm | Routing-by-agreement against equal coupling | Ablation | Kept as an ablation (R-151) | `routing_mode: uniform` | Development diagnostics only |
| `cnn_control` | Minimal CNN of the learnability diagnostics | Diagnostic | Development only | Yes | Learnability runs |
| Legacy CapsProm-1C | The original one-output-capsule model | Reproduction (historical) | Roadmap decision; `specs/capsprom_reproduction.md` | Yes | Smoke runs |
| Embedding-CapsProm (`k=1`, `k=2`) | Learned token representation in place of one-hot | Ablation, possibly a candidate variant | Boundary and naming (`specs/capsprom_canonical_experiment.md`) | No | No |
| Physicochemical-table CapsProm (frozen, initialized) | Biological prior on the token representation | Ablation | Three-arm design (same spec) | Encoder only | No |
| Multi-branch CapsProm | A second input beside the sequence | Ablation, possibly a candidate variant | Interface requirement (`specs/feature_architecture.md`) | Feature builder only | No |
| Efficient-CapsNet arms Q1 to Q4 and Q3m | Depthwise-separable primary capsules and self-attention routing (Mazzia et al. 2021) at the G3 lock | Pilot arm; ablation at the lock if promoted | R-332 (pilot first, owner 2026-11-30) | `capsprom_efficient.py`; contract draft `configs/modeling_pilot_q_v1.yaml` | No |
| Corrected Efficient-CapsNet arms S1, S2, S2L | Bounded vote sum and attention pooling over input capsules at the G3 lock | Pilot arm; paused after 20 of 135 jobs (R-401) | R-397, R-398 (owner 2026-12-01) | `capsprom_efficient.py`; `configs/modeling_pilot_s_v1.yaml` | No |
| Corrected Efficient-CapsNet arms with learned gain S1g, S2g | S1 and S2 with a learned per-class gain on the class-capsule input | Pilot arm; ablation at the lock if promoted | R-401, R-402 (owner 2026-12-01) | `capsprom_efficient.py`; contract draft `configs/modeling_pilot_s_v2.yaml` | No |
| Cosine-logit attention pooling S2c | S2g with the logit `tau[j] cos(u[j,i], mean_k u[j,k])`, `tau` learned per class from 10 | Pilot arm; ablation at the lock if promoted | R-411, R-412 (owner 2026-12-01) | `capsprom_efficient.py`; contract draft `configs/modeling_pilot_s_v3.yaml` | No |
| SparseCapsProm | Proposed extension: entmax-1.5 pooling and shared votes on S2g at the G3 lock; pilot T, arms T1 to T5 (2 × 2 plus two rank-2 arms) | Pilot arm; candidate for E14 if promoted | Proposal `specs/sparse_capsprom_proposal.md` (not approved); base, map, and rank-2 arms decided (R-483) | `capsprom_efficient.py` (`803493d`) | No |
| A-CapsProm | Proposed extension | Not defined | Listed in `specs/project_spec.md` and the roadmap | No | No |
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
- Decided (M-1, R-343): a CNNProm `orig-pub` replay on the two prokaryotic Table 2
  datasets (*E. coli* σ70 and *B. subtilis*): the released files as published, a new
  stratified random 70/10/20 split per seed, ten seeds, the epoch of best validation
  accuracy with no refit, and Sn, Sp, and CC on the 20% test split. It checks that the
  reimplemented CNNProm reaches the published numbers, is labeled not comparable with the
  common-protocol results, feeds no choice, and runs only after the G1 and G3 test
  evaluations. Contract `configs/cnnprom_orig_pub_replay_v1.yaml`, approved (R-353).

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

M-3 is decided (R-329): thesis and repository text use "multi-branch", and `multi_head` stays only as the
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
   **Computed (M-4, F-212):** `normalized-dinuc.tsv` (`6aa11cc3…`) has rank 12, with a
   small 12th singular value (0.027) and 14 distinct rows (AC and GT, GA and TC are
   reverse-complement pairs with equal properties). R3a with all 38 properties is
   therefore a real constraint on the dinucleotide geometry, not a reparameterization of
   R2b. The rank of any other subset is recorded before that subset is used.

### Model by representation matrix

`E` executed (exploratory), `I` implemented, `P1` to `P3` proposed priority (P1 enters
the pilot), `L` later, `–` not applicable or not planned. The P1 cells are implemented
and running in pilot P (R-227 to R-229).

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

The values marked "proposed" below were fixed by the owner for pilot P (R-226) and are
implemented as separately named models in `src/capsprom/models/capsprom_variants.py`
(R-227): `capsprom_embed_k1` (A1), `capsprom_embed_k2` (A2), `capsprom_physchem_dinuc`
(A3), `capsprom_branch_capsule` (A4), `capsprom_branch_decision` (A5), and
`capsprom_branch_capsule_permuted` (A6). The `CapsProm` class is unchanged. Details fixed
in R-226: both embedding tables are bias-free with the PyTorch default initialization;
the vector branch takes the G0 blocks `kmer_frequency_3` and `gc_content_skew`,
standardized with mean and SD of the fold's training rows, then dense 64 with ReLU, then
dense to 8 capsules of dimension 8; A5 concatenates the 32 class-capsule values with the
64 hidden vector units before a linear layer to 2 outputs; A6 uses one fixed permutation
per fold job, seeded by seed and fold, separate for training and validation rows and
equal in every epoch.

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

### Efficient-CapsNet arms (pilot Q, R-332)

Decided by the owner on 2026-11-30 (R-332) and implemented as separately named models in
`src/capsprom/models/capsprom_efficient.py` (M-10). The architecture follows Mazzia et al.
(2021) as written in the reference code (EscVM/Efficient-CapsNet): the primary capsules are a
depthwise convolution only, with a kernel spanning the whole feature map, and the routing is one
non-iterative self-attention pass. Every arm takes the stem, learning rate, and batch size of a
dataset's G3 lock and keeps 2 class capsules of dimension 16, the margin loss, the disabled
decoder, and the capsule-length score. Nothing is re-tuned.

- **Q0.** The G3 lock (anchor).
- **Q1 `capsprom_effcaps_routing`.** Self-attention routing in place of dynamic routing:
  votes `u[j,i] = W[i,j] x[i]`, agreement `u[j,i] . sum_k u[j,k] / sqrt(16)`, softmax over
  classes plus a learned bias initialized at zero, one weighted sum. One component; 2 parameters
  per primary capsule are added.
- **Q2 `capsprom_effcaps_primary`.** Depthwise-separable primary capsules: a depthwise convolution
  with the lock's primary kernel and stride, then a pointwise convolution to the lock's
  `primary_channels x primary_dim`; dynamic routing kept.
- **Q3 `capsprom_effcaps`.** Q1 and Q2 together; the variant proper.
- **Q4 `capsprom_effcaps_faithful`.** The reference-code form on the lock stem: whole-map depthwise
  kernel, `F / 8` capsules of dimension 8, the exponential squash on both capsule layers, and the
  Keras `he_normal` routing weights.
- **Q3m.** Q3 with `primary_channels` widened to within 5% of the lock (the D3 tolerance), as the
  capacity control.

Q1 to Q3 keep the Hinton squash and the lock's weight initialization, so that each changes one
component. The lock stem has no batch normalization and keeps none. Over the 36 locks, Q3 has a
median 0.48 of the lock's parameters and Q4 0.07; Q3m needs 21 to 61 primary channels (median
32.5). The primary reading is unmatched, with counts reported (M-17); Q4 is not matched, since
that would need a stem of about 2,500 filters.

### Corrected Efficient-CapsNet routing (pilot S, R-397, R-398)

The R-397 diagnostic of pilot Q v2 found two faults of self-attention routing at the lock's
scale of 416 to 2,457 primary capsules (about 16 in the reference MNIST model). In Q1 the votes
grew during training and the unnormalized sum `s[j] = sum_i c[j,i] u[j,i]` saturated the squash
(median pre-squash norm 140 on P. putida), so the class capsules stopped learning. In Q3 the
agreement stayed near zero, so every coupling stayed at 1/2 and the routing acted as uniform
routing. Approved by the owner on 2026-12-01 (R-398) and implemented in
`src/capsprom/models/capsprom_efficient.py` as separately named models (M-10); Q1 to Q4 are
unchanged.

- **S1 `capsprom_effcaps_mean`.** Q3 with the sum scaled by `J / N` (two classes, `N` primary
  capsules), so uniform couplings give the mean vote. Corrects the saturation only.
- **S2 `capsprom_effcaps_pool`.** Q3 with attention pooling: logits
  `u[j,i] . mean_k u[j,k] / sqrt(16) + b[j,i]`, softmax over inputs `i`, so `s[j]` is a convex
  combination of the votes of class `j`. The sum is bounded by construction, the logit scale does
  not grow with `N`, and the couplings can select positions.
- **S2L `capsprom_effcaps_routing_pool`.** The pooling of S2 on the lock's primary capsules (Q1
  form); tests whether the correction recovers Q1.

S1 and S2 have the parameters of Q3, S2L those of Q1.

Pilot S v1 was paused after 20 of 135 fold jobs (R-401). Both corrections put `s[j]` on the scale
of one vote; Adam's step does not depend on the gradient scale, so at the lock's learning rate the
class capsules moved about `N / J` times more slowly than in Q3, and the arms underfit (last
training loss 0.11 to 0.19 against about 0.016 for Q3 on Chlamydophila). Approved by the owner on
2026-12-01 (R-402):

- **S1g `capsprom_effcaps_mean_gain`, S2g `capsprom_effcaps_pool_gain`.** S1 and S2 with `s[j]`
  multiplied by a learned gain `exp(g[j])` before the squash, `g[j]` initialized at `log(N / J)`.
  At initialization S1g equals Q3 exactly and S2g equals Q3 under uniform couplings; the log form
  lets Adam change the gain by a ratio, and training can lower it if the sum saturates. Two
  parameters more than Q3. S2L is not carried over.

Pilot S v2 promoted nothing (R-408), and its S2g pooling stayed uniform at initialization, best,
and last epoch (R-409, R-410): with vote norms near 0.005 the dot-product logit is near 1e-5,
although the directions of the votes vary with the window (R-411). Approved by the owner on
2026-12-01 (R-412):

- **S2c `capsprom_effcaps_pool_cos`.** S2g with the logit
  `tau[j] cos(u[j,i], mean_k u[j,k]) + b[j,i]`, which does not depend on the vote scale, and
  `tau[j] = exp(t[j])` learned per class with `t[j]` initialized at `log(10)`, the initial logit
  scale of the scaled cosine attention of Swin Transformer V2 (Liu et al. 2022). At `tau = 1`
  the pooling stays near uniform on the S2g votes, and Adam needs over 3,000 steps at the locks'
  learning rates to move `t` from 0 to `log(10)`. The gain of S2g is kept. Two parameters more
  than S2g; with non-uniform weights at initialization, S2c does not start equal to Q3.

### Reverse-complement equivariant arms (pilot R, R-338)

Drafted on 2026-11-30 (R-338) and approved by the owner the same day (R-340), under the
DNA-specific extension boundary of `specs/capsprom_reproduction.md`: a strand mechanism enters
only as a separately versioned ablation, and TSS-oriented windows are not made strand-invariant
without a dataset-specific justification. The model is `CapsPromRC` in
`src/capsprom/models/capsprom_rc.py` (M-10). One-hot input is in A, C, G, T order, so the reverse
complement (RC) of a window reverses its position and channel axes.

- **Weight sharing.** The stem has `convolution_filters / 2` filters, each also applied as its RC
  (channels and kernel reversed); the primary convolution, with `primary_channels / 2` capsule
  types, is also applied as its RC (stem halves swapped, kernel reversed). An RC of the input
  then permutes the primary capsules, `(+, c, t) <-> (-, c, T-1-t)`, and leaves each pose vector
  unchanged; squash and the agreement of dynamic routing preserve this.
- **Heads.** `capsprom_rc` routes over all primary capsules with ordinary weights, so its score
  depends on orientation, as TSS-oriented windows require. `capsprom_rc_invariant` ties the
  routing weights across the permutation, so a window and its RC get the same score; it is a
  diagnostic of strand signal, never promoted.
- **Conditions.** Exact equivariance needs an RC-symmetric position grid,
  `(81 - convolution_kernel + 1 - primary_kernel)` divisible by `primary_stride`, which all 36 G3
  locks meet, and even widths; an odd `primary_channels` (15 of 36 locks) is rounded up (R-340).
  The decoder is not supported. `tests/test_capsprom_rc.py` checks the permutation and the
  invariance on random weights.
- **Augmentation control.** `capsprom_basic_rcaug` is the locked CapsProm reading each training
  row in RC orientation with probability 0.5 (CPU generator seeded by the unit seed and saved in
  every checkpoint); validation rows are read as given.
- **Size.** At the lock's widths the stem and primary convolution have half the weights: over the
  36 locks the oriented arm has a median 0.71 of the lock's parameters (0.65 to 0.82); doubling
  `convolution_filters` restores about the lock's size (1.00 to 1.08). The primary reading is
  unmatched, with counts reported (M-17).
- **Strand signal in the negatives.** Every CNNProm *E. coli* and *B. subtilis* negative is an
  opposite-strand CDS window (F-129), so the RC of a negative is a sense-strand CDS window. An
  oriented model may use that signal; the invariant one cannot, and the pilot reports the gap.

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
  lower median of the five fold-best epochs (R-098, protocol v6). Under comparison with
  the max of the five fold-best epochs (R-471, `configs/epoch_rule_comparison_v1.yaml`):
  leave one fold out on the inner curves, the max becomes the primary rule for every group
  and both sides of every contrast only if the median over units and datasets of the
  per-dataset median MCC gain is at least 0.01; the losing rule is a sensitivity with no
  p-value. This replaces the epoch-floor sensitivity (R-315 to R-327).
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
| G0 | Proposed grid: logistic regression `C ∈ {0.01, 0.1, 1, 10}`; XGBoost `max_depth ∈ {3, 4, 6}` × `n_estimators ∈ {300, 600}` × `learning_rate ∈ {0.05, 0.1}`; features fixed at R4a `k = 3` plus R4b | Exhaustive grid per dataset, mean inner MCC; logistic regression standardized within each fit; family lock within 0.005, cheapest first; best member by inner MCC | 4 + 12 configurations × 5 folds per dataset, CPU on bioserver04 | Scope decided (R-147); grid decided (M-6, R-345); contract approved (`configs/g0_local_grid_v1.yaml`, R-350); runner written (R-349); no release; v1 grid run (R-364); v2 primary approved (`configs/g0_local_grid_v2.yaml`, R-367, R-368) |
| G1 | Nothing | – | – | Decided (R-149) |
| G2a | Nothing; derived from the local G3 lock (E4) and from the global `recon` lock (E15-3) | – | – | Matching rule decided (D3, R-263, R-264; M-7) |
| G3 | Stem filters and kernel; primary channels, dimension, kernel, stride; routing iterations and gradient mode; learning rate; batch size | Screening (scrambled Sobol, 64 points, fold 0) to freeze the space, then Optuna TPE, multivariate, sequential, with fold pruning | K = 50 trials per study, S = 10 unpruned start-up trials, one study per dataset | Decided (R-151, R-152, R-155); screenings v1 to v3 run and space frozen (`configs/capsprom_g3_frozen_space_v1.yaml`, R-279); no starting trial (R-280); search core `search.py` and local driver `g3_local.py` written (R-282); Optuna declared in `requirements/base.txt` |
| Ablations and variants of Part 2 | Nothing by default (next section) | – | – | Proposed |

Screening ranges, the Sobol and sampler seeds, pruning rungs (2, 4, and 5 folds), the
criterion, and the lock rule are those of `specs/model_group_selection_protocol_v2.md`
(R-376) and are not repeated here. v1 of that protocol held a tie rule (within 0.005 MCC,
fewer parameters, then lower trial number), which rule B of M-17 replaced.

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
  trial 0; it stays as the descriptive reference arm (E5, M-12). For the local G3
  studies the reference lies outside the frozen space by its learning rate alone, and the
  owner chose to enqueue no other configuration in its place (R-280): every local study
  starts with no enqueued trial, and its first S trials are the random start-up trials.
- The rule was written for the 13 screened datasets. Whether it holds for the larger
  iPro-MP datasets is part of M-11: decided in R-232, rule A reads the screening scores of
  all 36 datasets (screening v1 on the 13, screening v2 on the 23).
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
  contract before any test result. This costs as much as G3. That contrast stays outside
  every Holm family (M-16, R-379).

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
final-fit rule is A with C as sensitivity (R-189). R-163 points 2b and 3 are decided
(M-8, R-232):

- **Pretraining epoch selection (M-8a).** One fit per pretraining: train on folds 1 to 4
  of pool(C) (the folds approved in R-214), validate on fold 0, and keep the checkpoint
  with the best fold-0 MCC; ties go to the lower validation loss, then the earlier epoch.
  No refit. The validation records belong to the pool, never to the target cluster. This
  is a declared deviation from rule A, chosen for cost: rule A on the pool would take
  about 3,600 fits against about 600.
- **Pretraining budget (M-8b).** Ceiling 20 epochs, patience 5, fixed before any run. A
  pool epoch has about 3,000 updates at batch 64, against tens in a small dataset.
  Reaching the ceiling is recorded as a monitoring statistic only, as in R-098.
- **Fine-tuning (M-8c).** Every layer is trained, with the learning rate, batch size,
  and optimizer of the target's lock; only the initialization differs from the local
  setting. The optimizer state starts fresh. Epochs follow rule A on D's inner folds
  (ceiling 50, patience 15, lower-median epoch, refit from the pretrained weights), and
  each inner fold and the refit start from the same pretrained weights of that seed.
- **Consequence for the C sensitivity.** Zero-shot has a single pretrained checkpoint per
  seed, so the zero-shot form of sensitivity C (R-189) lapses. C stays for the local and
  fine-tuned models.

No hyperparameter is searched in the transfer setting.

### Global configuration on `recon` (owner direction 2026-11-15, M-18)

**Direction (project owner, 2026-11-15).** The claim "one CapsProm architecture serves
every organism" is evaluated with a global CapsProm configuration obtained by
optimization on all datasets, weighted so that the unequal number of rows per dataset
does not decide the result. The counterpart is one CNNProm architecture for every
organism. These evaluations use `recon` datasets only. "Global" means one configuration
(architecture and training hyperparameters) shared by all datasets; one model is still
trained per dataset. No pooled model is trained.

| Element | Design |
| --- | --- |
| Data | Training, selection, and test of every model on that dataset's own `recon` build (DEP-2, DEP-8). No `orig` partition enters this setting |
| CapsProm side | One study for all datasets. A trial is one configuration trained on the inner folds of every dataset; TPE, the frozen space, and the reference as trial 0 as in the local search. The locked configuration is then fitted on each dataset's training data with the ten seeds and final-fit rule A |
| CNNProm side | `cnnprom_usual` (200,21,2) on every dataset, including the two with a Table 2 row, with the same folds, seeds, and epoch rule. No search: it is the authors' default |
| Objective and weights | A trial's score is the weighted mean of the per-dataset inner MCC at 0.5 (each the mean of that dataset's five folds), with equal weight per unit (M-18a). Row counts do not enter: a dataset of 646 rows counts as much as one of 16,477. A pooled MCC or a row-weighted mean is not used |
| Lock | Rule B of M-17 on the global score: the smallest configuration within δ = 0.01 of the best |
| Test | Each dataset's `recon` test, once, after the lock. Per-dataset MCC; dataset effect and cluster unit as in protocol v6 |
| Relation to earlier decisions | This is the single-configuration selection of R-147, which R-149 replaced by per-dataset search for the primary contrast. It returns as a separate setting and does not change the primary contrasts (R-149, R-180). Proposed as secondary |

Each model is trained and tested inside one dataset, so the test independence is that
of the dataset's own homology-grouped partition. No cross-dataset exclusion ledger is
needed.

Points that the direction leaves open, each with a proposal:

- **M-18a, weighting unit.** Equal weight per dataset, or per dependency cluster and
  then per dataset inside it. The 30 primary targets fall in 24 clusters, so equal
  dataset weights count an organism with several datasets more than once. Proposal:
  cluster first, which also matches the inference unit.
- **M-18b, scale of the scores.** A mean of raw MCC is dominated by the datasets where
  configurations differ most, not by the largest ones. Options: raw mean; mean of the
  per-dataset regret (best MCC seen on that dataset minus the trial's); mean rank.
  Regret and rank depend on the other trials, which complicates a sequential sampler.
  Proposal: raw mean for the sampler and the lock; regret reported beside it.
- **M-18c, pruning.** The fold rungs of the local search (2, 4, 5) apply to one
  dataset. Proposal: a rung is a fold completed on every dataset, with the same median
  rule on the weighted score, so that no dataset is dropped from a pruned trial.
- **M-18d, budget and space.** One trial costs one fit per fold on every dataset, so
  K = 50 is of the order of the full local search of M-11 (about 133 h before pruning on
  the `orig` row counts). Proposal: decide K after the screening analysis. The approved
  screening runs on `orig` data of 13 datasets; whether its frozen space is accepted for
  a `recon`-only setting is part of this point.
- **M-18e, status and added comparisons.** Secondary with its own Holm family entry, or
  descriptive. The study ledger also gives, at no cost, the best trial of each dataset
  taken alone; the gap between it and the global lock (inner MCC only, never test)
  describes what a single configuration costs. A test comparison against per-dataset
  locks would need local searches on `recon`, which no decision provides.
- **M-18f, scope of "recon only".** Read here as applying to this setting. The local
  and transfer settings keep `orig-common-v1` for training and their decided test
  panels (R-185) unless the owner says otherwise.

No multi-dataset search runner or `recon` training contract exists. None is authorized
by this section.

### Optimized global CNN on `recon` (owner direction 2026-11-15, M-19)

**Direction (project owner, 2026-11-15).** The CNN side of the global setting is also
optimized: the project finds its own "CNNProm optimized for all datasets". The CNN
architectures already evaluated before capsules are added (the matched CNN used to
measure the gain from capsules) may be reused to start that optimization.

This restores the searched CNN group G2b of R-146 and R-147 (one configuration per group
for all datasets, equal budget with G3), which lapsed with R-149. It is restored for the
global setting on `recon` only.

| Element | Design |
| --- | --- |
| Identity | A new group, a searched CNN in the CNNProm family (convolution, pooling, dense head, softmax). It is the project's model, not the published one: the label must not be `cnnprom_*`, and G1 stays the literature baseline (R-149). Proposed name: G2b, "optimized CNN" |
| Protocol | The global study of M-18 with the same datasets, folds, objective weights, selection seed, pruning, K, and lock rule as the CapsProm study. Equal budget for both groups (R-147) |
| Starting trials | Enqueued before the sampler runs, in a fixed order: `cnnprom_usual` (200,21,2); the two prokaryotic Table 2 architectures; the matched CNN of the reference CapsProm configuration. Each must lie inside the frozen CNN space |
| Final fits and test | The locked CNN configuration on each dataset's `recon` training data, ten seeds, final-fit rule A, `recon` test once |
| Roles of the three CNNs | `cnnprom_usual`: what the literature default reaches. Optimized CNN: what a CNN reaches under equal search effort. Matched CNN (G2a): what the capsule part adds over the same stem. They answer different questions and are not interchangeable |

Points that the direction leaves open, each with a proposal:

- **M-19a, which matched CNN seeds the study. Decided (project owner, 2026-11-15):**
  the matched CNN of the reference CapsProm configuration, which is known before any
  search. The two studies therefore stay independent and can run in either order; no
  result of the capsule study enters the CNN study. The matched CNN of the global
  CapsProm lock is not a starting trial; it remains the attribution control (G2a). The
  matching rule D3 (M-7) must be decided before the CNN study contract.
- **M-19b, the CNN space.** Number of convolution layers (1 or 2), filters, kernel
  length, pooling, dense units, dropout, learning rate, batch size. It must contain the
  published architectures and the stem range of the CapsProm space, or the starting
  trials cannot be enqueued (the lapsed D7). No screening exists for it. Proposal: a
  Sobol screening on the pattern of E2 before the space is frozen.
- **M-19c, parsimony.** M-17 was decided for capsule models. Proposal: apply rule B to
  the CNN study as well, with the same δ, so that neither lock is favored by the rule.
- **M-19d, comparator of E15.** Proposal: global CapsProm against the optimized CNN as
  the main contrast of the setting, with `cnnprom_usual` kept as the literature anchor
  and the matched CNN of the global CapsProm lock as the attribution control.
- **M-19e, scope.** Read here as the global setting on `recon` only. The primary
  contrasts keep the published CNNProm as comparator (R-149, R-173); an optimized CNN
  per dataset is not introduced.

No CNN search space, configurable CNN class, or contract exists for this group. None is
authorized by this section.

### Scaled vote sum in capsule models (decided, M-20)

Decided (owner, 2026-12-04 and 2026-12-05; R-603, R-638). It records in the protocol what
the contracts since R-539 already carry, and nothing here changes an approved contract.

- **Evidence.**
  - Some CapsProm fits end as degenerate fits (constant predictor). Their class capsules
    saturate under the unscaled vote sum (R-436, R-441).
  - In the stem normalization pilot (N0, F1), dividing the coupled vote sum by the square
    root of the number of primary capsules (F1) removed every degenerate fit at twice the
    selected rate and lost no MCC (R-485). It kept the class capsules out of saturation in
    all 800 fits that had it (R-496). The fixed-scale stem normalization (N0) failed and is
    not used.
  - Under F1, twice the selected learning rate removed most late starts, at a median MCC
    cost within 0.01; four times the rate failed (R-538).
- **M-20a, model.** Every CapsProm model whose class capsules squash a dynamic-routing vote
  sum computes `squash(N^(-1/2) · Σ_i c_ij û_j|i)`, where N is the number of primary
  capsules (`vote_scaling: inverse_sqrt`). F1 adds no parameter. It is part of the model, not
  an arm.
- **M-20b, learning rate.** Under F1, the learning rate is twice the rate of the selected
  configuration: the 36 G3 locks (R-539) and the global base configurations s20 and s47 of
  E15 (R-541). The rest of each selected configuration is unchanged.
- **M-20c, scope.** F1 applies to:
  - G3, in every experiment whose capsule side is the local lock:
    `configs/capsprom_g3_local_final_v2.yaml` (R-544) replaced v1, whose final models are
    never evaluated on test (R-539), and `configs/capsprom_g3_local_final_v3.yaml` keeps F1
    and twice the rate and adds the learned per-class bias (SB2), superseding v2 (R-635).
  - E15 and the pilots of the global line: new contract versions name F1 and the doubled rate
    (R-541).
  - The capsule side of E8 to E10, and A-CapsProm, SparseCapsProm, and the reverse-complement
    variants, wherever their class capsules squash a dynamic-routing vote sum. The
    reverse-complement model already applies F1 (pilot U).
  - Arms whose routing already normalizes the sum are unchanged: the mean-scaled sum and
    attention pooling of the corrected Efficient-CapsNet routing (pilot S). The exemption is
    shown only at the lock dimensions: in pilot Y, SparseCapsProm (T3) saturated and
    collapsed where `d_in` was large against `d_out` (R-626), and the saturated share of
    the class capsules tracked the collapsed share there (R-636). A contract that moves the
    capsule dimensions of a normalized-pooling arm reports its degenerate-fit rate per cell
    (M-20f) and does not rely on this exemption.
- **M-20d, outside the scope.**
  - The CapsProm reference configuration (E5) runs in two forms (owner answer, 2026-12-04,
    R-603). The primary form is as published, without F1, because it reproduces Moraes et al.
    (2022). A second form adds F1 at the published learning rate, as a descriptive arm, to
    separate the effect of F1 from the gain of the search. Both report their degenerate-fit
    rate.
  - G1 and the CNNs have no vote sum. The matched CNN (G2a) is matched to the G3 lock's
    parameter count, which F1 does not change, so its rule D3 is unchanged. G2a takes the
    lock's learning rate under M-20b, twice the selected rate (owner answer 4), so the lock
    and G2a still differ only in the capsule part (Part 4, E4). The count includes the SB2
    bias of the v3 locks: 32 parameters in each of the 36 locks (2 class capsules of
    dimension 16), inside the D3 tolerance.
- **M-20e, selection under a different model.** The G3 locks and s20 and s47 were selected
  without F1 and are refit with it (owner choice, R-539). The thesis states this as a
  limitation; no new search is run. Pilots already read out at the old rate keep their
  decisions (R-541).
- **M-20f, reporting.** The degenerate-fit rate is reported for every capsule group as its
  own measure (R-434), next to the MCC, under the threshold of the stem normalization pilot
  (best validation MCC below 0.05). Each degenerate fit is also typed by the median
  class-capsule pre-squash norm at its best checkpoint, with the thresholds of R-652:
  saturated above 4.36 (output length above 0.95), dead below 0.3 (length below 0.083),
  otherwise neither (owner answer 5). The type is reported as counts next to the rate. A
  contract that does not record that norm reports the rate alone and says so.
- **Implementation needed before the extended scope runs.** These guards refuse F1 today:
  - `capsprom_variants.check_variant` (pilot P variants, E9 and E10);
  - `matched_cnn.d3_config` (G2a from a v3 lock; it also refuses SB2, and its test covers
    both F1 and SB2);
  - `g3_routing_coupling.primary_capsules` (E8 replay).

  Each guard is lifted with its own test when a contract needs it. The Efficient-CapsNet
  guard stays.
- **Owner answers.**
  1. The reference configuration runs both without and with F1 (M-20d; R-603).
  2. The reporting threshold stays at best validation MCC below 0.05 (M-20f; R-638). In
     pilot Y, no T0 fold and 9 of 855 T3 folds have a best validation MCC from 0.05 to 0.2,
     so the threshold sits in a near-empty gap there; every collapse came with saturated
     class capsules (R-636).
  3. E8 needs no separate check (R-638). Its comparison of dynamic against uniform routing
     at the lock, run under F1, is itself the test of whether routing does work under F1,
     and E8 reports the coupling deviation from uniform next to it. R-496 found the coupling
     farther from uniform with F1, and R-520 found it still soft.
  4. The matched CNN (G2a) inherits twice the lock's selected learning rate (M-20d; R-730).
  5. Each degenerate fit is typed as saturated, dead, or neither (M-20f; R-739).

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
| One architecture for every organism | One CapsProm configuration searched on all datasets with an equal-weight objective, one model per dataset, against `cnnprom_usual`; `recon` data only | Owner direction 2026-11-15; details open (M-18); needs DEP-2 and DEP-8 |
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
| P | Does any representation or fusion variant deserve a place in the matrix? | A0 to A6 | R1, R2a, R2b, R3a, R4a + R4b | Reference (no lock exists yet) | 3 datasets, seeds 42 to 44, 5 inner folds, epoch rule, training rows only | None | Paired inner MCC against A0 | 315 fits, about 4 to 7 h | Met: variant code and tests (R-227), contract and release (R-228), transfer (R-229). Running since 2026-11-17 |
| E3 | Local: how does the best CapsProm compare with the published CNNProm? (primary) | G3 lock against local G1 | R1 | No starting trial (R-280); the reference lies outside the frozen space | Protocol v6 common factors | G3 frozen space v1 (R-279), K = 50 per dataset | MCC, paired by seed, per cluster | G3: about 13.5 h for the 13 datasets and about 120 h for the 23 iPro-MP datasets at the same K, plus about 31 h of screening v2 (M-11, R-232). G1: 6 fits per dataset, architecture, and seed | E2; DEP-1; search runner; G1 execution contracts; DEP-6 for test |
| E4 | Do capsules add anything beyond their stem? (secondary) | G3 lock against G2a | R1 | G3 lock | As E3, plus stem and parameter count | None | MCC | As the G3 final fits: 60 fits per dataset | E3 locks; D3 (M-7) |
| E5 | What does the search buy over the reference, and what does CapsProm gain over the floor? (secondary and descriptive) | G3 lock against the reference; G3 lock against the best G0 member | R1; R4 | Reference | As E3 | None beyond E1, E3 | MCC | Reference final fits: 60 fits per dataset | E1, E3; M-12 for the reference arm |
| E6 | Does data from other organisms help beyond the target's own data? (primary for G3 against G1 in the transfer setting; descriptive for transfer against local) | Transfer G3 against transfer G1; each against its local form | R1 | Local lock per target | Pool(C), E(C), fine-tuning on `orig-common-v1`, final-fit A | None | MCC, paired by seed, per cluster | Up to 30 pretrainings per seed and group, one fit each on pools of about 200,000 rows with ceiling 20: roughly 600 fits and of the order of 100 to 220 h, plus fine-tuning at the local cost; the largest item of the campaign | DEP-2, DEP-3 (delivered); E3 locks; M-8 (decided, R-232); a successor of exclusion contract v3 or a release that records `epoch_and_final_fit_rule_decided` |
| E7 | Does one model generalize to an unseen cluster? (secondary) | Pretrained G3 and G1, zero-shot | R1 | Local lock per target | `recon` test, shared positives; `orig` test as sensitivity | None | MCC with AUROC beside it | Inference only | E6 |
| E8 | Is routing by agreement doing work? | Dynamic against uniform at the lock; routing iterations and gradient mode read from the trial ledger | R1 | G3 lock | Everything but routing | None | MCC | 60 fits per dataset; ledger part free | E3 locks |
| E9 | Does a learned or physicochemical token representation change performance? | A1, A2, A3 (and R3c if promoted) against the lock | R2a, R2b, R3a | G3 lock | Trunk and training settings of the lock | None (ablation at the lock) | MCC | 60 fits per dataset and arm | P outcome; E3 locks; M-4 |
| E10 | Does a second input add information, and does the fusion point matter? | A4 against A6; A4 against A5 | R1 with R4a + R4b | G3 lock | Branch widths, parameters | None | MCC | 60 fits per dataset and arm | P outcome; E3 locks |
| E11 | Where does each model look? | Locked G3, G1, G2a | R1 | – | Substitution protocol v1 | None | Regional sensitivity profile | Inference only | E3, E4; `specs/substitution_sensitivity_protocol.md` |
| E12 | Does a model trained on one study hold on another study of the same organism? | Local final fits, cross-scored | R1 | Lock | Test records filtered by exclusion-v2 edges | None | MCC with AUROC | Inference only | E3; DEP-3; M-9 |
| E13 | Do the conclusions hold at 251 nt? (descriptive) | 251-nt CapsProm, `cnnprom_table2` | R1 | A new 251-nt reference | Its own protocol | To be defined | MCC | Not estimated | DEP-5; a 251-nt model contract (M-13) |
| E14 | How do contextual and later models compare? | Fine-tuned DNA-BERT, R5a branch, SparseCapsProm, A-CapsProm | R5, others | – | – | – | – | Not estimated | M-2, M-14 |
| E16 | What does a CNN reach for every organism under the same search effort? (proposed, feeds E15) | Optimized global CNN (M-19); `cnnprom_usual` and the matched CNN as starting trials | R1 | `cnnprom_usual` as trial 0 | As E15 | A CNN space to be screened and frozen (M-19b), same K as E15 | Per-dataset MCC on `recon` test, per cluster | A second study of the order of E15, with cheaper fits, plus 60 final fits per dataset | As E15; a configurable CNN class; D3 (M-7); M-19 |
| E15 | Does one architecture serve every organism? (proposed secondary) | Global CapsProm configuration against the optimized global CNN (M-19) and `cnnprom_usual`, one model per dataset | R1 | Reference as trial 0 if inside the frozen space | `recon` builds, folds, seeds, epoch rule, objective weights | G3 frozen space, one study over all datasets, K open (M-18d) | Per-dataset MCC on `recon` test, per cluster | Of the order of the full local search (about 133 h before pruning at K = 50), plus 60 final fits per dataset and model | DEP-2, DEP-8; E2; multi-dataset search runner; M-18 |

Inference follows protocol v6 and is not redefined here: the dataset effect is the
median of seed-paired MCC differences, the unit is the dependency cluster, the test is a
two-sided Wilcoxon signed-rank test. There are three Holm families (M-16, R-379):

- primary: E3 and E6;
- secondary: E4, E5 (G3 against the best G0 member only), and E7;
- E15: E15-1 to E15-3.

Some comparisons stay outside every family. They are read with the robustness criterion of
R-183 and carry no confirmatory p-value:

- the G3-against-reference part of E5;
- the ablations E8 to E10, including a promoted candidate variant's contrast against G3;
- every sensitivity;
- the descriptive experiments.

### Reporting obligations from the data stream

Every 81-nt test report of every model group, in both identities and all settings,
carries these descriptive reports beside the primary metric. None enters Holm or selects
anything.

- **GC-only and CDS-only references.** One-feature logistic references fitted on
  training rows only, with MCC and AUROC (R-052, R-211).
- **Coding and non-coding strata** of the R-211 coding rule, and the positive-side split
  into intragenic and intergenic positives, each against all negatives, with AUROC and
  recall; a record whose loci disagree goes to a `mixed` stratum; a stratum with fewer
  than 30 records per class gets counts only (R-223,
  `specs/negative_control_protocol_v2.md` §6).
- **`recon` panels.** The reporting rules of eligibility manifest v6: MCC with AUROC
  beside it, comparison with `orig-common-v1` only on shared positives, the weak-contrast
  datasets apart, and the per-dataset limitations (R-212, R-213).
- **Rule (ii) sensitivity.** Test metrics recomputed without the test records that have a
  neighbour in another cluster's test partition (R-182, F-209).
- **251-nt windows.** The transcript-fraction and GC/CpG references and the genic and
  non-genic positive split of `specs/eukaryotic_annotation_covariates.md` (R-225).

### Order of execution

Pilot P runs first (R-226), as a declared deviation from the list below: it needs only
the reference configuration and training rows, so it depends on none of E0 to E2.

1. E0 decision, E1 contract and run, and the G1 local execution contracts. None of them
   waits for the search.
2. E2: materialization, screening v1 (13 datasets) and screening v2 (23 iPro-MP
   datasets, M-11), the analysis by axis over all 36, and the owner approval of the frozen
   space. Screening v2 is drafted as `configs/capsprom_g3_screening_v2.yaml` (R-233) and
   pins training contract v2 (DEP-1); both approved in design (R-235).
3. Done for pilot P: variant code with shape, gradient, and resume tests (R-227). Next:
   the pilot outcome under its promotion rule.
4. The G3 contract (approved in design, R-281) and the local search driver (R-282), then E3 searches, locks,
   and final fits.
5. E4, E5, E8, and the promoted arms of E9 and E10, all after the locks and before any
   test gate opens for them.
6. E6 and E7: DEP-2 and DEP-3 are delivered and M-8 is decided (R-232); they wait for
   the E3 locks and the pretraining contract.
7. Test evaluation of the predeclared contrasts, then E11 and E12.
8. E13 and E14 as later stages.

### Modeling pilot P (approved, completed)

- **State.** Approved as written (M-15, R-226). Contract
  `configs/modeling_pilot_p_v1.yaml` (`8baf02fc…`) and release
  `configs/modeling_pilot_p_release_v1.yaml`, which opens only the training gate
  (R-227, R-228). Started on bioserver03 on 2026-11-17 at 11:49 UTC from commit
  `86b640d`, with 63 units and 315 fold jobs on train-only copies (R-229). Only
  `plan_state.json` came back hash-matched; all 315 jobs completed. Outcome (R-239,
  F-213): **A4 promoted** to E10, with A6 as its information control; A1, A2, A3, and
  A5 not promoted, so E9 has no promoted arm.
- **Purpose.** Decide which variants of Part 2 are worth the cost of the full matrix,
  before the matrix grows. It selects nothing for the primary contrasts.
- **Data.** The three datasets of the final-fit pilot, chosen there by size and fold
  balance only (R-176): CDBProm *C. pneumoniae* (646 training rows), CNNProm *E. coli*
  (3,071), iPro-MP 15 *P. putida* (16,477). Training rows only, the inherited inner
  folds, no test row read or sent.
- **Arms.** A0 to A6, all on the reference configuration, because no lock exists yet.
- **Replication.** Seeds 42 to 44, five folds: 7 × 3 × 3 × 5 = 315 fits.
- **Score.** Each fold contributes its validation MCC at its best epoch under the
  reference epoch rule (ceiling 50, patience 15); the five folds are averaged; for each
  arm and dataset the score is the median over seeds of the paired difference against A0
  (against A6 for the information reading of A4, against A4 for A5). A difference equal
  to δ within 1e-12 counts as reaching it (R-226, R-227). Parameter count, token count,
  and training time are reported per arm.
- **Promotion rule, fixed before execution.** An arm is promoted to E9 or E10 if its
  paired difference is at least +0.01 MCC in two of the three datasets and not below
  −0.01 in the third. A1 is promoted only as a control beside A2. A4 is promoted only if
  it also beats A6 by the same rule. Arms that fail are reported as exploratory nulls
  and are not expanded. The margin mirrors δ = 0.01 of the final-fit pilot (R-174).
- **Limits.** Three datasets and three seeds cannot detect small effects, and the
  reference configuration is not the lock; a null in the pilot is not evidence of a null
  at the lock. The pilot folds are reused by the later search, so the pilot is
  exploratory and its scores are never reported as performance.

### Modeling pilot Q (design approved, execution blocked)

- **State.** Design approved by the owner on 2026-11-30 (R-332). Draft contract
  `configs/modeling_pilot_q_v1.yaml`, every gate closed. Runner `capsprom.modeling_pilot_q`
  (R-333): each fold job is a G3 trial fit with the arm's model; no release yet. It waits for
  the end of the E15 stage-1 screening on the GPU.
- **Why a pilot.** Efficient-CapsNet changes the primary capsules, the routing, and the squash,
  so it is not one named component and cannot enter as a single ablation at the lock. A candidate
  variant is reached only through a pilot (Part 3, "Ablation against candidate variant").
- **Anchor.** Unlike pilot P, the arms sit at each dataset's G3 lock, not at the reference
  configuration, which removes the main limitation of P.
- **Data, replication, score, promotion.** As pilot P: its three datasets under their training
  contract v2 identities, seeds 42 to 44, five inner folds, the G3 training rules, the mean over
  folds of the best validation MCC, and the promotion rule with δ = 0.01 against Q0. Q3m against
  Q3 and Q3 against Q1 and Q2 are readings only. Six arms: 270 fits.
- **After the pilot.** A promoted arm enters an ablation at the lock on all 36 datasets (the E8
  form, outside both Holm families). A candidate-variant study needs a separate owner decision.

### Modeling pilot S (design approved, execution blocked)

- **State.** Design approved by the owner on 2026-12-01 (R-398), after the R-397 diagnostic of
  pilot Q v2. Draft contract `configs/modeling_pilot_s_v1.yaml`, every gate closed. Runner
  `capsprom.modeling_pilot_q` with that config; no release yet.
- **Data, replication, score, promotion.** As pilot Q v2: the three pilot-P datasets (owner
  choice, R-398), seeds 42 to 44, five inner folds, the G3 training rules, and the promotion rule
  with δ = 0.01 against Q0. Three arms: 135 fits.
- **Anchor reuse.** Q0 is not rerun. `with_anchor` reads the 45 Q0 fold jobs of the pilot Q v2
  plan (`85a1e788…`) and checks datasets, locks, training files, seeds, and folds. The S arms run
  on homegpu01 in the Q0 environment, and the release records that the `capsprom_basic` and
  `ReconFit` code path is unchanged since the pilot Q v2 snapshot.
- **Limits.** The corrections were chosen after reading pilot Q v2 on the same datasets (inner
  folds only), so a promotion here is weaker evidence than one in pilot Q; it is confirmed only
  by the 36-dataset ablation at the lock.
- **v1 paused, v2 drafted.** v1 ran 20 of 135 fold jobs and was paused by the owner (R-401).
  v2 (`configs/modeling_pilot_s_v2.yaml`, R-402) keeps datasets, seeds, folds, anchor, training
  rules, and the promotion rule, and replaces the arms by S1g and S2g: 90 fits. Its design also
  follows a reading of 20 v1 jobs, which weakens a promotion further; the v1 jobs are reported
  descriptively and never pooled with v2.
- **v3 drafted.** v3 (`configs/modeling_pilot_s_v3.yaml`, R-412) keeps datasets, seeds, folds,
  anchor, training rules, and the promotion rule, and runs one arm, S2c: 45 fits. S2c - S2g and
  S2c - Q3 are read descriptively from the v2 and pilot Q v2 plans. Its design follows the
  reading of pilot S v2 and its checkpoints, which weakens a promotion further.

### Modeling pilot R (design approved, execution blocked)

- **State.** Design approved by the owner on 2026-11-30 (R-340). Contract
  `configs/modeling_pilot_r_v1.yaml`; training and test gates closed. Runner
  `capsprom.modeling_pilot_r` with `scripts/run_modeling_pilot_r.py` (`prepare`, `run`,
  `decide`, `diagnose`; R-341) on the pilot Q machinery; no release yet. It runs after pilot Q
  and the E15 screening, never sharing the GPU.
- **Question.** Does sharing weights between the two strands help CapsProm at the G3 lock, beyond
  what showing the model both orientations of each training row gives?
- **Arms.** R0, the lock (anchor); R1, the lock with RC augmentation of training rows (data
  control); R2, `capsprom_rc` at the lock's widths (the variant); R3, R2 with doubled stem
  filters (capacity control); R4, `capsprom_rc_invariant` (strand-signal diagnostic, never
  promoted). Architecture in Part 2, "Reverse-complement equivariant arms".
- **Data, replication, score, promotion.** As pilot Q: the three pilot-P datasets under their
  training contract v2 identities, seeds 42 to 44, five inner folds, the G3 training rules, the
  mean over folds of the best validation MCC, and the pilot P rule with δ = 0.01. R2 and R3 are
  compared with R0; R1 against R0, R2 against R1, R3 against R2, and R4 against R2 are readings
  only. Five arms: 225 fits. The owner kept the P rule (R-340): a smaller arm that is only not
  worse than R0 by more than δ is reported, not promoted.
- **Diagnostic.** For R0 and R2, the score of each validation row against that of its RC, from
  the best checkpoint of each fold (validation folds of `train(D)` only); reported by class.
- **After the pilot.** As pilot Q: a promoted arm enters an ablation at the lock on all 36
  datasets; a candidate-variant study needs a separate owner decision.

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
| M-1 | CNNProm `orig-pub` replay | **Decided (R-343):** one for the two prokaryotic Table 2 datasets, labeled not comparable with common-protocol results, run after the G1 and G3 test evaluations; contract approved (R-353) |
| M-2 | Fine-tuned DNA-BERT, iPro-MP, EDEN | **Proposal drafted (R-574), decision proposal drafted (R-804, section 9a), not decided:** `specs/external_baselines_proposal.md` keeps iPro-MP retrained and fine-tuned DNABERT-2, adds DeePromoter, drops EDEN and the separate DNA_bert_6 classifier, as a descriptive group G4 in E14 |
| M-3 | Vocabulary | **Decided (R-329):** "multi-branch" in text; `multi_head` only as the existing configuration key; "multi-head" is kept only for attention |
| M-4 | Rank of the physicochemical tables and subsets | **Decided (R-226), computed (F-212):** all 38 properties; rank 12, so A3 is a real constraint |
| M-5 | Auxiliary output heads | None |
| M-6 | G0 grid | **Decided (R-345):** the grid of Part 3 with features fixed; standardized logistic regression; the pilot's fixed values with 8 XGBoost threads; per-family lock within 0.005 MCC, cheapest first; best member by inner MCC; cost as fits plus descriptive time; prokaryotic and eukaryotic domains under separate gates; bioserver04. Contract `configs/g0_local_grid_v1.yaml`, approved in R-350; v1 grid complete (R-364, F-224); **v2 (R-367, approved R-368):** C extended to {0.0001, …, 10}, logistic regression locked at the highest inner MCC, XGBoost lock from v1, v2 primary; v2 grid complete (R-374, F-225); v2 final fits complete (R-377, R-380, R-385); the v1 final-fit release (R-365) is superseded and never run |
| M-7 | G2a matching (D3 of the selection protocol) | **Decided (R-263, R-264):** stem and primary convolution kept, dense head matched within 5%, dense 128 as sensitivity, overfitting diagnostic; in `configs/cnn_global_recon_study_v1.yaml`. Decide before any G3 test result; the anchor is the local lock (R-180) |
| M-8 | R-163 points 2b and 3 | **Decided (R-232):** pretraining on pool folds 1 to 4 with best-MCC checkpoint on fold 0, no refit, ceiling 20, patience 5; fine-tuning of every layer at the lock's learning rate under rule A on D. The zero-shot C sensitivity lapses |
| M-9 | Between-studies scenario | Inference only, descriptive (E12) |
| M-10 | Variant implementation | **Decided (R-226), implemented (R-227):** a separately named model per variant in `capsprom_variants.py`; `CapsProm` and its contracts unchanged |
| M-11 | G3 search scope under protocol v6 | **Decided (R-232):** all 36 datasets get a K = 50 study (about 133 h before pruning); before the space is frozen, a screening v2 runs the same 64 configurations on fold 0 of the 23 iPro-MP datasets (about 31 h), and rule A of M-17 reads all 36 |
| M-12 | Reference-configuration arm in the campaign | Keep it as a descriptive arm (E5), since the earlier v4 campaign used other partitions |
| M-13 | 251-nt CapsProm reference | A new versioned model contract when the eukaryotic builds exist |
| M-14 | SparseCapsProm and A-CapsProm | A spec each before any code |
| M-15 | Pilot P | **Decided (R-226), authorized (R-228), running (R-229):** arms, datasets, seeds, δ, and the promotion rule as written; host bioserver03 |
| M-16 | Where the Holm families end | **Decided (R-379):** three families at α = 0.05: primary E3 and E6; secondary E4, E5 (G3 against the best G0 member), and E7; E15-1 to E15-3. Outside every family, read with the R-183 robustness criterion and no p-value: E8 to E10, including a promoted candidate variant against G3; the G3-against-reference part of E5; sensitivities and descriptive experiments |
| M-17 | Parsimony preference for G3 | **Decided (R-205):** rules A and B of Part 3 with δ = 0.01; no parameter cap |
| M-18 | Global configuration on `recon` | **Decided in outline (R-207):** one CapsProm configuration searched on all datasets with an equal-weight objective, one model per dataset, against `cnnprom_usual`, `recon` only. Points M-18a to M-18f decided in the session of 2026-11-23 and approved in `configs/capsprom_global_recon_study_v1.yaml` (R-261, R-262): cluster-then-dataset weights over the 30 primary datasets, raw weighted mean, local pruning rule with all-dataset rungs, its own screening on `recon`, K = 50, secondary with its own Holm family of three contrasts, `recon` only in this setting. The stage-3 contracts of E15 and E16 carry the epoch-floor sensitivity of E3 with the same rule, on both sides of every contrast (R-327) |
| M-19 | Optimized global CNN on `recon` | **Decided in outline (R-207):** a searched CNN (the lapsed G2b) under the M-18 protocol with equal budget, started from `cnnprom_usual`, the Table 2 architectures, and the matched CNN of the reference configuration (M-19a, decided). Points M-19b to M-19e approved in `configs/cnn_global_recon_study_v1.yaml` (R-263, R-264): a 12-dimension CNN space screened on `recon` like E15, starting trials kept by extending the frozen ranges, rules A and B of M-17, `recon` only |
| M-20 | Scaled vote sum (F1) in capsule models | **Decided (R-603, R-638):** F1 and twice the selected learning rate in every CapsProm model with a dynamic-routing vote sum; the reference configuration runs without F1 (primary) and with F1 (descriptive); the degenerate-fit rate (best validation MCC below 0.05) is reported; E8 is the routing check under F1; G2a inherits the doubled rate (R-730) (Part 3) |

## Documents that lag behind the log

These approved documents still describe a state that later log entries changed. They are
listed so that this document is not read as contradicting them; each update belongs to
its own versioned change.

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

R-205 records this draft and the M-17 decision; R-207 records M-18, M-19, and M-19a;
R-226 to R-229 record M-4, M-10, M-15, and pilot P; R-230 records the state update of
2026-11-17; R-232 records M-8 and M-11. Later decisions on the remaining M items each get their own entry.

## What this document does not authorize

No materialization, screening, search, training, final fit, transfer, or test
evaluation, and no change to any dataset, partition, contract, or gate. Each step needs
its own versioned contract and a separate owner authorization.
