# Targeted search: capsule networks on biological sequences, compared with CNNs under homology-aware splits

Literature check T30 of `docs/literature_pending.md` (LiteratureCheck session, owner request, 2026-12-11).
It tests the positioning claim of thesis chapter 3 (`docs/thesis/chapters/03_*.tex`, section
"Positioning of This Thesis"; thesis-review item V-139): that none of the capsule studies compares
capsules with a convolutional network under homology-aware splits, controlled negative sets, and
inference across groups of related datasets.

| File | Content |
|---|---|
| `protocol.md` | question, eligibility rules, extraction items and how the claim is judged |
| `search/search_log.md` | sources, strings, runs, hit counts (PRISMA-S style) |
| `search/fetch_open_sources.py` | reruns the arXiv and Europe PMC searches (standard library only) |
| `search/exports_<date>/` | raw API pages, RIS exports and `run.json` (UTC time, request URLs, SHA-256) |
| `work/prepare_records.py` | de-duplicates the exports into `work/records.csv` and `work/duplicates.csv` |
| `work/screening.csv` | title/abstract decision for every unique record |
| `work/extraction.csv` | full-text extraction for the nucleotide-sequence studies (Tier A) |
| `work/extraction_tier_b.csv` | full-text extraction for the protein and peptide studies (Tier B) |
| `results.md` | counts, findings and the verdict on the claim |

Full texts are read through open routes only (Europe PMC full-text API, arXiv). Articles behind a
paywall or a CAPTCHA are listed for the owner to download into `literature/pdfs/`; full texts are never
committed (`work/fulltext/` is git-ignored).

Reproduce: `py -I search/fetch_open_sources.py search/exports_<YYYY-MM-DD>`, then
`py -I work/prepare_records.py search/exports_<YYYY-MM-DD>`.
