# External Training Data and Pretrained Baselines: Cross-Study Leakage

Status: finding for thesis discussion (Chapter 9). Evidence is exploratory
(log R-032): one exact-substring audit and one MMseqs2 audit outside the
versioned pipeline. Findings F-106 to F-113; F-110 to F-113 are hypotheses.
Companion to `docs/cnnprom_overlap_leakage_finding.md`, which covers leakage
*inside* one benchmark. This document covers leakage *between* benchmarks and
into the released data and weights of baseline methods.

## 1. Summary

Promoter benchmarks are assembled from a few curated resources (RegulonDB,
DBTBS, EPDnew, primary TSS maps). Different studies therefore hold the same
promoters under different names, and a model trained on one study's data has
often seen another study's test set. We measured this for two resources that
baselines of this thesis ship with: iPro-MP's 23-species benchmark (train and
test, the data behind its released per-species weights), and the GUE promoter
sets used to fine-tune DNABERT-type models and EDEN.

Eligible regenerated-v3 test records with a neighbour in the external resource
(≥80% identity over ≥80% of the sequence, either strand; F-108, F-109):

| Test set | External resource | Positives | Negatives |
| --- | --- | ---: | ---: |
| CDBProm *Anabaena* sp. | iPro-MP | **503/503** (100%) | 49/502 (9.8%) |
| CDBProm *C. glutamicum* | iPro-MP | **112/112** (100%) | 8/114 (7.0%) |
| CDBProm *H. pylori* | iPro-MP | **119/141** (84.4%) | 8/142 (5.6%) |
| CNNProm *E. coli* | iPro-MP | **168/168** (100%) | 160/600 (26.7%) |
| CNNProm *B. subtilis* | iPro-MP | **75/75** (100%) | 2/200 (1.0%) |
| CDBProm S. Typhimurium | iPro-MP | 53/196 (27.0%) | 13/195 (6.7%) |
| CDBProm *K. pneumoniae* | iPro-MP | 41/266 (15.4%) | 15/265 (5.7%) |
| CNNProm Human non-TATA | GUE | **2,728/3,956** (69.0%) | 586/5,404 (10.8%) |
| CNNProm Mouse non-TATA | GUE | 677/3,253 (20.8%) | 15/4,959 (0.3%) |
| CNNProm Mouse TATA | GUE | 67/250 (26.8%) | 2/706 (0.3%) |

Three further CDBProm pairs have at most 12 affected records against iPro-MP.
The remaining pairs have none against either resource. Of the identical
records, 491 *Anabaena*, 105 *C. glutamicum*, 88 *H. pylori* and 132 *E. coli*
test positives occur verbatim in iPro-MP (F-106).

## 2. What the overlap is

- **Positive-side, not negative-side.** Inside CNNProm the leakage was almost
  entirely negative (F-084). Here it is almost entirely positive: in five
  bacterial sets every or nearly every test promoter is in iPro-MP. This fits
  a shared upstream source of curated promoters or TSS (F-110, hypothesis).
- **Same organism under another name.** The *Anabaena* hits come from iPro-MP
  species 13, *Nostoc* sp. PCC 7120, the strain also designated *Anabaena* sp.
  PCC 7120. Name-based matching of organisms across studies would miss it.
- **Close relatives.** S. Typhimurium and *K. pneumoniae* hits come mainly from
  iPro-MP *E. coli* K-12 and *Shigella flexneri*. Conserved enterobacterial
  promoters are a plausible cause (F-111, hypothesis).
- **Conservation, not shared records, for mouse.** GUE is human-only, so the
  mouse hits are cross-species sequence conservation of promoter regions
  (F-112, hypothesis). Conservation is a real biological signal, but it still
  makes a human-trained model's mouse test performance partly recall of human
  sequence.
- **Negatives.** The *E. coli* negative overlap (26.7%) is consistent with both
  studies sampling non-promoters from the same K-12 genome. It is not evidence
  of mislabelling.

## 3. Consequences

1. **Released weights cannot be evaluated on these test sets.** iPro-MP's
   per-species weights, and any DNABERT or EDEN checkpoint fine-tuned on GUE,
   have seen most positives of the affected sets (F-107). Their output there
   measures recall of training data.
2. **Pretraining and transfer.** The same applies to any use of these resources
   as pretraining, auxiliary or augmentation data for a model later tested on
   the affected sets.
3. **Published cross-study comparisons.** A study that reports a method trained
   on one benchmark and tested on another, or compares released models across
   benchmarks, inherits the overlap without needing their splits. The direction
   of the bias is the same as in the CNNProm finding: inflated sensitivity
   here, since the leak is on positives (F-113, hypothesis).
4. **Dataset independence.** The dependency manifest treats CDBProm and CNNProm
   datasets as separate sources. Shared promoters mean some cross-source pairs
   (*E. coli*, *B. subtilis*) may not be independent units for cross-dataset
   inference. This must be checked against `configs/dataset_dependency_manifest_v2.yaml`.
5. **What remains valid.** Training every baseline from scratch on the
   project's own training partition is unaffected. So is a fidelity check run
   on a method's own published split, since it never touches our test sets.
   Unsupervised DNABERT pretraining on the human genome is a separate exposure,
   not measured here.

## 4. Proposed methodology

The two findings together suggest an audit that existing benchmarks do not
perform: dependence must be checked not only within one dataset's train/test
split, but against every external resource a model has seen.

1. **External-resource register.** Before a baseline is used, list every
   dataset behind its pretraining, fine-tuning and released weights, with
   acquisition records and hashes.
2. **Cross-resource alignment audit.** Search each test set against each
   registered resource with the F-084 criterion. Report affected records per
   class. This extends `specs/homology_grouping_protocol.md` from one dataset
   to the union of resources.
3. **Exclusion or stratified reporting.** A released checkpoint is used on a
   test set only if the audit finds no material overlap. Otherwise, either
   train from scratch under the common protocol, or report the affected and
   unaffected test records separately.
4. **Organism identity by accession, not name.** Match organisms across
   studies by assembly or strain identifier, as done for *Nostoc*/*Anabaena*.
5. **Cross-source dependency clusters.** Feed shared-record evidence into the
   dataset dependency manifest so that cross-dataset tests do not count
   dependent datasets twice.

**Testable prediction.** If overlap inflates released-model performance, then
on the affected sets a released iPro-MP checkpoint scores higher on the
overlapping test positives than on the non-overlapping ones, and higher than
the same architecture trained from scratch on our training partition. Both
comparisons are exploratory and must not influence model selection.

## 5. Scope and limits

- 81-nt regenerated-v3 windows; other windows may change the counts.
- Identity ≥80% is a dependence criterion, not proof of a shared source record.
  The exact-identity counts (F-106) are the conservative figure.
- GUE was searched with query coverage only (`--cov-mode 2`), because its
  windows are 300 and 70 nt.
- DNABERT's genome pretraining, EDEN's own data beyond GUE, and CNNProm's
  Softberry server were not audited.
- The upstream source of the shared promoters (F-110) is not established.

## 6. External-resource register

Item 1 of section 4, opened 2026-12-07 after decision M-2 (R-805). One entry per external
resource behind the weights of a model this project runs. The tier of each use follows the
pretrained-weights rule of M-2 (`specs/external_baselines_proposal.md`, section 9a):
A barred, B allowed and registered, C allowed only as a flagged, separate reading.

### 6.1 DNABERT-6 (`zhihan1996/DNA_bert_6`)

- **Used by.** The frozen-encoder capsule head ablation
  (`specs/pretrained_encoder_capsule_head_proposal.md`) as a frozen encoder, and
  `ipro_mp_retrained` (G4) as the starting weights of fine-tuning.
- **Weights.** Hugging Face revision `c56e67ea5827e0ddc67ef059addcf71569b1216e` (last
  modified 2025-06-30). The copy cached on homegpu01 for the dry run (R-799) is that
  revision. SHA-256 of its files:

  | File | Bytes | SHA-256 |
  | --- | --- | --- |
  | `pytorch_model.bin` | 359,199,902 | `e1688c3a3f881daff02a42b487e04612c4ec9ef33f1f02fa5f4e67d7b9865ca9` |
  | `config.json` | 1,445 | `4263c6ae1df85a5d119bad7636a0a7701c17ad2bdd110a3bbbc801a5c5e6bd88` |
  | `vocab.txt` | 28,703 | `d8f61c247fc10f9b8c7f6baf4d31876f30076d4aaf9f31ff47b9e68badd62e61` |
  | `tokenizer_config.json` | 40 | `ec70da9a619641c3b56e62cb949b8a07f2fdafdb8389b2c72649fb235a5580b3` |
  | `special_tokens_map.json` | 112 | `303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3` |

- **Pretraining.** Masked-language modelling on the human reference genome, without
  labels (Ji et al., 2021). No fine-tuning is part of these weights.
- **Exposure.**
  - **Tier B** for the 36 prokaryotic datasets: a human genome cannot hold their records.
  - **Tier C** for the human sets of the 251-nt arm, whose windows are re-read from hg38.
  - The mouse and *Arabidopsis* sets of that arm are tier B. Mouse windows are
    conserved with human ones (F-112), so their reports name this.
- **License.** The model card declares none (Hugging Face API, 2026-12-07).
- **Audit.** No alignment is needed for tier B. Tier C is fixed by assembly, so no
  alignment is needed either.

### 6.2 DNABERT-2 (`zhihan1996/DNABERT-2-117M`)

- **Used by.** `dnabert2_ft` (G4), fine-tuned from these weights.
- **Weights.** Hugging Face revision `7bce263b15377fc15361f52cfab88f8b586abda0` (last
  modified 2025-06-30). Not downloaded; file hashes are added when it is.
- **Pretraining.** Masked-language modelling without labels on a multi-species corpus:
  135 species, 32.49 billion nucleotides, 100 of the species bacteria (Zhou et al., 2024,
  Table 11). The corpus is listed by name only, with no accession or assembly.
- **Corpus availability.** The repository README and issue #100 link a Google Drive file.
  On 2026-12-07 it answered HTTP 401 without a sign-in, so it was not read (R-804).
- **Exposure.** By genus (M-2, section 9a):
  - **Tier C**, 15 datasets: those of *Sinorhizobium*, *Salmonella*, *Pseudomonas* (2),
    *Bacillus* (3), *Staphylococcus* (2), *Streptomyces*, *E. coli* (2), *Shigella*,
    *Klebsiella* and *Xanthomonas*.
  - **Tier B**, the other 21.
  - The corpus also holds the human and mouse genomes, so the human and mouse sets of the
    251-nt arm are tier C as well.
- **License.** The repository is Apache-2.0; the model card declares no license (Hugging
  Face API, 2026-12-07). Still to settle before `dnabert2_ft` runs.
- **Audit.** None possible while the corpus cannot be read. A tier-C dataset moves to tier
  B only by an alignment of its test windows against a readable corpus.

### 6.3 Resources audited before the register

Released iPro-MP weights and training split (F-185) and the GUE promoter sets (F-109) are
tier A on the affected test sets and are not used (section 3).

## 7. References

- Ji, Y. et al. (2021). DNABERT: pre-trained bidirectional encoder
  representations from Transformers model for DNA-language in genome.
  *Bioinformatics* 37(15):2112–2120. doi:10.1093/bioinformatics/btab083
- Kapoor, S. and Narayanan, A. (2023). Leakage and the reproducibility crisis
  in machine-learning-based science. *Patterns* 4(9):100804.
  doi:10.1016/j.patter.2023.100804
- Su, W. et al. (2025). iPro-MP: a BERT-based model to predict multiple
  prokaryotic promoters. *Genome Biology* 26(1):353.
  doi:10.1186/s13059-025-03819-9 (`su2025ipro`).
- Zabihi et al. (2026). EDEN: multiscale expected density of nucleotide
  encoding for enhanced DNA sequence classification with hybrid deep learning.
  *BMC Bioinformatics* 27:40. doi:10.1186/s12859-026-06367-6
- Zhou, Z. et al. (2024). DNABERT-2: efficient foundation model and benchmark
  for multi-species genome. *ICLR 2024*. arXiv:2306.15006
