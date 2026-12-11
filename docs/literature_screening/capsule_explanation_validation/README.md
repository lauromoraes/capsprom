# Scoping review: validation of explanations from capsule-network internals

Literature screening for the Explainability theme of the thesis (owner request, 2026-12-11).
Everything needed to reproduce the search and the screening is kept here.

| File | Content |
|---|---|
| `screening_protocol.md` | title/abstract rules sent verbatim to every reviewer (version 1.0, amendment log at the end) |
| `screening_config.json` | exclusion codes and order, core criteria, seeds, QC keyword groups, models |
| `boundary_cases.md` | synthetic records with the decisions the rules must produce |
| `search/search_log.md` | sources, exact strings, runs, hit counts, seed check (PRISMA-S style) |
| `search/fetch_open_sources.py` | reruns the arXiv and Europe PMC searches (standard library only) |
| `search/exports_<date>/` | raw API pages, RIS exports and `run.json` (UTC time, request URLs, SHA-256) |
| `work/` (later) | `prepare_records.py` output: unique records, batches, duplicates, identification counts |
| `pilot_labels.csv` (later) | the owner's own pilot labels |

Tool: sr-screener 1.0.0 of the academic-research-skills plugin (v3.23.2). The AI reviewers are
decision support; the owner verifies the final screening, and the methods text discloses the AI use.

Reproduce the open searches: `py -3 search/fetch_open_sources.py search/exports_<YYYY-MM-DD>`.
Results of a rerun differ as the databases grow; the dated folder is the record of each run.
