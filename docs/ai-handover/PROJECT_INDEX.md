# Project Index

Updated 2026-12-01 at commit `703f6ae` on branch `codex/estruturar-projeto-de-doutorado`. Route investigation from here; authoritative detail stays in the linked contracts, state, and logs.

## Recovery path

1. Read `AGENTS.md`, `docs/ai-handover/README.md`, `AI_CONTEXT.md`, and `CURRENT_STATE.md`.
2. Read the latest entries of `docs/provenance/research_log.md`; run `git status --short` and `git log --oneline -15`.
3. Before scientific changes, read `specs/modeling_methodology.md` and `specs/model_group_selection_protocol_v2.md`.
4. Check `RUNNING_TASKS.md`, then use `ROADMAP.md` for released work only.

## Logical map

| Area | Responsibility | Primary paths |
| --- | --- | --- |
| Contracts | Scientific, statistical, data, and execution invariants | `specs/`; versioned YAML in `configs/` |
| Provenance | Decisions and runs (R-*), findings (F-*), data lineage | `docs/provenance/`, `manifests/provenance/` |
| Data | Acquisition to builds and audits | `src/capsprom/data/`, `scripts/`, `data/` |
| Features and models | Encoders, CNNProm, CapsProm and variants | `src/capsprom/features/`, `src/capsprom/models/` |
| Group runners | G0, G1 replay, G3 local and test, E8, E15, E16, pilots | `src/capsprom/g0_grid.py`, `g3_*.py`, `recon_global.py`, `modeling_pilot*.py`, `efficient_local.py` |
| Distributed execution | Coordinator and workers | `src/capsprom/distributed/` |
| Operations | Atomic state, remote registry, status | `state.py`, `remote_operations.py`, `project_status.py`, `manifests/remote_jobs.json` |
| Verification | Unit, pin, gate, and workflow tests | `tests/`; `make check` |

## Data and experiment map

- Training contract: `configs/prokaryotic_orig_common_training_v2.yaml` (36 datasets, 30 primary in 24 clusters); `recon`: `configs/prokaryotic_recon_training_v1.yaml`.
- Evaluation: `configs/evaluation_protocol_v6.yaml` and `configs/evaluation_protocol_v6_execution_v1.yaml`; test and confirmatory ranking closed.
- G0: `configs/g0_local_grid_v2.yaml` (primary), grid and final fits done; snapshot `outputs/remote_snapshots/g0_local_grid_v2/`.
- G1 local: `configs/g1_local_cnnprom_*_v1.yaml`, trained (R-302).
- G3 local: `configs/capsprom_g3_frozen_space_v1.yaml`, `capsprom_g3_local_study_v1.yaml`, `capsprom_g3_local_final_v1.yaml`, trained (R-316); test releases drafted.
- E15, E16: `configs/capsprom_global_recon_study_v2.yaml`, `configs/cnn_global_recon_study_v2.yaml` and their screening configs.
- Legacy canonical-v3 line: `configs/evaluation_protocol_v3.yaml`, `outputs/reports/active_baseline_consolidation_v1/`.

## Refactoring queue (ENG, from the 2026-10-26 audit; recheck before use)

Apply the [Ponytail](https://github.com/DietrichGebert/ponytail) smallest-complete-change ladder together with YAGNI, KISS, and DRY: reuse repository helpers first, then the standard library or an installed dependency; add no speculative abstraction or dependency; prefer deletion only after caller and contract checks. Never reduce trust-boundary validation, atomic persistence, error handling, security, scientific gates, provenance, or tests.

| Priority | Opportunity | Impact | Effort | Risk/dependency |
| --- | --- | --- | --- | --- |
| Done | Expose the exact XGBoost summary filename/path in status and handover | Medium | Low | Focused status test preserves the contract |
| P1 | Split `canonical_neural.py` (1,288 lines) along existing plan, fold runner, final-fit/external-evaluation, MLflow, and locked-state responsibilities | High | Medium-high | High scientific risk; characterization tests and behavior/hash equivalence first |
| P1 | Centralize only proven duplicate canonical state-update/MLflow identity paths | High | Medium | Do not generalize beyond the concrete neural workflows |
| P1 | `canonical_neural.py`: plan load + `protocol_sha256` check repeated 5x, `train_sha256` check 3x; extract one private verified-plan loader as the first split step | High | Low | Gate-critical; `tests/test_canonical_neural.py` must pass unchanged; add one mismatch test |
| P2 | `_sha256` redefined in `explainability.py`, `project_status.py`, `remote_operations.py`, `scripts/consolidate_active_baselines.py`; reuse `data.loading.sha256_file` | Medium | Low | Digest is byte-identical; keep chunked reading for large files |
| P2 | `_mapping` identical in 5 modules (`config`, `baseline_batch`, `xgboost_replication`, `neural_experiment`, `canonical_neural`); import from `config.py` | Low-medium | Low | Error messages unchanged; no new module |
| P2 | Contract hash expression repeated 3x in `neural_training.py`; one private `_contract_sha256()` | Low-medium | Low | Must yield identical hashes or resume breaks; test against an existing state file |
| P2 | Summary JSON written non-atomically in 3 scripts and `runner.py`; reuse `state.write_json_atomic` | Low-medium | Low | Scripts already use `sort_keys`+newline (byte-identical); `runner.py` does not, so leave it or version the change |
| P2 | Retire `experiment.py` facade: only callers are `cli.py`, `baseline_batch.py`, `xgboost_replication.py` (no tests) | Low | Low | Drop the `AGENTS.md` facade rule in the same change |
| P3 | Review broad optional dependency groups against exercised workflows | Low-medium | Low | Environment locks and remote compatibility must remain reproducible |

First refactoring slice completed: status/document path ambiguity fixed with one focused test and no experimental change. Next, create characterization tests for one bounded canonical inner-fold lifecycle before moving any neural orchestration code.

