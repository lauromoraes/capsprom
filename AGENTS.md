# CapsProm Agent Instructions

## Sources of Truth

- Read `specs/` before changing scientific behavior.
- Use `docs/roadmap.md` for current phase and `make status` for local execution state.
- Treat versioned YAML files as immutable contracts after their state file exists.
- Follow `specs/data_provenance_policy.md` for data acquisition, lineage, and provenance records; log data procedures and findings in `docs/provenance/`.
- Write repository documentation, code, comments, configuration, and experiment notes in English.

## Naming in Communication

- Write the readable name first and the internal code in parentheses on first mention (e.g. "the stem normalization pilot (N0, F1)"); keep research log references (R-nnn) at the end of the sentence.
- Use [docs/glossary.md](docs/glossary.md) for readable names; add an entry there when a new experiment, pilot, arm, or prefix is introduced.
- Use the terms fixed in [docs/nomenclature.md](docs/nomenclature.md) in the thesis and reports; propose a change there before coining a new term.
- In the thesis, use readable names only and describe the final protocol without internal version numbers; internal codes, hashes, and run identifiers belong only in its traceability appendix.

## Required Validation

- Run `make check-remote` after code changes (`make check` on bioserver04, falls back to a local run); run plain `make check` locally only when a change touches the tests that skip remotely (docs/development_environment.md).
- Run CPU-only diagnostics, probes, and exploratory scripts on bioserver04, not on the workstation (owner decision, 2026-12-05); a workstation-sized CPU run needs no registry entry, contract, or release there. RegulonDB data may be stored on any project server (owner decision, 2026-12-11, R-884), never on a cloud or external service and never in git.
- Use focused tests during implementation, then the complete suite before committing.
- Run `make status-snapshot` at meaningful experimental checkpoints.
- Do not commit raw data, processed datasets, MLflow databases, models, predictions, or generated reports.

## Research Safety

- Never use test outcomes for model or feature selection.
- Preserve dataset and configuration hashes and MLflow run identifiers.
- Create a new versioned configuration and state path when data, features, seeds, models, output policy, or statistical inference changes.
- Verify scientific equivalence before reusing an earlier run.
- Keep long experiments resumable and persist their state atomically after each run.

## Scope Discipline

- Prefer the smallest change that satisfies the current research step.
- Do not introduce a generic framework until at least three concrete workflows require the same abstraction.
- Keep `experiment.py` as a thin compatibility facade; add new logic to the model, tracking, evaluation, runner, or neural modules instead.

## Working With Other Sessions

- A session that reviews another session's change does not edit the shared working tree: it sends the patch or the failing case, and the session that owns the file applies and commits it (owner decision, 2026-12-17).
- Before asking for a review, check that none is already running on the same change; two reviews of one function ran at once on 2026-12-16, one of them editing the tree (owner decision, 2026-12-17).
- Before writing to a file that several sessions edit (the research log, the glossary, the job registry), read it again and write at once; never write it back from a copy read earlier. Append to the research log instead of rewriting it: a correction to an earlier entry is a new entry at the end that names the one it corrects, so no write ever rewrites the whole file. The one in-place change allowed is renumbering the header of your own entry when its R-number collided with another session's, with a line in the entry that gives the old number. An uncommitted entry of another session was erased this way on 2026-12-17 (owner decision, 2026-12-17).
- In the job registry (`manifests/remote_jobs.json`), edit your own entry in place; never rebuild the file, from HEAD or with sorted keys (owner decision, 2026-12-17).

## Codebase Overview

CapsProm compares classical baselines (logistic regression, XGBoost) and a CNNProm reimplementation with capsule networks for binary promoter prediction (81 nt prokaryotic, 251 nt eukaryotic windows), under hash-locked versioned YAML contracts, single-gate release files, a hash-chained data pipeline (acquisition → canonicalization → coordinate mapping → homology grouping → builds and audits), resumable state and MLflow tracking.

**Stack**: Python 3.13, NumPy/pandas, scikit-learn, XGBoost, PyTorch, MLflow, MMseqs2, Bowtie 2, pytest, ruff.
**Structure**: `src/capsprom/` (`data/`, `features/`, `models/`, `eda/`, neural, classical and pilot runners), `scripts/` (entry points), `configs/` (versioned contracts), `specs/`, `docs/` (incl. `provenance/`), `manifests/` (incl. `provenance/`).

For detailed architecture, see [docs/CODEBASE_MAP.md](docs/CODEBASE_MAP.md).
