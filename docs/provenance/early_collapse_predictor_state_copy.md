# Early collapse predictor: copy of the training histories

Procedure and checks for the copy that the development step of
`configs/early_collapse_predictor_v1.yaml` reads (R-964, R-966). The copy carries `state.json`
files only: per-epoch metrics of fits that already ran. No sequence, no dataset and no test
partition is moved, so the data policy of `specs/data_provenance_policy.md` allows it on any
project server.

## What was copied, and from where

| Source | Runs | Fits |
|---|---|---|
| bioserver03 | lr_batch_sweep, g3_screening_v1, g3_screening_v2, g3_screening_v3, g3_local_final_v1, e15_stage1, pilot_q_v2, pilot_r | 7,518 |
| workstation (`outputs/remote_snapshots/`) | residual_v2, primary_scale, g3_local_final_v2, g3_local_final_v3, f1_rate, dropout, efficient_readout | 4,941 |

Destination: `bioserver04:/mnt/data/dprom/early_collapse_predictor_v1/states/<run>/`.
The 15 runs and their fit counts are those of `data.development` in the contract; 12,459 fits
before the duplicate rule, 12,264 after.

## How

bioserver03 cannot resolve bioserver04, so each run was streamed through the workstation without
touching its disk:

    ssh bioserver03 "cd <root> && find . -name state.json -print0 | tar -czf - --null -T -" \
      | ssh bioserver04 "mkdir -p <dest> && tar -xzf - -C <dest>"

The workstation snapshots were sent the same way, with `tar` run locally. The relative paths under
each root are preserved, because the contract's digest is taken over them.

## Checks

- The number of `state.json` files per run was counted at the source and again at the destination;
  all 15 match the contract's `fits`.
- The runner recomputed `states_sha256` for every run before any feature was read
  (`capsprom.early_collapse_predictor.digest`) and all 15 match `data.development`. A mismatch
  stops the analysis before the first feature, so the run reaching its readout is itself the proof.
- The frozen record returned to `manifests/provenance/early_collapse_predictor_v1/predictor.json`
  was checked by `sha256sum` on the host and on the workstation:
  `7dc6f23fe68a17c89559d65834d9a036a3bdcd368deccb1f0b4cd7cedb9be221`.
- The record pins the contract it ran under,
  `0d6210f98c7b003c54b0d24e99a940369eee64e7fc72fe02cc2c1631ecb0be98`, which is the contract as
  committed in e91f333e.

## Redundancy

The source copies stay in place on bioserver03 and on the workstation; this copy is a third, so
nothing here is the only copy of anything and no space was freed.
