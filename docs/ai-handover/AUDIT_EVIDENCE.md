# Audit Evidence and Validation

## Update of 2026-12-01

Read-only sources:

- `git log`, `git status --short` (Windows git), HEAD `703f6ae`;
- research log titles R-001 to R-428 and selected entries; `specs/modeling_methodology.md` (dependency table, experiment matrix, Holm families, M-6 row); `specs/model_group_selection_protocol_v2.md`;
- `configs/evaluation_protocol_v6.yaml`, `configs/prokaryotic_orig_common_training_v2.yaml`, `configs/g0_local_grid_v2.yaml`, the G3 test releases;
- `manifests/remote_jobs.json` (56 entries, filtered to non-completed);
- `src/capsprom/` module list; `docs/roadmap.md` Phase 4.

No experiment was rerun and no host was contacted for this update. The G0 facts come from this session's own runs (R-374, R-385). Statements about other studies come from their log entries and registry records, not from inspection of their outputs.

## Limits

- The registry and log reflect what sessions recorded; live remote state was not queried.
- Per-study result numbers were not re-derived; the findings register is authoritative.
- `make status` was not run because its status model predates protocol v6.

## Post-edit validation

Documentation only. Check relative paths when editing, and run `make check` before committing code changes.

## First handover (2026-10-26)

The October audit (commit `315f5cc`) covered the canonical-v3 18-dataset line; its evidence is in Git history.
