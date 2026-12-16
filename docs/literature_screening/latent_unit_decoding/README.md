# Scoping review: reading individual latent units by decoding them back to input space

Literature screening for the Explainability theme of the thesis (owner request, 2026-12-15).
It turns the narrative finding of R-955 - that no capsule paper trains a decoder on a frozen
encoder to interpret it, and no genomics paper reads a latent dimension by decoding it into
sequence - into a documented screening whose strings, counts and raw exports can be rerun.
Everything needed to reproduce the search and the screening is kept here.

| File | Content |
|---|---|
| `screening_protocol.md` | title/abstract rules sent verbatim to every reviewer (version 1.0, amendment log at the end) |
| `screening_config.json` | exclusion codes and order, core criteria, seeds, QC keyword groups, models |
| `boundary_cases.md` | synthetic records with the decisions the rules must produce |
| `search/search_log.md` | sources, exact strings, runs, hit counts, seed check (PRISMA-S style) |
| `search/fetch_open_sources.py` | reruns the arXiv and Europe PMC searches (standard library only) |
| `search/exports_<date>/` | raw API pages, RIS exports and `run.json` (UTC time, request URLs, SHA-256) |
| `work/` | `prepare_records.py` output: unique records, batches, duplicates, identification counts |
| `pilot_labels.csv` (later) | the owner's own pilot labels |

The review has two strands, screened under one protocol:

- **Strand A, capsule networks**, any domain: a decoder, generator or reconstruction read for
  what the capsules hold.
- **Strand B, DNA/RNA/genomic sequence models**, any architecture: the same, read in sequence
  space.

Searched on 2026-12-15 in arXiv and Europe PMC: 2,739 records, 2,704 unique, 55 screening
batches; the subscription databases are still to be run. Strand A searches the capsule
population with no second block, because requiring a decoder term in the abstract missed both
Sabour et al. 2017 and Lenssen et al. 2018, which do read capsule dimensions through a decoder
without saying so there (search log, section 2).

Whether the encoder was frozen, and whether single dimensions are read one at a time, are
**charted at the full-text stage** and never used to exclude at title/abstract. The reasoning
behind that choice is in section "Why the criteria are wider than the question that prompted
them" of the protocol.

Tool: sr-screener 1.0.0 of the academic-research-skills plugin (v3.23.2). The AI reviewers are
decision support; the owner verifies the final screening, and the methods text discloses the AI use.

Reproduce the open searches: `py -3 search/fetch_open_sources.py search/exports_<YYYY-MM-DD>`.
Results of a rerun differ as the databases grow; the dated folder is the record of each run.
