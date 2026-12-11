# Search log: capsule networks on biological sequences (T30)

Rules in `../protocol.md` (version 1.0, 2026-12-11).

## 1. Decisions

- Open sources only in this round (arXiv, Europe PMC), following the owner's choice for the explanation
  scoping review on 2026-12-11; subscription databases stay pending (section 4).
- No date or language limit; preprints included.

## 2. Search concept and strings

Two concept blocks joined by AND, each term searched in title or abstract:

- Capsule block (same as `../../capsule_explanation_validation/search/search_log.md`): "capsule network(s)",
  "capsule neural network(s)", CapsNet(s), "dynamic routing", "routing by agreement", "EM routing",
  "capsule layer".
- Biological-sequence block: dna, rna, protein(s), peptide(s), genome(s), genomic(s), promoter(s),
  enhancer(s), nucleotide(s), "amino acid(s)", methylation, "binding site(s)", mirna, lncrna, circrna,
  transcription, chromatin, "post-translational", bioinformatics, biological.

Exact query strings and request URLs: `exports_2026-12-11/run.json`.

## 3. Runs

| Date (UTC) | Source | Hits reported | Records exported | Run by | Notes |
|---|---|---|---|---|---|
| 2026-12-11 19:30 | arXiv API | 209 | 209 | LiteratureCheck (script) | `exports_2026-12-11/arxiv.ris`, SHA-256 starts af781a716d28 |
| 2026-12-11 19:30 | Europe PMC REST | 141 | 141 | LiteratureCheck (script) | `exports_2026-12-11/europepmc.ris`, SHA-256 starts 74c3732f42a7 |

De-duplication (`../work/prepare_records.py`): 350 records, 9 duplicates, 341 unique.

"Dynamic routing" and "capsule" also retrieve network routing, mixture-of-experts and capsule biology
records; they are removed at screening as E4.

## 4. Pending

- Scopus and Web of Science (owner, through the university). Many capsule bioinformatics papers appear
  in journals that Europe PMC indexes only when PubMed does, so recall of the open round is limited.
  Suggested Scopus string: `TITLE-ABS-KEY(("capsule network*" OR "capsule neural network*" OR capsnet*
  OR "dynamic routing" OR "routing by agreement" OR "capsule layer*") AND (dna OR rna OR protein* OR
  peptide* OR genom* OR promoter* OR enhancer* OR nucleotide* OR "amino acid*" OR methylation OR
  "binding site*" OR mirna OR lncrna OR circrna OR transcription OR chromatin OR "post-translational"))`.
- Backward citation search from the included Tier A studies.
