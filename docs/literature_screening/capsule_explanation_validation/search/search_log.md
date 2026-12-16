# Search log: validation of explanations from capsule-network internals

Scoping review; screening rules in `../screening_protocol.md` (version 1.0, 2026-12-11).
Reporting follows the PRISMA-S items (Rethlefsen et al. 2021, Syst Rev 10:39,
doi:10.1186/s13643-020-01542-z; checklist not yet verified at the source in this project).

## 1. Decisions (project owner, 2026-12-11)

- Sources: Scopus, Web of Science Core Collection, IEEE Xplore, ACM Digital Library, arXiv, Europe PMC
  (which covers PubMed/MEDLINE, PMC and bioRxiv/medRxiv preprints).
- No date limit, no language limit (non-English records are flagged, not excluded).
- Preprints included; theses and dissertations excluded at screening (E1).
- Reviews and surveys excluded at screening (E1); their reference lists are searched by hand (section 5).
- The owner labels the pilot records.

## 2. Search concept and strings

Two concept blocks joined by AND, searched in title and abstract (and author keywords where the database
offers a combined field):

- Capsule block: "capsule network(s)", "capsule neural network(s)", CapsNet(s), "dynamic routing",
  "routing by agreement", "EM routing", "capsule layer".
- Explanation block: interpretable/interpretability/interpretation, explainable/explainability,
  explanation(s), explaining, XAI, attribution, saliency, relevance, visualization/visualisation/visualize,
  "coupling coefficient(s)", "routing coefficient(s)", "part-whole", "parse tree", transparent/transparency.

Open sources run by script (`fetch_open_sources.py`, exact strings in `exports_*/run.json`):

- arXiv API: each term as `ti:` OR `abs:`; word forms expanded because arXiv truncation is unreliable.
- Europe PMC REST: each term as `TITLE:` OR `ABSTRACT:`.

Subscription databases, to be run by the owner through the university and exported as RIS
(or WoS plain text) with abstracts, into `exports_<date>/` with the file names below:

| Database | Field | String | File |
|---|---|---|---|
| Scopus | Advanced search | `TITLE-ABS-KEY(("capsule network*" OR "capsule neural network*" OR capsnet* OR "dynamic routing" OR "routing by agreement" OR "EM routing" OR "capsule layer*") AND (interpretab* OR explainab* OR explanation* OR explaining OR xai OR attribution OR saliency OR relevance OR visuali* OR "coupling coefficient*" OR "routing coefficient*" OR "part-whole" OR "parse tree*" OR transparen*))` | `scopus.ris` |
| Web of Science Core Collection | Advanced search | `TS=(("capsule network*" OR "capsule neural network*" OR capsnet* OR "dynamic routing" OR "routing by agreement" OR "EM routing" OR "capsule layer*") AND (interpretab* OR explainab* OR explanation* OR explaining OR xai OR attribution OR saliency OR relevance OR visuali* OR "coupling coefficient*" OR "routing coefficient*" OR "part-whole" OR "parse tree*" OR transparen*))` | `wos.txt` |
| IEEE Xplore | Command search, "Abstract" OR "Document Title" | `("Abstract":"capsule network*" OR "Abstract":capsnet* OR "Abstract":"dynamic routing" OR "Document Title":"capsule network*" OR "Document Title":capsnet*) AND ("Abstract":interpretab* OR "Abstract":explainab* OR "Abstract":explanation* OR "Abstract":attribution OR "Abstract":saliency OR "Abstract":visuali* OR "Abstract":"coupling coefficient*" OR "Abstract":"routing coefficient*" OR "Abstract":relevance OR "Abstract":transparen*)` (IEEE limits wildcards per query; record any split into several queries here) | `ieee.ris` |
| ACM Digital Library | Advanced search, Abstract | `Abstract:("capsule network*" OR capsnet* OR "dynamic routing" OR "routing by agreement") AND Abstract:(interpretab* OR explainab* OR explanation* OR attribution OR saliency OR visuali* OR "coupling coefficient*" OR "routing coefficient*" OR relevance OR transparen*)` | `acm.ris` |

For each subscription database, record below: date run, exact string as accepted by the interface, any
change made because the interface rejected the string, and the hit count shown.

## 3. Runs

| Date (UTC) | Source | Hits reported | Records exported | Run by | Notes |
|---|---|---|---|---|---|
| 2026-12-11 | arXiv API | 284 | 284 | Explainability session (script) | `exports_2026-12-11/arxiv.ris`; raw pages and hashes in `run.json` |
| 2026-12-11 | Europe PMC REST | 124 | 124 | Explainability session (script) | `exports_2026-12-11/europepmc.ris`; raw pages and hashes in `run.json` |
| | Scopus | | | owner | pending |
| | Web of Science | | | owner | pending |
| | IEEE Xplore | | | owner | pending |
| | ACM DL | | | owner | pending |

## 4. Seed check

All five seed studies of `../screening_config.json` appear in the open exports of 2026-12-11 (title search
of the RIS files): Shahroudnejad 2018, Tawalbeh and Oramas, Peer et al. (gamma-capsules) in arXiv;
Li et al. 2025 (SISA-CapsNet) and Ray and Lall (RareCapsNet, journal and preprint) in Europe PMC.
`prepare_records.py` repeats this check after de-duplication.

## 4a. Record preparation (2026-12-11)

`prepare_records.py` (sr-screener 1.0.0) on the two open exports: 408 raw records (arXiv 284, Europe PMC
124), 4 duplicates removed, 404 unique, none without abstract, 9 batches. Seeds after de-duplication:
R00006, R00020, R00123, R00291, R00296. Pilot: batches b001, b003, b004, b006, b007 (245 records;
`--pilot-n 3` plus every seed batch), recorded in `../work/pilot_batches.json`.

## 5. Other methods (planned)

- Reference lists of included studies and of reviews excluded as E1 (backward citation search).
- Forward citation search of the seed studies (to be recorded with source and date).

## 6. Pending

- **Subscription-database runs (Scopus, Web of Science, IEEE Xplore, ACM DL): deferred by the owner on
  2026-12-11 ("Só as abertas por agora. Mas deixe como pendência as demais").** Screening proceeds on the
  open sources. When these exports arrive, they are added as a second identification round: records
  already screened keep their decisions, only new unique records are screened, and the PRISMA
  identification counts report both rounds. Until then every result is labelled as covering arXiv and
  Europe PMC only.
- PRISMA-S checklist verified at the source.
