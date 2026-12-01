# Current State

## Snapshot

**Verified on 2026-12-01:** HEAD `703f6ae`; the research log runs to R-428 and the findings register is the record of results. `make check` last passed with 932 tests on 2026-12-01 (one failure at that time belonged to another session's uncommitted pilot R test). `manifests/current_status.json` and `make status` still describe the October canonical-v3 line and are stale.

## Data

- The 36 prokaryotic 81-nt datasets are built (grouped builds v3 and v6), audited, and eligible (eligibility manifests v5 and v7), with homology-grouped partitions and five inner folds, materialized under `configs/prokaryotic_orig_common_training_v2.yaml` (record `manifests/provenance/prokaryotic_orig_common_training_v2_materialization/`).
- The 36 `recon` builds with genomic GC-matched controls are delivered (DEP-2) and materialized under `configs/prokaryotic_recon_training_v1.yaml` (R-270).
- The cluster-out exclusion ledger (exclusion contract v3) is delivered (DEP-3).
- The eukaryotic 251-nt protocol is approved (DEP-5, R-260); its inputs are not built yet.

## Trained, without test access

| Group | State | Log |
| --- | --- | --- |
| G1 local (published CNNProm) | Inner folds and final fits complete on the 36 datasets | R-284 to R-302 |
| G3 local (searched CapsProm) | Frozen space (R-279), search with rule-B locks (R-304), epoch selection (R-311), final fits (R-316); epoch-floor sensitivity measured (R-323) | R-279 to R-323 |
| G0 v2 (logistic regression, XGBoost) | Grid (1,080 fold fits) and 396 final fits on bioserver04 | R-367 to R-385, F-225 |

Inner-fold readings so far: best G0 member is logistic regression on 28 datasets and XGBoost on 8 (F-225); a peer readout gave G3 minus best G0, inner MCC, median +0.336 and positive on 30 of 30 primary datasets. These are inner-fold, exploratory numbers, not test results.

## In progress

- **E15** (global CapsProm on `recon`): stage-1 screening returned and read with rule A (R-381, R-383); stride screening read (R-405); frozen global space approved, study contract v2 written (R-406); residual stem axis approved (R-416) and implemented (R-417); targeted residual stem screening release authorized, not launched (R-427).
- **E16** (global CNN on `recon`): study contract v2 approved (R-373); stage-1 screening release authorized and running (R-407).
- **E8** (uniform routing at the G3 lock): driver rechecked, training release running on bioserver03 (R-396).
- **Pilot R** (RC-equivariant CapsProm): running on bioserver03 (R-378, R-381).
- **Pilots Q and S** (Efficient-CapsNet routing variants): Q v2 complete and decided (R-390, R-397); S v1 paused, S v2 and S v3 complete and decided (R-408, R-418).
- **Efficient CapsProm local search**: approved (R-422) and running on homegpu01 (R-425).

## Closed

Every test evaluation (G3 test releases are drafts: `configs/capsprom_g3_local_final_v1_test_release_v1.yaml`, `..._test_descriptive_release_v1.yaml`), confirmatory ranking, the eukaryotic grids, transfer pretraining, GraphPro, and the v1 G0 final-fit release (R-365, superseded).

## Legacy line (October)

The 18-dataset canonical-v3 line (classical consolidation, XGBoost replication v2, the 180 CapsProm v4 final fits on bioserver03) is complete and preserved but is not the protocol v6 scope; do not mix its results with the 36-dataset contracts.

## Unrecovered or not verified

- Per-experiment result numbers beyond those quoted; read the findings register.
- Live state of remote hosts beyond the registry; see `RUNNING_TASKS.md`.
- RegulonDB consent for publication (DEP-7) is still pending.
