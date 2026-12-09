# Glossary of Project Codes

Internal codes stay as stable identifiers: they appear in versioned contracts, state paths,
hashes, and MLflow runs, so they are never renamed. This file gives each one a readable name.
Definitions live in the cited spec; this page only translates. Thesis wording follows [nomenclature.md](nomenclature.md).

**Usage rule.** In chat, reports, and notes, write the readable name first and the code in
parentheses on first mention, e.g. "the stem normalization pilot (N0, F1)". The thesis uses
readable names only; codes appear only in its traceability appendix.

## Model groups (`specs/modeling_methodology.md`)

| Code | Readable name | Meaning |
| --- | --- | --- |
| G0 | Classical baselines | Logistic regression and XGBoost on k-mer and GC features, grid-tuned per dataset |
| G1 | CNNProm | CNNProm architecture as published, reimplemented and not tuned |
| G2a | Parameter-matched CNN | A CNN derived from the CapsProm lock with the same stem and parameter count (rule D3) |
| G2b | Tuned CNN | A CNN in the CNNProm family searched under the same budget; revived as the global CNN of E16 (M-19) |
| G3 | Tuned CapsProm | CapsProm searched per dataset over the frozen space |
| G4 | External baselines (decided, M-2, R-805) | iPro-MP retrained (`ipro_mp_retrained`), fine-tuned DNABERT-2 (`dnabert2_ft`), and DeePromoter (`deepromoter`) under the common protocol, descriptive in E14 (`specs/external_baselines_proposal.md`) |
| lock | Selected configuration | The configuration a search locks for a dataset |

## Experiments (`specs/modeling_methodology.md`, experiment matrix)

Thesis numbering (Table `tab:protocol-experiments`, chapter 7): E1 → Experiment 1, E3 with E2 → 2, E4 → 3, E5 → 4, E8 → 5, E9 → 6, E10 → 7, E11 → 8, E6 → 9, E7 → 10, E15 with E16 → 11, E12 → 12, E13 → 13, E14 → 14. E0 and the pilots are preliminary studies without a number.

| Code | Readable name | Question |
| --- | --- | --- |
| E0 | E. coli pilot replication | Does the pipeline reproduce pilot hypotheses H1 to H4? |
| E1 | Classical baselines | What does the cheap classical floor reach, and at what cost? |
| E2 | CapsProm screening | Which CapsProm axes matter, and in which ranges? |
| E3 | CapsProm versus CNNProm, local (primary) | Does tuned CapsProm beat published CNNProm per dataset? |
| E4 | Capsules beyond the stem | Does tuned CapsProm beat the matched CNN? |
| E5 | Search gain and floor gain | What does the search buy over the reference, and over the classical floor? |
| E6 | Cross-organism transfer (primary) | Does data from other organisms help beyond the target's own? |
| E7 | Leave-one-cluster-out evaluation | Does a pretrained model hold on an unseen cluster? |
| E8 | Routing ablation | Is routing by agreement doing work (dynamic against uniform)? |
| E9 | Token representation | Does a learned or physicochemical representation help? |
| E10 | Second input and fusion | Does a second input help, and does the fusion point matter? |
| E11 | Substitution sensitivity | Where does each model look along the window? |
| E12 | Cross-study scoring | Does a model trained on one study hold on another of the same organism? |
| E13 | 251-nt eukaryotic windows | Do the conclusions hold at 251 nt? |
| E14 | Contextual and later models | How do DNA-BERT and later capsule variants compare? |
| E15 | Global CapsProm | Does one CapsProm configuration serve every organism (`recon`)? |
| E16 | Global CNN | What does a searched CNN reach on every organism under the same budget? |

## Pilots

| Code | Readable name | Spec |
| --- | --- | --- |
| Pilot P | Representation and fusion pilot (arms A0 to A6) | `specs/modeling_methodology.md` |
| Pilot Q | Efficient-CapsNet routing pilot (arms Q0 to Q4, Q3m) | `specs/modeling_methodology.md` |
| Pilot R | Reverse-complement equivariance pilot | `specs/modeling_methodology.md` |
| Pilot S | Corrected Efficient-CapsNet routing pilot (S1 mean-scaled sum, S2 attention pooling, S2L; v2: S1g, S2g with a learned gain; v3: S2c with a cosine logit and learned temperature) | `specs/modeling_methodology.md` |
| Efficient CapsProm dimension study (run) | The Efficient CapsProm local study's search of S2g (T0) with `d_in` searched from 4 to 16 and `d_out` added as an axis in {4, 8, 16, 32}; rule-B lock, compared later with the Efficient study lock (R-629, approved R-642); run on bioserver03, locks in R-693 | `configs/efficient_capsprom_dimension_study_v1.yaml` |
| Efficient CapsProm dimension readout (run) | Refit with seeds 42 to 44 of the dimension study lock (arm D) and the Efficient study lock (arm E) on bioserver03, paired by dataset and seed; parsimony reading and screen summary, degenerate-fit rates per arm and per (d_in, d_out) cell; no promotion (R-648, approved R-649); readout: screen summary positive, D keeps validation MCC in all three datasets with 36 to 64 % fewer parameters, no degenerate fit (R-752) | `configs/efficient_capsprom_dimension_readout_v1.yaml` |
| Efficient CapsProm local study | TPE search of the S2g Efficient CapsProm on the three pilot-P datasets, and its readout: arm E (the Efficient lock) against Q0 (the G3 lock). Thesis term for the model: attention-pooling CapsProm (`docs/nomenclature.md`, owner decision 2026-12-08) | `specs/efficient_capsprom_local_study_proposal.md` |
| Residual stem feasibility pilot | Residual stem blocks B = 0, 1, 2 on s20 and s47, plus two learning-rate arms (`-lr0.5`, `-lr2`), on the recon pilot trio | `configs/capsprom_global_recon_residual_pilot_v1.yaml` |
| Residual block pilot (residual pilot v2, contract approved, R-624) | Block variants: `post_add` (current block), `identity_start` (zero-start block), `bottleneck` (F/4 bottleneck, zero start), `dilated` (zero-start block with dilation 1 then 2), `bn_branch` (batch normalization in the branch, zero-scale start); split by R-467, `bn_branch` added by R-486; B = 0 and each variant at B = 1 and 2 on s20 and s47 at twice the E15 rate with F1, recon pilot trio, 11 arms per base, 198 fits (R-575) | `specs/residual_stem_block_v2_proposal.md`, `configs/capsprom_global_recon_residual_pilot_v2.yaml` |
| bn_branch rate pilot (residual pilot v3, completed: b0 stays, residual stem axis closed, R-819) | `bn_branch` at B = 1 and 2 on s20 and s47 at the E15 rate (not twice it), with F1 and F3, on the recon pilot trio, fold 0, seeds 42 to 44: 36 new fits on homegpu01, paired with reused anchors (b0 at the E15 rate from the dropout pilot; b0 and `bn_branch` at twice the rate from residual pilot v2); eligible under the v2 rule against b0 at twice the rate, then the owner decides; if not, b0 stays and the residual stem axis closes | `specs/bn_branch_rate_pilot_proposal.md`, `configs/capsprom_global_recon_residual_pilot_v3.yaml` |
| Primary-scale pilot (run, R-754; decision R-756) | Batch normalization of the primary convolution output before the squash (`primary_normalization: batch`), so the primary pre-squash norm stays near sqrt(d_in) whatever the stem scale; arms b0, b0-pn and B = 2 of `bn_branch`, `identity_start` and `bottleneck` with the lever, plus `identity_start` B = 2 without it and its F3 twin (patience floor, R-713), on s20 and s47, recon pilot trio, seeds 42 to 44, 126 fits, run on homegpu01 (release v2). Result: the lever is not admissible (median paired difference -0.137 against b0), b0 stays; F3 is adopted for later residual-block contracts | `specs/primary_capsule_scale_proposal.md`, `configs/capsprom_primary_scale_pilot_v1.yaml` |
| F3 counterfactual (design approved, R-749) | The 16 collapsed fits of the residual block pilot v2 resumed from their latest checkpoints on homegpu01 with the F3 patience floor (τ = 0.05) up to epoch 50, after a from-scratch equivalence check on the shortest one; reads how many escape MCC 0 | `configs/capsprom_f3_counterfactual_v1.yaml`, `specs/capsule_collapse_investigation_proposal.md` |
| Early collapse predictor (proposal, R-781) | A predictor, from the per-epoch history up to epoch 3 (best MCC, class-capsule lengths and their gap, correct-minus-incorrect margin, majority-prediction share, training-loss fall), of whether a CapsProm fit will collapse (best validation MCC below 0.05); developed on returned histories, held out on the dynamic-routing capsule dimension pilot; a diagnostic first, a restart rule only by its own contract | `specs/early_collapse_predictor_proposal.md` |
| Frozen-encoder capsule head ablation (contract approved, R-808) | A frozen DNABERT-6 encoder (owner's choice, 2026-12-07) read by three heads trained on its cached 76 × 768 per-token embeddings: a linear probe (`linear_probe`), a convolutional head with a 1,024-unit hidden layer (`cnn_head`), and the original CapsProm without its stem and decoder (`capsule_head`), the two within 1 % in parameters; recon pilot trio, fold 0, seeds 42 to 44, 27 fits on homegpu01; asks whether capsules add anything over a convolutional head on a fixed pretrained representation; tier B under M-2 (R-805) | `specs/pretrained_encoder_capsule_head_proposal.md`, `configs/frozen_encoder_capsule_head_pilot_v1.yaml` |
| Weight decay pilot (read out: Adam stays, R-497) | Adam against AdamW with weight decay 1e-4, 1e-3, 1e-2 on s20 and s47 (B = 0), recon pilot trio | `configs/capsprom_weight_decay_pilot_v1.yaml` |
| Strong weight decay pilot (v2, read out: Adam stays, R-527) | Adam against AdamW with weight decay 0.03, 0.1, 0.3 on s20 and s47 (B = 0), recon pilot trio, on homegpu01 (R-516, R-518) | `configs/capsprom_weight_decay_pilot_v2.yaml` |
| Dropout pilot (contract approved) | No dropout against channel dropout (`Dropout2d`) on the stem output at 0.1, 0.2, 0.3 on s20 and s47 (B = 0), recon pilot trio, on homegpu01 (R-522, R-525) | `configs/capsprom_dropout_pilot_v1.yaml` |
| One-cycle pilot (contract drafted) | `fixed-50`, `onecycle-50` (all 50 epochs) and `fixed-es` (current protocol) on s20 and s47 (B = 0), recon pilot trio | `configs/capsprom_onecycle_pilot_v1.yaml` |
| Oriented RC capsule pilot (pilot U, run) | U0 lock, U1 RC-equivariant oriented head (R2), U2 signed tied head with an oriented bias per class (one strand-breaking vector), U3 U2 with the bias fixed at 0; all with F1 at twice the lock rate (R-531, R-535, R-545, R-553); readout: U2 not kept, U1 stays the RC candidate (R-565) | `specs/oriented_rc_capsule_proposal.md`; `configs/modeling_pilot_u_v1.yaml` |
| Strand-swapped label augmentation (pilot V, read out: not a candidate) | V0 lock, V1 lock trained also on the RC of positives labeled as negatives for the given strand, V2 V1 on the RC-equivariant oriented head, V3 that head without augmentation; evaluation unchanged (R-530, R-543, R-656, R-658, R-660, R-688) | `specs/strand_label_augmentation_proposal.md`; `configs/modeling_pilot_v_v1.yaml` |
| SparseCapsProm pilot (pilot T, run) | Sparse pooling and shared votes on S2g at the G3 lock, at twice the lock's learning rate: T0 anchor (S2g, rerun), T1 entmax-1.5 pooling, T2 shared votes, T3 SparseCapsProm (both), T5 shared votes with a rank-2 positional correction, T4 T3 with the same correction; pilot P trio, seeds 42 to 44, 270 fits on bioserver03 (R-483, R-594); readout: T3 kept as a candidate (R-609) | `specs/sparse_capsprom_proposal.md`, `configs/modeling_pilot_t_v1.yaml` |
| Motif-capsule pilot (SparseCapsProm option D, run) | Exploratory prototype with a layer of motif capsules between the primary and the class capsules, on the synthetic spacing benchmark where only the spacing between two hexamers separates the classes; eight arms cross the motif layer, softmax or sparsemax pooling, and a position coordinate (R-483, R-608); thesis Figure in chapter 6 | `src/capsprom/models/motif_caps.py`, `scripts/run_motif_spacing_benchmark.py` |
| Motif-capsule class-layer comparison (fair comparison, `fair.py`) | The design drawn in the thesis figure of the motif-capsule pilot: a dilated motif layer (`window=9`, `dilation=4`, 38 bp) under eight arms, namely max + linear (R-621), max-pose routing (R-654) and learned-query pooling (C10, R-644), each with the squash or the exponential squash (`nonlinearity: exp`, `exp_squash`), pooling + shortcut (`gain_init=0`, exponential squash), and the CNN control (R-617); 10 seeds, 60 epochs (R-703) | `src/capsprom/models/motif_caps.py` |
| Motif-capsule follow-up tests (order task and shortcut switch-off, `next.py`) | Two exploratory tests on the dilated motif layer of the class-layer comparison: a long-range order task (161 nt, TTGACA and TATAAT 40 to 60 nt apart, label by their order) that a position-blind class layer cannot solve, under eight arms including position-augmented max + linear, max-pose routing and shortcut arms; and the max-length shortcut removed after epoch 5, 10 or 20 (R-806) | `outputs/motif_spacing_benchmark_v1/diagnosis/next/` (not committed) |
| Motif-capsule position tests (shifted order task, class layers without the position bias, frozen pretrained detectors; `shift.py`) | Three exploratory tests on the dilated motif layer of the class-layer comparison: the order task trained on one position range and validated on a shifted one; C10 and the built-in class layer without their per-position bias on the spacing task; motif detectors pretrained on motif identity and frozen under the order task (R-846) | `outputs/motif_spacing_benchmark_v1/diagnosis/shift/` (not committed) |
| Content-dependent pooling levers (L1 to L6, draft) | The parts of the SparseCapsProm pooling layer that keep its map fixed by position, each with options: L1 scale of the content term (cosine with temperature, scaled dot product, normalized votes), L2 query of the agreement (iterated, learned class query), L3 positional bias, L4 presence signal of the capsule norm, L5 gain and normalization under sparsity, L6 spacing between selected instances; screened first on a synthetic shift test, then on the pilot P trio (R-610 to R-616) | `specs/sparse_capsprom_proposal.md` section 9a |
| Content-pooling stage 1 (synthetic screen; arms R0 to R3, C1 to C13) | The synthetic screen of the content-dependent pooling levers: three conditions (fixed motif, shifted motif with decoys, two motifs), four references (R0 T0, R1 T3, R2 plain mean, R3 max-pooled CNN), and thirteen content arms (C1 to C13) on the E. coli lock; it reads localization on the planted motifs and shift consistency (R-618, R-619) | `configs/sparse_content_stage1_v1.yaml` |
| Further G3 levers (X1 to X6, proposal) | X1 seed ensemble and weight averaging, X2 shift augmentation, X3 exponential first-layer activation, X4 lock boundary check, X5 label-noise handling, X6 cross-organism pretraining (R-655) | `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` section 2.3 |
| Negative-condition pilot (NC, proposal) | The train-by-test matrix of negative conditions on the pilot R trio, plus CDBProm *S.* Typhimurium for the motif pair (owner decision 2026-12-07): training arms NC0 `source`, NC1 `genomic_gc_matched`, NC2 `dp_selfcomp`, NC3 the two together under `multi_negative`, with seven evaluation panels per arm; NC3 splits the batch 50/25/25, half the weight to the positives and the rest equally between the two negative families. The PU-weighted variant NC3p (candidate only) changes that split alone, giving the genomic family less weight than the source family because its controls carry positive-unlabeled uncertainty, and is read as the paired difference NC3 − NC3p; it needs a successor of the negative-control protocol (R-579, R-689). Drafted as arms X0 to X3, renamed because X1 to X6 are the further G3 levers | `specs/negative_condition_pilot_proposal.md` |
| Recon-panel reading (approved, R-856) | The literature-trained final models (G3 refit v3, G1, G0; G2a later) scored on the `recon` test panels: the same positives against genomic GC-matched controls; the drop from the `orig-common-v1` panel is read descriptively per cluster, MCC beside AUROC, no p-value (`configs/recon_panel_reading_v1.yaml`, `capsprom.recon_test`) |
| Seed-ensemble readout (lever X1, contract drafted) | Mean positive score of the ten run seeds' G3 refit v2 fold checkpoints on each inner fold's validation rows, against the single seeds; k-ensembles of 2, 3, 5 and 10 seeds; inference only (R-659) | `configs/g3_seed_ensemble_readout_v1.yaml` |
| Label-noise pilot (pilot Z, lever X5) | Noise-robust training losses at the G3 locks on four noisy and three clean iPro-MP sets: Z0 anchor (G3 refit v2), Z1 label smoothing of the margin loss, Z2 small-loss trimming, Z3 PU-style weight on intergenic negatives (R-675, R-684) | `specs/label_noise_pilot_proposal.md`, `configs/modeling_pilot_z_v1.yaml` |
| Consolidation pilot (pilot K) | One change at a time on the G3 lock under the G3 refit v3 training, on the shared trio: K0 anchor (G3 refit v3 inner folds), K1 3-mer and GC second input, K2 its permuted-vector control, K3 shift augmentation, K4 exponential first-layer activation; the kernel arm K5 was dropped (R-782, R-784); contract drafted (R-825) | `specs/consolidation_pilot_proposal.md`, `configs/modeling_pilot_k_v1.yaml` |
| Primary-kernel pilot (pilot J, proposal) | The G3 lock with primary kernel 5, one step below the frozen space, on the six datasets whose lock sits at 7 with the strongest small-kernel lean: J0 anchor (G3 refit v3 inner folds), J1 primary kernel 5 (R-784, R-785) | `specs/primary_kernel_pilot_proposal.md` |
| Promoter-grammar capsule network (PGCaps, proposal) | Motif capsules whose pose predicts the TSS position, a pose-agreement layer that turns motif spacing into agreement, and a content-dependent class head; ablation arms PG0 (motif capsules, max + linear) to PG4 (with the context branch) (R-655), and the scalar-presence variant PG2p (R-662); synthetic-stage contract `configs/pgcaps_synthetic_stage_v1.yaml` (approved, R-667; neither arm passed, R-690); v2 `configs/pgcaps_synthetic_stage_v2.yaml` (approved, R-705) with arms PG2v2 and PG2pv2, PG2 and PG2p with the agreement-layer corrections C1 to C3 (probe at chance, R-709); v3 `configs/pgcaps_synthetic_stage_v3.yaml` (approved, R-717) with arms PG2v3 and PG2pv3, adding a scale normalisation of the promoter vote sum (C4, amended R-715), and the arm PG2v3m without the C10 head (probe P1 failed, R-719); v4 `configs/pgcaps_synthetic_stage_v4.yaml` (approved, R-725) with arms PG2v4, PG2pv4 and PG2v4m, adding a class-sum normalisation in C10 (C5) and pairwise agreement of motif types (C6) (the TSS is not identified by the class loss, R-742, R-750); v5 `configs/pgcaps_synthetic_stage_v5.yaml` (approved, R-757) with arms PG2v5, PG2pv5 and PG2v5m, adding a TSS term to the training loss (C7) (both tested arms passed, R-773); trio pilot `configs/pgcaps_trio_pilot_v1.yaml` (drafted R-775, approved R-791) against W0 | `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` |
| Content-pooling stage 2 (pilot on the trio; arms `{base}-o{d_out}`) | The project-data pilot of the content arms C8, C10, and C12 of stage 1 on the pilot P trio, against T3 and T0 with the plain mean (R2) as a reference, at class-capsule dimension 16 and, for T3 and the content arms, 8 and 32; it reads the MCC rule and the content threshold (shift consistency, row distance) (R-633) | `configs/sparse_content_stage2_v1.yaml` |
| Content-pooling stage 3 (SparseCapsProm search study, approved) | The local search study of SparseCapsProm (T3) after stage 2 kept no content arm: the T0 capsule-dimension search protocol (K = 50, rule B of M-17) with model T3, d_in 4 to 16 and d_out 16 or 32, on the pilot P trio; the T0 search lock is the comparator (R-694, R-695); searched, locks t48, t24, t22 (R-783); readout contract `configs/sparse_capsprom_search_readout_v1.yaml` drafted (R-793) | `configs/sparse_capsprom_search_study_v1.yaml` |
| SparseCapsProm 36-dataset search (approved) | The stage 3 search protocol of T3 run on every dataset of training contract v2, one K = 50 study each; the later readout compares each T3 lock with the G3 refit v3 lock (R-828, R-831, R-832) | `configs/sparse_capsprom_local_study_v1.yaml` |
| Capsule pruning and orthogonal votes pilot (pilot W, OrthCaps; contract approved) | 2 x 2 factorial at the G3 lock plus a fifth arm: W0 anchor (lock under F1 at twice the lock rate), W1 primary-capsule pruning during training (OrthCaps pruned capsule layer, within type), W2 orthogonal (Householder) vote transforms, W3 both, W4 full OrthCaps head (W3 with entmax-1.5 attention pooling in place of dynamic routing); W2 to W4 with a learned class gain starting at 1 (R-560, R-566 to R-568) | `configs/modeling_pilot_w_v1.yaml` |
| Capsule symmetry-breaking pilot (SB0 to SB2, contract approved) | Under F1 at twice the lock rate (the G3 refit training): SB0 anchor, SB1 Xavier gain 2 on the vote transforms, SB2 a learned per-class bias on the coupled sum (start standard deviation 0.1); five sets that start late under the refit and two controls, seeds 62 to 71, 1,050 fits (R-576, R-578) | `configs/capsprom_symmetry_pilot_v1.yaml` |
| Capsule dimension pilot (pilot Y, run) | Full grid of the primary-capsule dimension `d_in` (4, 6, 8, 11, 16) by the class-capsule dimension `d_out` (4, 8, 16, 32) on the dense base T0 (S2g) and on SparseCapsProm (T3) of pilot T, at the G3 locks of the pilot P trio and twice the lock's learning rate; arms named `{base}-i{d_in}-o{d_out}`; the lock cell reuses the pilot T jobs; seeds 42 to 44, 1,710 new fits on bioserver03 (proposal section 4a, R-601); readout: the reduction holds for T0, not for T3 (R-626) | `specs/sparse_capsprom_proposal.md`, `configs/modeling_pilot_y_v1.yaml` |
| Dynamic-routing capsule dimension pilot | Grid of `d_in` (4, 6, 8, 11, 16) by `d_out` (4, 8, 16, 32) on CapsProm with dynamic routing at each dataset's G3 lock, with F1 and twice the lock rate (M-20), on the pilot P trio and three datasets never used in a pilot (CDBProm *S. coelicolor*, iPro-MP 19 *S. epidermidis*, iPro-MP 21 *T. kodakarensis*), plus a sub-grid on vote scaling (none, F1) and routing iterations (1, 3, 5) on the trio; squash, routing, vote and gradient instrumentation; descriptive, decides only whether a G3 dimension search is worth a contract; design approved, runner in `capsprom.dynamic_dimension_pilot`, execution blocked (R-699, R-729, R-746) | `configs/capsprom_dynamic_dimension_pilot_v1.yaml` |
| Stem normalization pilot | Arms R0 (lock as is), N0 (fixed-scale stem normalization), F1 (vote sum over the square root of the primary-capsule count), N0F1 (both), each also at twice the lock learning rate (`-lr2`, the stress setting); a fold collapses when its best validation MCC is below 0.05. Campaign `capsprom-stem-norm-pilot-v1`. Outcome: F1 adopted, N0 rejected (R-485) | `specs/capsule_stem_normalization_proposal.md`; `configs/capsprom_stem_norm_pilot_v1.yaml` |
| Epoch-rule comparison | Lower median (rule A) against the max of the five fold-best epochs, read leave one fold out on the inner validation curves; the max becomes primary only if it gains at least 0.01 MCC (R-471). Replaces the epoch-floor sensitivity, max(selected epoch, K) | `configs/epoch_rule_comparison_v1.yaml` |
| F1 to F5 | Candidate fixes for capsule collapse | `specs/capsule_collapse_investigation_proposal.md` |
| Eligible-scope EDA (`eda_eligible_scope_v1`) | Descriptive characterization of the 82 eligible identities (36 published and 36 reconstructed prokaryotic, 10 eukaryotic): positional signal, composition covariates with their raw AUROC, homology redundancy, and recurrent 3-mers, on training partitions; selects nothing; thesis Section 4.5 (R-862) | `specs/eda_feature_interpretability_v2.md` |

## Inputs (`specs/modeling_methodology.md`, representations)

| Code | Readable name |
| --- | --- |
| R1 | One-hot sequence |
| R2a, R2b | Learned token embedding (per base, per k-mer) |
| R3a | Dinucleotide physicochemical profile |
| R4a, R4b | k-mer frequencies; GC content and skew |

## Data identities

| Code | Readable name |
| --- | --- |
| `recon` | Reconstructed datasets with genomic GC-matched negatives (36 builds) |
| `orig-common-v1` | Published datasets, common scope |
| canonical-v3 | Legacy harmonized datasets (18 datasets); historical, not confirmatory |
| C, pool(C), E(C) | Organism cluster; the training pool outside it; its exclusion ledger |
| `klebisiella_pneumoniae` | CDBProm *Klebsiella pneumoniae* dataset; the identifier keeps the misspelling of the CDBProm release file names (`training_sequences.zip`; "File names keep upstream spellings", `manifests/provenance/source_acquisition_v1/canonical_manifest.json`) because hash-locked configurations and state paths use it. Readable text spells the organism correctly |

## Record prefixes

| Prefix | Meaning | Where |
| --- | --- | --- |
| R-nnn | Research log entry | `docs/provenance/research_log.md` |
| F-nnn | Finding | `docs/provenance/findings_register.md` |
| M-nn | Methodology decision | `specs/modeling_methodology.md` |
| DEP-n | Data dependency for modeling | `specs/modeling_methodology.md` |
| D3 | Matching rule for the matched CNN (parameter tolerance) | `specs/modeling_methodology.md` |
| H1 to H4 | E. coli pilot hypotheses | `specs/modeling_methodology.md` |
| vN in a file name | Contract version; a new version means a new contract and state path | `configs/` |
