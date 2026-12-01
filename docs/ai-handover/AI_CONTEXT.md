# AI Context

## What this project is

CapsProm is doctoral research on promoter prediction with capsule networks, from 81-nt prokaryotic windows (and 251-nt eukaryotic windows in a separate, descriptive protocol). The central question is whether a searched CapsProm configuration beats the published CNNProm architecture under a common, leakage-controlled protocol, and what capsules add beyond their convolutional stem.

## Preserve these decisions

- Active prokaryotic scope: the 36 datasets of `configs/prokaryotic_orig_common_training_v2.yaml` (13 CDBProm/CNNProm plus 23 iPro-MP), 30 primary datasets in 24 dependency clusters and 6 sensitivity datasets, under `configs/evaluation_protocol_v6.yaml` and its execution successor `configs/evaluation_protocol_v6_execution_v1.yaml`.
- Two data conditions: `orig-common-v1` (released data, filtered) is primary; `recon` (rebuilt with genomic GC-matched controls) serves pretraining, the global configuration (E15, E16), and zero-shot.
- Model groups: G0 cheap floor (logistic regression, XGBoost), G1 published CNNProm, G2a matched CNN (capsules removed), G2b global CNN, G3 searched CapsProm (`specs/model_group_selection_protocol_v2.md`).
- MCC is primary; selection uses inner folds only; ten run seeds; the dependency cluster is the inference unit; Holm families per M-16 (R-379); test outcomes never select anything.
- Every run so far is exploratory: definitive runs come only after every protocol is set (owner).
- Used YAML contracts and state paths are immutable; a change needs a new version and state path. Each release opens exactly one gate.
- GraphPro stays deferred; Bhandari is a development control.
- Test evaluation is closed for every group. The G3 test releases are drafts awaiting the owner.

## Verified state (2026-12-01)

Local G1 (R-302), local G3 (search, epoch selection, final fits; R-316), and G0 v2 (grid and final fits; R-374, R-385) are trained on the 36 datasets, all without test access. E15 and E16 (global `recon` studies) are in screening; pilots Q, R, and S test capsule variants on 3 datasets; an Efficient CapsProm local search runs on homegpu01. See `CURRENT_STATE.md` and `RUNNING_TASKS.md`.

## Resources

`specs/`, `docs/provenance/research_log.md`, `docs/provenance/findings_register.md`, `manifests/remote_jobs.json`, the relevant YAML, returned snapshots under ignored `outputs/remote_snapshots/`, and the per-study MLflow SQLite stores. Remote details are in `ENVIRONMENT.md`.

## Verification before advancing

Check Git and the research log for parallel work, read the actual YAML gates, run focused tests then `make check`, verify contract, data, fold, and ledger hashes, never reuse a state path, and confirm that no test partition was read. Do not infer completion from roadmap prose.

## Agent conduct

Chat with the owner in Brazilian Portuguese (Brasília time); write repository artifacts in English with UTC. Prefer the smallest change. Do not rerun completed experiments for context. Do not contact hosts, launch work, change scientific decisions, or expose credentials without explicit authorization. Before writing a log entry, check that its R-number is free in both HEAD and the working copy, and commit only your own files.
