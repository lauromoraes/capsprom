# Experiment Backlog

One row per pending experiment or proposal. This file organizes the work; the decisions
stay in `docs/provenance/research_log.md` and `docs/roadmap.md` ("Thesis Experiment
Status"), which govern where they differ. Thesis numbers follow chapter 7; codes follow
`docs/glossary.md`. "Owner" is the project owner; nothing runs without the owner's
explicit authorization of each contract and release.

Updated 2026-12-18 (through R-1068).

## In flight

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Substitution sensitivity, Exp 8 (E11), stage 1a | R-882, R-883, R-885, R-886, R-991, R-992 | Contract v2 approved; stage 1a (inner-fold calibration of R, run once at R=50, prefixes 10/20/50 read afterwards) complete 2026-12-16 11:58Z after a reboot and a resume, 1620 of 1620 jobs (R-974, R-976, R-986); the repetition rule chooses R = 10 and the largest absolute unperturbed difference is 2.6e-03 (R-991); stage 1b (test promoters, window 6 and ISM, final models of seeds 13, 29, 42) complete 2026-12-17 04:16Z, 324 of 324 jobs, no score difference above 1e-3, profiles returned, descriptive reading run (R-992, R-1017, R-1026) | None | Stage 2 (remaining seeds) not released; the text of Experiment 8 is in chapter 8 | Owner (reading and thesis text) |
| Relative binding in PGCaps (rel_pg, correction round rel2) | session "btw: Regra C6 e voto por tipo" | rel_pg: no arm passed; rel2 running on bioserver02, owned by that session | None | Readout and log entry by its session | That session; owner for any promotion |

## Ready for a contract or release

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| CNNProm published-protocol replay (M-1) | R-343, R-348, R-352, R-353 | Contract approved; to run after the G1 and G3 tests, which are done; not run | None | Draft the run release; label results not comparable with the common protocol | Owner |
| Second input and fusion at the locks, Exp 7 (E10) | R-239, R-839, R-1041, R-1042 | Pilots only (P promoted A4; K adopted no arm). Two descriptive contracts approved for the 36 locks, B1 (vector branch) and B2 (permuted control), without a decision-level fusion arm; execution gates closed; the driver cannot run them yet (final fits and test scoring have no vector path) | G3 refit v3 locks; driver code; the S1 screening release pins the driver file | Driver code and tests once the driver file is free, then the epoch, final-fit and test releases | Owner (each release) |
| Cross-study scoring, Exp 12 (E12) | R-160, M-9 | Overlap audit done; no inference contract | The E3 test (done) | Draft the inference contract (descriptive) | Owner |

## Waiting on an owner decision

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Capsule internals (XA1) and corrected attribution (XA2) | `specs/capsule_internals_and_attribution_proposal.md` (approved R-889), protocol v2 (R-891), R-892 | Design and contracts approved (R-894; `configs/capsule_internals_xa1_v1.yaml`, `configs/corrected_attribution_xa2_v1.yaml`), XA1 ran (R-922), and was recomputed without the silent-unit defect (R-923, R-937); use only the recomputed readout; XA2 calibration done, 32 steps (R-924). Independent of E11 except the 4.D readout, which reads the stage 1b aggregates | Fold and final checkpoints on bioserver03 (present) | XA1: reading closed (R-938). XA2: test maps v1 stopped by the score check (TF32 on the GPU); release v2 with a 5e-3 tolerance (R-942, TF32 confirmed in R-946) authorized on 2026-12-15 and run, 324 of 324 jobs (R-953); its agreement table (4.D) was read against E11 stage 1b on 2026-12-17 (R-1024): the two methods agree on where the models look and not on the direction of the effect | Owner |
| G2a at the locked learning rate (contract approved, R-901) | R-893 (side conversation "btw: Treinamento sem validação") | G2a inherits the G3 v3 rate doubling (0.0014); on chlamydophila the doubling explains most stalled folds (5/50 at base, 1/50 without doubling, same median MCC). The x2 came paired with the capsule-side vote scaling (F1), which the swap drops in G2a. Validation-only, one dataset; no contract | configs/capsprom_g2a_local_final_v2.yaml (approved, execution gates closed) | Shards and releases after E9 frees the GPU (~3 GPU h) | Owner |
| Coding-fraction reference (R40, done, R-921) | R-913; thesis review | Ch. 7 promises a coding-fraction reference and coding strata beside every model; ch. 8 has neither | configs/coding_reference_v1.yaml (approved) and its release v1 (authorized) | Readout sent to the thesis review (EDA) for ch. 7 to 9 | EDA |
| Leakage inflation study (level B) | `specs/leakage_inflation_study_proposal.md` | Owner 2026-12-08: level B only; decisions 3 and 4 open; no contract | None | Owner settles decisions 3 and 4, then a contract draft | Owner |
| Global CapsProm and global CNN, Exp 11 (E15, E16) | R-406, R-429, R-431, R-470, R-819 | Frozen spaces approved; study contracts v3 drafted; not run; large GPU cost | DEP-8 (delivered) | Owner decides whether this version runs them | Owner |
| External baselines G4 in Exp 14 (iPro-MP, DNABERT-2, DeePromoter) | M-2 (R-805), `specs/external_baselines_proposal.md` | Decided in design; no contract | None | Contract draft if the owner keeps G4 in this version | Owner |
| Negative-condition pilot (NC0 to NC3) | R-579, R-800, `specs/negative_condition_pilot_proposal.md` | Proposal, not approved | None | Owner approves or drops | Owner |
| Early collapse predictor | R-781, `specs/early_collapse_predictor_proposal.md` | Section 8 answered 2026-12-14; contract drafted (`configs/early_collapse_predictor_v1.yaml`), gates closed, no code | None | Owner approves the contract, then the script and its test | Owner |
| Consolidation proposal, decisions D2 and D4 | R-655, `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` | Open | None | Owner settles D2 and D4 | Owner |
| A-CapsProm, Exp 14 (M-14) | M-14 | No spec | None | A spec before any code, if kept | Owner |
| MotifCaps: exp_squash combined with the restart rule or with slower pretrained detectors | R-877, R-906 (MotifCaps/PGCaps session) | Synthetic shifted-order task; exp_squash alone learns in 8 of 10 seeds with 3 late losses (reference 3 of 10), restart and slow detectors 6 of 10 each. R-906: exp_squash with cosine learning-rate decay learns in 10 of 10 seeds with no late losses; shifted gap unchanged | Done for decay (R-906); restart and slow-detector combinations untested | Owner decides whether the session runs the remaining combinations | Owner |
| PGCaps: |Delta| bound with padding and training on every shift 0 to 41, normal squash | R-880, R-881 (MotifCaps/PGCaps session) | PGCaps v5 learns the TSS band as an absolute position (shifted MCC about 0); the dilation study passed no arm and keeps window 9 with dilation 4; exp_squash seems to hurt PGCaps. Proposed to the owner (2026-12-11, not approved): arms bound_pad, shift (released kernel, augmented training) and bound_pad_shift, 10 seeds each, plain squash, bound reference reused (R-880 seeds 0-4, sq seeds 5-9 of the decay job), bioserver02 after the decay job, about 4-5 h | PGCaps cosine decay (exp_decay, sq_decay, sq; 25 fits) running on bioserver02 since 19:55Z, ETA about 22:30Z | Owner decides on the combined test in that session | Owner |
| Normalized dilation towers for the motif layer | R-881 | Optional; the unnormalized towers diverged to NaN | None | Only if still of interest | Owner |

## Blocked or deferred

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Cross-organism transfer, Exp 9 (E6) | R-163, R-188, R-849 | Deferred out of this thesis version (R-849) | M-8 (decided), DEP-2, DEP-3 | None in this version | Owner |
| Leave-one-cluster-out, Exp 10 (E7) | R-163 | Waits for E6 | E6 | None in this version | Owner |
| 251-nt eukaryotic windows, Exp 13 (E13) | R-260 | Protocol approved; manifests, exclusion contract, control build, M-13 reference and screening missing | DEP-5 (data stream), M-13 | Data stream delivers the manifests and builds | Data session, then owner |
| SparseCapsProm 36-dataset search, Exp 14 | R-609, R-851, R-852 | Stopped by the owner after three datasets | GPU time | None unless the owner reopens it | Owner |
| Frozen-encoder capsule head, Exp 14 | R-845 | Read out; its CNN control did not train | None | A working control before any claim | Owner |
| E. coli pilot replication, test (E0) | R-099 | Inner folds and final fits done; test not run; historical | None | None unless the owner wants it | Owner |

## Done (for reference)

Positional-feature pilot (PF), stages 2 and 3. Stage 2 ran on bioserver04 on 2026-12-15 and was read out (R-990). Stage 3 widened the search grid to 32 configurations, because stage 2's chosen configuration sat on the grid boundary far more often for the positional arms than for PF0, and ran on bioserver04 on 2026-12-17, 46,080 of 46,080 fold fits (R-999, R-1005, R-1018, R-1039). The widening moved the choices and not the readings: all twelve contrasts keep their stage 2 verdict, six unchanged to four decimals, while 61.9 per cent of the XGBoost fold selections take a cell stage 2 did not offer. Under the predeclared cluster rule one-hot (PF1) helps in both conditions and both models, transfers best and closes most of the gap to the networks; sub-window 3-mers (PF2) stay below one-hot everywhere; PF0 added to one-hot (PF3) helps only logistic regression on `recon`. Descriptive and exploratory: it selects nothing, changed no feature family in use, and read no test partition. Any test stage needs a new contract and the owner's decision.

Class-capsule representation reading (XA3): contract approved (R-995), extraction authorized, run on bioserver03 and returned on 2026-12-16, 40 of 40 jobs, no score difference above 1e-3 (R-998); arrays under `outputs/remote_snapshots/class_capsule_representation_xa3_v1/test/`, ignored by git. The figure and its subsection were authorized into the thesis by the owner (R-1030), drawn under `specs/representation_projection_protocol.md`, whose version 1.1 corrects the reason the two arms are never compared by a silhouette (R-1002). Descriptive, selects nothing.

Token representation ablation, Exp 6 (E9: arms A1 to A3): inner reading R-950, the three test releases read out in R-960 and corrected in R-1040; the text of Experiment 6 is in chapter 8.

MotifCaps A1 stability (R-877), PGCaps v5 shift diagnosis (R-880) and motif-layer dilation study (R-881), all synthetic and exploratory; review in docs/motif_capsule_architecture_review.md.

Exp 1 (G0 test, R-847); Exp 2 (E3, R-855); Exp 3 (E4, R-859); Exp 4 confirmatory part
(R-855) and reference arm (R-878); Exp 5 routing ablation (R-871); negative-control
reading on the recon panels (R-856 to R-861).
