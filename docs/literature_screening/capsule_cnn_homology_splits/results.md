# Results (round 1, open sources, 2026-12-11)

## Counts

| Stage | Records |
|---|---|
| Identified (arXiv 209, Europe PMC 141) | 350 |
| Duplicates removed | 9 |
| Screened on title and abstract | 341 |
| Excluded: E1 not primary 6, E2 no capsule model 3, E3 no sequence input 32, E4 outside the domain 232 | 273 |
| Included, Tier A (nucleotide input) | 25 records, 24 studies (DNABERT-Cap has a preprint and a journal record) |
| Included, Tier B (protein or peptide input), not extracted yet | 43 |
| Tier A full texts read (Europe PMC full-text API or arXiv) | 10 studies |
| Tier A full texts not readable by an open route (pending PDF) | 14 studies |

Decisions per record: `work/screening.csv`; extraction: `work/extraction.csv`.

## Findings in the 10 Tier A studies read

- No study combines a CNN trained on the same partitions with a homology-aware split, a controlled
  negative set and inference across datasets. The conjunction in the thesis claim holds for this subset.
- Condition (a) alone comes closest in Hyb4mC (10.1186/s12859-022-04789-6): its text-CNN subnet is trained
  on the same data as the capsule subnet, and candidate positives were filtered with CD-HIT at 0.7 before
  the independent test set was chosen by a quality score. Negatives were not filtered and the split is not
  a homology partition (Dataset construction; Figs. 2-7).
- Redundancy reduction of the whole set before a random split appears in CAP-m7G (CD-HIT 0.8, §2.1) and
  CapsEnhancer (CD-HIT 20% similarity, inherited benchmark); both compare with CNN tools only through
  published scores.
- A trained CNN on the same random splits appears in CapsProm (§4.2), circRB (Fig. 5), Capsule-LPI
  (Table 1), PseUdeep (Tables 2-3) and DNABERT-Cap (Baseline-2).
- Inference across datasets appears once: circRB reports one p-value per comparator across its seven RBP
  datasets (Table 1), under random splits and a fixed shuffled-negative set.
- No study compares alternative negative sets.

## Verdict on the thesis claim (V-139, T30)

Pending. The claim holds for the 10 studies read, but it cannot be marked verified until the 14 pending
Tier A full texts are read and the subscription databases are searched. If the conjunction still holds,
the wording is accurate; the thesis could add that single conditions are met separately (a CNN arm in
CapsProm, circRB, Capsule-LPI, PseUdeep and Hyb4mC; similarity filtering in Hyb4mC, CAP-m7G and
CapsEnhancer; a test across datasets in circRB), which makes the claim harder to dispute.

Tier B (protein and peptide models) is outside the promoter scope of the claim as worded ("the capsule
studies" in a chapter on promoter and sequence models). Protein studies often use CD-HIT at 25-40% across
training and test sets, so if the thesis means all biological sequences, Tier B must be extracted before
the claim can stand.

## Pending PDFs (owner download into `literature/pdfs/`)

| Id | DOI | Study |
|---|---|---|
| C0212 | 10.1021/acs.jcim.6c00070 | CapsBAM-ac4C |
| C0218 | 10.1021/acs.jcim.6c01274 | RNA foundation model and capsules for 2'-O-methylation |
| C0221 | 10.1016/j.gene.2024.148598 | CapsNet-TIS |
| C0237 | 10.1016/j.cmpb.2022.107087 | iPromoter-CLA (also P4) |
| C0239 | 10.1007/s12539-020-00379-3 | AC-Caps |
| C0248 | 10.1109/tcbb.2020.3025579 | Multi-scale capsule network, DNA-protein binding sites |
| C0254 | 10.1093/bib/bbaa299 | Depicter (also P5; free on PMC8522485) |
| C0263 | 10.1016/j.compbiomed.2024.108129 | PSAC-6mA |
| C0265 | 10.1109/tcbb.2020.3034922 | MD-MLI |
| C0274 | 10.1109/tcbb.2019.2943465 | Capsule network, RNA-protein binding preferences |
| C0275 | 10.1093/bioinformatics/btac434 | i6mA-Caps |
| C0276 | 10.1021/acs.jcim.3c00377 | RPI-EDLCN |
| C0297 | 10.1093/bib/bbac392 | csORF-finder (free on PMC9677467) |
| C0301 | 10.1016/j.jmb.2025.168961 | Caps-ac4C |
