# CapsProm AI Handover

Updated 2026-12-01 (America/Sao_Paulo) at commit `703f6ae` on branch `codex/estruturar-projeto-de-doutorado`; the commit that follows contains this update. The first handover (2026-10-26, commit `315f5cc`) described the 18-dataset canonical-v3 line, which protocol v6 has since replaced; its history is in Git.

This directory is the entry point for resuming CapsProm without the preceding AI conversations. It summarizes repository state and links to the versioned specifications and artifacts that remain authoritative. It does not replace `specs/`, immutable YAML contracts, state files, MLflow records, `docs/provenance/research_log.md` (decisions and runs, R-numbers), or `docs/provenance/findings_register.md` (findings, F-numbers).

## Resume order

1. Read `AGENTS.md`, this file, `AI_CONTEXT.md`, and `CURRENT_STATE.md`.
2. Read the last 20 entries of `docs/provenance/research_log.md`; the log moves faster than this handover.
3. Run `git status --short` and `git log --oneline -15`; several sessions work in parallel on this branch.
4. Read `specs/modeling_methodology.md` (experiments E0 to E16, decisions M-*, inputs DEP-*) and `specs/model_group_selection_protocol_v2.md` before changing scientific behavior.
5. Check `RUNNING_TASKS.md` and `manifests/remote_jobs.json` before contacting a host or launching work.
6. Continue only an action the owner has explicitly released (`ROADMAP.md`).
7. Use `RESUME_PROMPT.md` to initialize another AI session.

## Document map

- `PROJECT_OVERVIEW.md`: research question, hypotheses, and scope.
- `PROJECT_INDEX.md`: compact routing map and refactoring queue.
- `CURRENT_STATE.md`: verified state, results, and evidence classes.
- `ARCHITECTURE.md`: code layout and processing flow.
- `DATASETS.md`: data inventory, provenance, and eligibility.
- `METHODOLOGY.md`: scientific protocol and locked decisions.
- `EXPERIMENTS.md`: experiment ledger and artifact links.
- `DECISIONS.md`: decision index.
- `ENVIRONMENT.md`: local and remote environments.
- `RUNNING_TASKS.md`: job status and safe operations.
- `KNOWN_ISSUES.md`: risks, pitfalls, and unknowns.
- `ROADMAP.md`: prioritized continuation plan.
- `AI_CONTEXT.md`: minimum context for an AI agent.
- `RESUME_PROMPT.md`: copy-ready restart prompt.
- `AUDIT_EVIDENCE.md`: how this update was checked and its limits.

## Evidence labels

Documents use **Verified** for facts observed in files or commands during this update, **Confirmed decision** for versioned project policy, **Untested hypothesis** for claims requiring experiments, and **Unrecovered** for information not checked. A planned item is never treated as completed without a state or result artifact.
