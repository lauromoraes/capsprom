# Experiment Backlog

One row per pending experiment or proposal. This file organizes the work; the decisions
stay in `docs/provenance/research_log.md` and `docs/roadmap.md` ("Thesis Experiment
Status"), which govern where they differ. Thesis numbers follow chapter 7; codes follow
`docs/glossary.md`. "Owner" is the project owner; nothing runs without the owner's
explicit authorization of each contract and release.

Updated 2026-12-11 (through R-878).

## In flight

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Token representation ablation, Exp 6 (E9: arms A1 to A3) | R-867, R-868, R-879 | Running on bioserver03 since 2026-12-11 11:26Z under v2 releases, A1 from zero, then A2 and A3 (about 16 to 18 h per arm). The homegpu01 run stopped when the host went down and is kept as a record only | None | Test release per arm when it finishes; descriptive readout against G3 refit v3; chapter 8, Exp 6 | Owner (test releases) |
| Motif-capsule prototype, pose-relative order head (A1 stability, dilation study) | R-877; registry `motif-dilation-study-a1-bioserver04` | Running on bioserver04, owned by the motif-capsule session | None | Readout by its session | That session; owner for any promotion |
| PGCaps dilation study | registry `pgcaps-dilation-study-bioserver02` | Running on bioserver02, owned by the PGCaps session | None | Readout by its session | That session; owner for any promotion |

## Ready for a contract or release

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Substitution sensitivity, Exp 8 (E11) | `specs/substitution_sensitivity_protocol.md`, `configs/substitution_sensitivity_v1.yaml` | Design locked, every gate closed | The final models of E3 and E4 (G3 refit v3, G2a), which exist | Draft the release that opens inner validation and test scoring for G3 v3 against G2a | Owner |
| CNNProm published-protocol replay (M-1) | R-343, R-348, R-352, R-353 | Contract approved; to run after the G1 and G3 tests, which are done; not run | None | Draft the run release; label results not comparable with the common protocol | Owner |
| Second input and fusion at the locks, Exp 7 (E10) | R-239, R-839 | Pilots only (P promoted A4; K adopted no arm); the ablation at the 36 locks has no contract | G3 refit v3 locks | Decide: draft a descriptive contract (M-16) like E9, or close Exp 7 as preliminary in this version | Owner |
| Cross-study scoring, Exp 12 (E12) | R-160, M-9 | Overlap audit done; no inference contract | The E3 test (done) | Draft the inference contract (descriptive) | Owner |

## Waiting on an owner decision

| Item (code) | Origin | State | Dependencies | Next step | Decides |
| --- | --- | --- | --- | --- | --- |
| Leakage inflation study (level B) | `specs/leakage_inflation_study_proposal.md` | Owner 2026-12-08: level B only; decisions 3 and 4 open; no contract | None | Owner settles decisions 3 and 4, then a contract draft | Owner |
| Global CapsProm and global CNN, Exp 11 (E15, E16) | R-406, R-429, R-431, R-470, R-819 | Frozen spaces approved; study contracts v3 drafted; not run; large GPU cost | DEP-8 (delivered) | Owner decides whether this version runs them | Owner |
| External baselines G4 in Exp 14 (iPro-MP, DNABERT-2, DeePromoter) | M-2 (R-805), `specs/external_baselines_proposal.md` | Decided in design; no contract | None | Contract draft if the owner keeps G4 in this version | Owner |
| Negative-condition pilot (NC0 to NC3) | R-579, R-800, `specs/negative_condition_pilot_proposal.md` | Proposal, not approved | None | Owner approves or drops | Owner |
| Early collapse predictor | R-781, `specs/early_collapse_predictor_proposal.md` | Proposal, no contract | None | Owner approves or drops | Owner |
| Consolidation proposal, decisions D2 and D4 | R-655, `specs/capsprom_consolidation_and_promoter_capsules_proposal.md` | Open | None | Owner settles D2 and D4 | Owner |
| A-CapsProm, Exp 14 (M-14) | M-14 | No spec | None | A spec before any code, if kept | Owner |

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

Exp 1 (G0 test, R-847); Exp 2 (E3, R-855); Exp 3 (E4, R-859); Exp 4 confirmatory part
(R-855) and reference arm (R-878); Exp 5 routing ablation (R-871); negative-control
reading on the recon panels (R-856 to R-861).
