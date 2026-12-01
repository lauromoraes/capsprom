# Experiments

The experiment matrix (E0 to E16, pilots P to S) is defined in `specs/modeling_methodology.md`; Holm families are fixed by M-16 (R-379): primary E3 and E6; secondary E4, E5 (G3 against the best G0 member), and E7; E15-1 to E15-3. Results live in the findings register.

## Ledger (2026-12-01)

| Experiment | State | Evidence | Next, each with owner authorization |
| --- | --- | --- | --- |
| E0 pilot hypotheses (E. coli) | Pilot inner folds and final fits complete | R-084 to R-099 | Pilot test gate |
| E1 cheap floor (G0) | v2 grid and final fits complete | `configs/g0_local_grid_v2.yaml`, R-374, R-385, F-224, F-225; snapshot `outputs/remote_snapshots/g0_local_grid_v2/` | Test scoring with G1 and G3 |
| E3 local G3 against G1 (primary) | Both groups trained; G3 test release drafted | G1 R-302; G3 R-304 to R-316; test releases R-324, R-330, R-331 | Authorize the test releases |
| E4 G3 against G2a | Waits for the G2a contract (rule D3 in the E16 contract) | M-7 | G2a contract and fits |
| E5 G3 against reference and best G0 | Inputs trained | E1, E3 | Test step |
| E6, E7 transfer and zero-shot | Exclusion ledger delivered; no pretraining | DEP-3 | Transfer contract after E3 locks |
| E8 uniform routing at the lock | Training release running | R-339, R-396 | Readout |
| E9, E10 representation and fusion | Wait for pilot P outcome and E3 locks | pilot P | — |
| E11 substitution sensitivity | Design only | `specs/substitution_sensitivity_protocol.md` | After E3, E4 |
| E12 cross-study scoring | Open (M-9) | — | — |
| E13 251-nt | Protocol approved; inputs not built | DEP-5 | Eukaryotic builds |
| E15 global CapsProm on `recon` | Screenings read; frozen space and study contract v2; residual stem screening authorized | R-261 to R-428 | Launch and read the residual stem screening, then the search |
| E16 global CNN on `recon` | Stage-1 screening running | R-263, R-373, R-407 | Readout (R-382 script) |
| Pilot Q (Efficient-CapsNet routing) | v2 complete and decided | R-357 to R-397 | — |
| Pilot R (RC-equivariant CapsProm) | Running | R-338 to R-381 | Readout |
| Pilot S (corrected routing) | v1 paused; v2, v3 complete and decided | R-398 to R-418 | — |
| Efficient CapsProm local search | Running on homegpu01 | R-421 to R-425 | Readout |

## Legacy (canonical-v3, 18 datasets)

Classical consolidation (XGBoost won 17 of 18, median +0.068 MCC), XGBoost replication v2 (250/250), and the CapsProm v4 campaign (900 inner folds, 180 final fits, no test access) are complete under `configs/evaluation_protocol_v3.yaml`. They are preserved records, not part of the protocol v6 contrasts.

## Reproduction rule

Before reusing a run, verify the contract, release, dataset, fold, and ledger hashes, the code commit, the output and state root, and the MLflow identifiers. Any change in data, features, seeds, models, output policy, or inference needs a successor contract and state path, and "verify scientific equivalence" means reproducing the shared trials exactly (as G0 v2 did for its 144 v1 trials).
