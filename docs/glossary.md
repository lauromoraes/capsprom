# Glossary of Project Codes

Internal codes stay as stable identifiers: they appear in versioned contracts, state paths,
hashes, and MLflow runs, so they are never renamed. This file gives each one a readable name.
Definitions live in the cited spec; this page only translates. Thesis wording follows [nomenclature.md](nomenclature.md).

**Usage rule.** In chat, reports, and notes, write the readable name first and the code in
parentheses on first mention, e.g. "the stem normalization pilot (N0, F1)". The thesis uses
readable names only; codes appear only in its traceability appendix.

## Model groups (`specs/modeling_methodology.md`)

| Code | Readable name | Meaning |
| --- | --- | --- |
| G0 | Classical baselines | Logistic regression and XGBoost on k-mer and GC features, grid-tuned per dataset |
| G1 | CNNProm | CNNProm architecture as published, reimplemented and not tuned |
| G2a | Parameter-matched CNN | A CNN derived from the CapsProm lock with the same stem and parameter count (rule D3) |
| G2b | Tuned CNN | A CNN in the CNNProm family searched under the same budget; revived as the global CNN of E16 (M-19) |
| G3 | Tuned CapsProm | CapsProm searched per dataset over the frozen space |
| lock | Selected configuration | The configuration a search locks for a dataset |

## Experiments (`specs/modeling_methodology.md`, experiment matrix)

Thesis numbering (Table `tab:protocol-experiments`, chapter 7): E1 → Experiment 1, E3 with E2 → 2, E4 → 3, E5 → 4, E8 → 5, E9 → 6, E10 → 7, E11 → 8, E6 → 9, E7 → 10, E15 with E16 → 11, E12 → 12, E13 → 13. E0 and the pilots are preliminary studies without a number; E14 is future work.

| Code | Readable name | Question |
| --- | --- | --- |
| E0 | E. coli pilot replication | Does the pipeline reproduce pilot hypotheses H1 to H4? |
| E1 | Classical baselines | What does the cheap classical floor reach, and at what cost? |
| E2 | CapsProm screening | Which CapsProm axes matter, and in which ranges? |
| E3 | CapsProm versus CNNProm, local (primary) | Does tuned CapsProm beat published CNNProm per dataset? |
| E4 | Capsules beyond the stem | Does tuned CapsProm beat the matched CNN? |
| E5 | Search gain and floor gain | What does the search buy over the reference, and over the classical floor? |
| E6 | Cross-organism transfer (primary) | Does data from other organisms help beyond the target's own? |
| E7 | Leave-one-cluster-out evaluation | Does a pretrained model hold on an unseen cluster? |
| E8 | Routing ablation | Is routing by agreement doing work (dynamic against uniform)? |
| E9 | Token representation | Does a learned or physicochemical representation help? |
| E10 | Second input and fusion | Does a second input help, and does the fusion point matter? |
| E11 | Substitution sensitivity | Where does each model look along the window? |
| E12 | Cross-study scoring | Does a model trained on one study hold on another of the same organism? |
| E13 | 251-nt eukaryotic windows | Do the conclusions hold at 251 nt? |
| E14 | Contextual and later models | How do DNA-BERT and later capsule variants compare? |
| E15 | Global CapsProm | Does one CapsProm configuration serve every organism (`recon`)? |
| E16 | Global CNN | What does a searched CNN reach on every organism under the same budget? |

## Pilots

| Code | Readable name | Spec |
| --- | --- | --- |
| Pilot P | Representation and fusion pilot (arms A0 to A6) | `specs/modeling_methodology.md` |
| Pilot Q | Efficient-CapsNet routing pilot (arms Q0 to Q4, Q3m) | `specs/modeling_methodology.md` |
| Pilot R | Reverse-complement equivariance pilot | `specs/modeling_methodology.md` |
| Pilot S | Corrected Efficient-CapsNet routing pilot (S1 mean-scaled sum, S2 attention pooling) | `specs/modeling_methodology.md` |
| Stem normalization pilot | Arms R0 (lock as is), N0 (fixed-scale stem normalization), F1 (bounded vote sum), N0 + F1 | `specs/capsule_stem_normalization_proposal.md` |
| F1 to F5 | Candidate fixes for capsule collapse | `specs/capsule_collapse_investigation_proposal.md` |

## Inputs (`specs/modeling_methodology.md`, representations)

| Code | Readable name |
| --- | --- |
| R1 | One-hot sequence |
| R2a, R2b | Learned token embedding (per base, per k-mer) |
| R3a | Dinucleotide physicochemical profile |
| R4a, R4b | k-mer frequencies; GC content and skew |

## Data identities

| Code | Readable name |
| --- | --- |
| `recon` | Reconstructed datasets with genomic GC-matched negatives (36 builds) |
| `orig-common-v1` | Published datasets, common scope |
| canonical-v3 | Legacy harmonized datasets (18 datasets); historical, not confirmatory |
| C, pool(C), E(C) | Organism cluster; the training pool outside it; its exclusion ledger |

## Record prefixes

| Prefix | Meaning | Where |
| --- | --- | --- |
| R-nnn | Research log entry | `docs/provenance/research_log.md` |
| F-nnn | Finding | `docs/provenance/findings_register.md` |
| M-nn | Methodology decision | `specs/modeling_methodology.md` |
| DEP-n | Data dependency for modeling | `specs/modeling_methodology.md` |
| D3 | Matching rule for the matched CNN (parameter tolerance) | `specs/modeling_methodology.md` |
| H1 to H4 | E. coli pilot hypotheses | `specs/modeling_methodology.md` |
| vN in a file name | Contract version; a new version means a new contract and state path | `configs/` |
