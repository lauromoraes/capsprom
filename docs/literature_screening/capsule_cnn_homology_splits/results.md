# Results (round 1, open sources, 2026-12-11)

## Counts

| Stage | Records |
|---|---|
| Identified (arXiv 209, Europe PMC 141) | 350 |
| Duplicates removed | 9 |
| Screened on title and abstract | 341 |
| Excluded: E1 not primary 6, E2 no capsule model 3, E3 no sequence input 32, E4 outside the domain 232 | 273 |
| Included, Tier A (nucleotide input) | 25 records, 24 studies (DNABERT-Cap has a preprint and a journal record) |
| Included, Tier B (protein or peptide input) | 43 |
| Tier A full texts read (Europe PMC full-text API, arXiv, or owner PDFs) | 12 studies |
| Tier A full texts not yet read (pending PDF) | 12 studies |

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

## Tier A additions from owner PDFs (2026-12-11)

- iPromoter-CLA (P4): CNN+Bi-LSTM versus CapsNet+Bi-LSTM trained on the same five folds of a benchmark
  filtered with CD-HIT at 0.85, with random cross-validation and no independent test (§2.1, §3.2.1,
  Table 2). With CapsProm, it is one of two promoter studies with a trained CNN comparator. It meets
  condition (a) only in the weak form (redundancy reduction at 85%, not a homology partition).
- Depicter (P5): CD-HIT-EST 0.8 on positives and negatives, then a random 9:1 split; CNN tools are
  compared only as released tools on the independent test sets.

The conjunction still holds for the 12 Tier A studies read.

## Tier B extraction (protein and peptide input, 2026-12-11)

`work/extraction_tier_b.csv`. Of 43 studies, 24 had open full texts: 15 were extracted, and 9 were not,
because a model safeguard stopped the extraction agent (the texts are on disk; a rerun with another model
or session is needed). 19 have no open full text. The 15 extractions were made by two subagents reading
the local full texts under the protocol items and have not yet been spot-checked sentence by sentence.

- A trained CNN together with CD-HIT filtering before the split appears in five studies:
  - CapsNet-SSP (10.1186/s12859-020-03579-2; PMC7285745) and SecProCT (PMC8396571): 30% within each
    class, DeepSig CNN retrained on the same splits;
  - Caps-Ubi (PMC9175003) and MDCapsUbi (PMC9745908): 40% on proteins, then random site splits;
  - EcapsP (PMC9775645): 70%, CNN variant only in a small-data experiment;
  - GAC-BiTCNN-AMP (PMC13128923): 40% on the combined set, with an inconsistent split description.
- None uses a homology partition proper, and none runs a statistical test across several datasets.
- One study, ACP-CapsPred (PMC11410379), reports two alternative negative sets, under random splits and
  without a trained CNN.

So condition (a) is met in a weaker form (redundancy reduction plus a trained CNN) by protein studies,
while the conjunction of all three conditions is still not met.

## Verdict on the thesis claim (V-139, T30)

Pending. The claim holds for the 12 studies read, but it cannot be marked verified until the 12 pending
Tier A full texts are read and the subscription databases are searched. If the conjunction still holds,
the wording is accurate; the thesis could add that single conditions are met separately (a CNN arm in
CapsProm, iPromoter-CLA, circRB, Capsule-LPI, PseUdeep and Hyb4mC; similarity filtering in Hyb4mC, CAP-m7G and
CapsEnhancer; a test across datasets in circRB), which makes the claim harder to dispute.

If the claim is read over all biological sequences, the Tier B findings above matter: a reviewer could
point to CapsNet-SSP or SecProCT as a capsule-versus-CNN comparison on similarity-filtered data. The
conjunction still holds, but the wording should not suggest that no capsule study ever used similarity
filtering with a CNN comparator.

## Pending PDFs (owner download into `literature/pdfs/`)

| Id | DOI | Study |
|---|---|---|
| C0212 | 10.1021/acs.jcim.6c00070 | CapsBAM-ac4C |
| C0218 | 10.1021/acs.jcim.6c01274 | RNA foundation model and capsules for 2'-O-methylation |
| C0221 | 10.1016/j.gene.2024.148598 | CapsNet-TIS |
| C0239 | 10.1007/s12539-020-00379-3 | AC-Caps |
| C0248 | 10.1109/tcbb.2020.3025579 | Multi-scale capsule network, DNA-protein binding sites |
| C0263 | 10.1016/j.compbiomed.2024.108129 | PSAC-6mA |
| C0265 | 10.1109/tcbb.2020.3034922 | MD-MLI |
| C0274 | 10.1109/tcbb.2019.2943465 | Capsule network, RNA-protein binding preferences |
| C0275 | 10.1093/bioinformatics/btac434 | i6mA-Caps |
| C0276 | 10.1021/acs.jcim.3c00377 | RPI-EDLCN |
| C0297 | 10.1093/bib/bbac392 | csORF-finder (free on PMC9677467) |
| C0301 | 10.1016/j.jmb.2025.168961 | Caps-ac4C |
