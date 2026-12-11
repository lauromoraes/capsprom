# Protocol (version 1.0, 2026-12-11)

## Question

Has any published capsule-network study on biological sequences compared a capsule network with a
convolutional network under (a) homology-aware splits, (b) controlled negative sets, and (c) inference
across groups of related datasets? The thesis claim is a conjunction, so each condition is extracted
separately; condition (a) is the most likely to be met and is checked first.

## Sources and limits

Open sources only in this round, as in the explanation scoping review of the same folder tree: arXiv API
and Europe PMC REST (PubMed/MEDLINE, PMC, bioRxiv/medRxiv). No date or language limit. Subscription
databases (Scopus, Web of Science) are left for the owner (see `search/search_log.md`, Pending).

## Title/abstract eligibility

Include a record when all hold:

- I1 primary study (not a review, survey, thesis or editorial);
- I2 it trains a capsule network (capsule layers with routing or capsule vectors), alone or inside a
  hybrid model;
- I3 the model input contains a biological sequence (DNA, RNA, protein or peptide) or features derived
  directly from one (one-hot, k-mers, PSSM, embeddings of the sequence).

Exclusion codes, first matching code wins: E1 not primary; E2 no capsule model trained (includes studies
that only use a capsule tool as a comparator); E3 no biological sequence input (images, omics matrices,
genotype arrays, association networks, small molecules, text); E4 not about the domain at all
(network routing, mixture-of-experts "routing", capsule biology, pharmacy capsules).

Included records are tiered:

- Tier A: nucleotide sequence input (DNA or RNA), the scope of the thesis claim;
- Tier B: protein or peptide sequence input only.

Tier A goes to full-text extraction in this round. Tier B is listed; its extraction is a later step.

## Full-text extraction (Tier A)

| Item | Values |
|---|---|
| `cnn_comparator` | `trained` (a CNN trained by the authors on the same splits), `published` (scores of CNN-based tools taken from the literature or run as released), `none` |
| `split` | `homology_partition` (train and test separated by a similarity threshold or by clusters), `redundancy_reduced` (whole set filtered with CD-HIT or similar before a random split, which bounds train-test identity by the threshold), `random`, `chromosome_or_species` (held-out chromosomes, species or cell lines), `not_stated` |
| `threshold` | identity threshold and tool, as stated |
| `negatives` | how negatives are built, and whether alternative negative sets are compared |
| `cross_dataset_inference` | any statistical inference across datasets or groups of related datasets |
| `location` | section, table or figure for each item |

## Judging the claim

The claim is contradicted if any Tier A study has `cnn_comparator = trained` together with
`homology_partition` (or `redundancy_reduced` at a stated threshold), a controlled negative set and
cross-dataset inference. A study meeting only some conditions does not contradict the conjunction, but the
results list it so the thesis wording can be checked condition by condition.
