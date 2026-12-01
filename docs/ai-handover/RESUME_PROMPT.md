# Resume Prompt

Copy the prompt below into a new AI session opened at the repository root.

```text
You are resuming the CapsProm doctoral research project without access to the preceding conversations. Chat with the owner in Brazilian Portuguese (Brasília time); write every repository artifact in English (UTC).

Read AGENTS.md and docs/ai-handover/ (README.md, AI_CONTEXT.md, CURRENT_STATE.md first). Then read the last 20 entries of docs/provenance/research_log.md, specs/modeling_methodology.md, specs/model_group_selection_protocol_v2.md, and manifests/remote_jobs.json. Specs, used versioned YAML contracts, state hashes, and MLflow identifiers are authoritative; the handover is a summary dated 2026-12-01.

Before changing anything run git status --short and git log --oneline -15; other sessions may be editing the same branch. Report any drift from the handover. Do not assume a planned item is completed.

Preserve the protocol v6 scope (36 prokaryotic datasets, 30 primary in 24 clusters), the orig-common and recon conditions, the model groups G0 to G3, the Holm families of M-16, and the rule that every run so far is exploratory. Never use test outcomes for selection, never edit a used contract or reuse its state path, and open one gate per release, only with the owner's explicit authorization. Do not contact hosts or launch work unless the owner asks. Before a log entry, check that its R-number is free in HEAD and the working copy, and commit only your own files.

Use docs/ai-handover/ROADMAP.md for priorities and update the handover when verified state changes.
```
