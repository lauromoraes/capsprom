# Search log: reading individual latent units by decoding them back to input space

Scoping review; screening rules in `../screening_protocol.md` (version 1.0, drafted 2026-12-15,
**not yet confirmed**). Reporting follows the PRISMA-S items (Rethlefsen et al. 2021, Syst Rev
10:39, doi:10.1186/s13643-020-01542-z; checklist not verified at the source in this project).

## 1. Decisions

**Proposed by the session on 2026-12-15, pending the owner's decision.** The defaults follow the
choices the owner made for `../../capsule_explanation_validation/` on 2026-12-11.

- Sources: arXiv and Europe PMC (which covers PubMed/MEDLINE, PMC and bioRxiv/medRxiv) run here
  by script; Scopus, Web of Science Core Collection, IEEE Xplore and ACM Digital Library to be
  run by the owner through the university.
- No date limit, no language limit; non-English records are flagged, not excluded.
- Preprints included; theses and dissertations excluded at screening (E1).
- Reviews and surveys excluded at screening (E1); their reference lists are searched by hand
  (section 5).
- The owner labels the pilot records.

## 2. Search concept and strings

The review has two strands (`../README.md`). Each is searched separately and the results are
pooled and de-duplicated.

Concept blocks, searched in title and abstract, word forms expanded because arXiv does not
truncate reliably:

- **Capsule block:** "capsule network(s)", "capsule neural network(s)", CapsNet(s), "dynamic
  routing", "routing by agreement", "EM routing", "capsule layer", "matrix capsules", "capsule
  autoencoder(s)".
- **Sequence block:** "DNA sequence(s)", "genomic sequence(s)", "nucleotide sequence(s)", "RNA
  sequence(s)", "promoter sequence(s)", "promoter prediction", "enhancer sequence(s)", "enhancer
  prediction", "regulatory sequence(s)", "regulatory element(s)", "regulatory DNA",
  "cis-regulatory", "transcription factor binding", "binding site(s)", "splice site(s)",
  "genomic language model", "DNA language model".
- **Generative/latent block:** "generative model(s)", "generative adversarial", autoencoder(s),
  "variational autoencoder", decoder(s), "latent space(s)", "latent dimension(s)", "latent
  variable(s)", "latent representation(s)", "latent vector(s)", "latent factor(s)",
  disentangled, disentanglement, "latent traversal", "instantiation parameters".

**Strand A = the capsule block alone.** **Strand B = sequence block AND generative/latent
block.** Exact strings as sent, with every request URL, are in `exports_<date>/run.json`;
`fetch_open_sources.py` builds them from these blocks.

### Why strand A carries no second block (measured, 2026-12-15)

The first design required a decoding term in the abstract as well (capsule block AND decoder,
reconstruction, autoencoder, latent, probe, inversion), which returned 274 records instead of
1,914. That string **missed two of the review's own seed studies**:

| Seed | Capsule terms in the abstract | Decoding terms in the abstract |
|---|---|---|
| Sabour et al. 2017, *Dynamic Routing Between Capsules* | "dynamic routing" | none |
| Lenssen et al. 2018, *Group Equivariant Capsule Networks* | "capsule network(s)", "routing by agreement" | none |

Both papers do read capsule dimensions through a decoder; neither says so in the abstract. A
negative finding - that no capsule paper trains a decoder on a frozen encoder to interpret it -
cannot rest on a string that misses the paper which introduced the construction. The decoding
term was therefore dropped from strand A and every capsule record is screened instead. Both
seeds are found by the string now in use.

A bare `capsule` OR `capsules` term was rejected: it returns 133,618 Europe PMC records
(endoscopy, pharmaceutical and bacterial capsules).

### Why the strand B blocks are phrase-based (measured, 2026-12-15)

Bare biology words overwhelm the strand on arXiv, where `abs:promoter` alone returns 24,496
records, mostly catalysis. With bare words the strand returned 9,938 arXiv records; with the
phrase forms above it returns 393. Europe PMC behaves the opposite way for the second block:
adding `probe`, `reconstruction` and `decoding` to it takes the strand from 432 to 25,255
records, because those words are laboratory vocabulary there. The blocks in use are the widest
pair that keeps both seed studies and stays screenable.

### Known limitation

Strand B still requires the abstract to name a generative or latent construction. A sequence
model that reads its representation without using any of those words would be missed. Section 5
is the complement: the 99 sources already verified in
`docs/capsule_decoder_literature_review.md` and the reference lists of the excluded reviews are
checked by hand.

### Subscription databases

To be run by the owner and exported as RIS (or WoS plain text) with abstracts into
`exports_<date>/`:

| Database | Field | File |
|---|---|---|
| Scopus | Advanced search, TITLE-ABS-KEY | `scopus_a.ris`, `scopus_b.ris` |
| Web of Science Core Collection | Advanced search, TS= | `wos_a.txt`, `wos_b.txt` |
| IEEE Xplore | Command search, Abstract OR Document Title | `ieee_a.ris` (strand A only) |
| ACM Digital Library | Advanced search, Abstract | `acm_a.ris` (strand A only) |

The strings for those interfaces are written here once the owner confirms the protocol, so that
the wording sent to a subscription database is never different from the wording screened
against.

## 3. Runs

| Date (UTC) | Source | Strand | Hits reported | Records exported | Run by | Notes |
|---|---|---|---|---|---|---|
| 2026-12-15 | arXiv API | A | 1,032 | 1,032 | session (script) | `exports_2026-12-15/arxiv_a_wide.ris` |
| 2026-12-15 | arXiv API | B | 393 | 393 | session (script) | `exports_2026-12-15/arxiv_b.ris` |
| 2026-12-15 | Europe PMC REST | A | 882 | 882 | session (script) | `exports_2026-12-15/europepmc_a_wide.ris` |
| 2026-12-15 | Europe PMC REST | B | 432 | 432 | session (script) | `exports_2026-12-15/europepmc_b.ris` |
| | Scopus | A, B | | | owner | pending |
| | Web of Science | A, B | | | owner | pending |
| | IEEE Xplore | A | | | owner | pending |
| | ACM DL | A | | | owner | pending |

Raw API pages and their SHA-256 are in `exports_2026-12-15/`; request URLs and reported hit
counts are in its `run.json`.

Strings measured and rejected on 2026-12-15, kept here so the choice can be audited: strand A
with a decoding block (274 records, misses two seeds); strand B with bare biology words (9,938
on arXiv); strand B with laboratory vocabulary in the second block (25,255 on Europe PMC);
capsule block with a bare `capsule` term (133,618 on Europe PMC). `fetch_open_sources.py` keeps
the rejected strand A string as `STRANDS["a"]`, unexported.

### Identification

`prepare_records.py` of sr-screener 1.0.0, run 2026-12-15 on the four exports:

- raw records 2,739 (arXiv 1,425, Europe PMC 1,314)
- duplicates removed 35
- **unique records to screen 2,704**, of which 9 have no abstract
- batches 55 (at most 50 records or 90,000 characters each)

## 4. Seed check

All six seed studies of `../screening_config.json` were located in the exports after
de-duplication: Sabour et al. 2017 (R00057), Lenssen et al. 2018 (R00094), Gu et al. 2021
(R00351), Kosiorek et al. 2019 (R00195), Killoran et al. 2017 (R01066), BindVAE 2022 (R02412).

Dosovitskiy and Brox 2016, *Inverting Visual Representations with Convolutional Networks*, was
dropped from the seed list on 2026-12-15. It is the clearest published instance of the
construction this review is about - a decoder trained on a frozen encoder to see what the
encoder keeps - but it is neither a capsule network nor a sequence model, so it lies outside
both populations by design and no string here should return it. It stays in
`docs/capsule_decoder_literature_review.md` as the reference anchor.

## 5. Other methods

- Reference lists of the reviews and surveys excluded under E1, searched by hand.
- Forward citations of the included records.
- The 99 sources already verified in
  `docs/capsule_decoder_literature_review.md` §7 are checked against the exports; any that the
  search misses is a sensitivity problem and is recorded here.
