# Architecture

Detailed map: `docs/CODEBASE_MAP.md`.

## Repository layout

- `specs/`: scientific and execution contracts; read before behavioral changes.
- `configs/`: versioned YAML contracts (data, training, studies, releases, policies).
- `src/capsprom/`: installable package and CLI.
- `scripts/`: entry points for builds, audits, runners, readouts, and remote checks.
- `tests/`: unit, contract-pin, gate, and workflow tests (932 on 2026-12-01).
- `data/`: acquired, canonical, and built data; never committed.
- `outputs/`: ignored run state, MLflow stores, models, and returned remote snapshots.
- `manifests/`: status, the remote-job registry, and provenance records.
- `docs/`: reports, provenance log and findings, thesis sources, operations, and this handover.

## Code responsibilities

- `data/`: acquisition, canonicalization, coordinate mapping, homology grouping, builds, and audits.
- `features/`, `models/`: encoders; classical models, CNNProm layered model, CapsProm and its variants (RC-equivariant, Efficient-CapsNet routing, spacing capsules).
- Classical and legacy runners: `runner.py`, `evaluation.py`, `tracking.py`, `baseline_batch.py`, `xgboost_replication.py`, `experiment.py` (thin facade, keep).
- Neural core: `canonical_neural.py`, `neural_training.py`, `neural_experiment.py`.
- Group runners: `g0_grid.py` (G0), `cnnprom_orig_pub.py` (CNNProm replay), `g3_screening.py`, `g3_local.py`, `g3_final.py`, `epoch_floor.py`, `g3_test.py`, `g3_test_descriptive.py`, `g3_routing_ablation.py` (E8), `recon_global.py` (E15, E16; also `check_release`), `search.py`, `search_spaces.py`, `efficient_local.py`.
- Pilots: `modeling_pilot.py`, `modeling_pilot_q.py`, `modeling_pilot_r.py`, `pilot_classical.py`, `pilot_inference.py`, `final_fit_pilot.py`.
- Distributed execution: `distributed/` (bioserver03 coordinator, pulling workers).
- Operations: `state.py` (atomic JSON), `remote_operations.py`, `project_status.py`; statistics: `statistical_comparison.py`.

## Processing flow

`training contract (pins data and folds) -> group or study contract (space, budget, rule) -> release (opens one gate) -> runner verifies every pin -> fits on inner folds, ledger rewritten atomically -> locks -> final fits -> test evaluation (only under its own release) -> MLflow + returned snapshot with checksums -> log entry and finding`.

## State and immutability

A contract becomes immutable once a state path exists; changes need a successor version and state root. Releases are checked by `recon_global.check_release`, which refuses a release for another contract or one that opens more than one gate.
