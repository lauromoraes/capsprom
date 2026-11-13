# Bhandari Reconstructed Condition: Stage A Diagnosis

Stage A of the plan that takes the Bhandari collections to an eligibility
decision as a **reconstructed** (`recon`) condition with genomic negative
controls, in a **secondary family** outside the confirmatory family. Log R-119;
findings F-164 to F-166.

Diagnosis only. No mapping, build, audit, or training ran. No partition exists
for these datasets, so no test record was opened, and no model output was read.
No contract was created or changed. The only computation was a read-only count
over the canonical tables and one reference annotation table (§6).

## 1. Collections

| Collection | Contract | Records | 1,000 nt | Strict DNA | Unique sequences | Unique 251-nt crops (idx 500..750) | Headers | Mean GC | Verified organism / assembly |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| `bhandari-human` | `can-v1` | 61,546 | 61,516 | 61,488 | 34,969 | 34,289 | UCSC `range`, strand, `hg38`, RefSeq `accession.version` (NM 47,447, NR 14,086, YP 13) | 56.1% | *H. sapiens* hg38; all records recreated from header coordinates (F-073) |
| `bhandari-nominal-plant` | `can-v1` | 106,520 | 106,515 | 106,463 | 74,450 | 74,161 | as above, `mm10` (XM 46,173, NM 29,903, XR 25,455, NR 4,976, NP 13) | 52.2% | *M. musculus* mm10 (F-063, F-073); never a plant set |
| `bhandari-yeast` | `can-v1` | 6,125 | 6,122 | 6,125 | 6,045 | 6,010 | as above, `sacCer3` (NM 5,983, NR 123, NP 19) | 38.5% | *S. cerevisiae* sacCer3 (F-073) |
| `bhandari-history-arabidopsis` | `bh-can-v1` | 41,671 | 41,668 | 41,644 | 37,960 | 37,871 | label only, no coordinates | 35.3% | *A. thaliana*: 41,594 exact in TAIR10.1, 77 in Y08501.2 (F-066, F-074) |
| `bhandari-history-human` | `bh-can-v1` | 61,546 | — | — | — | — | label only | — | same sequence multiset as `bhandari-human` (F-065) |
| `bhandari-history-yeast` | `bh-can-v1` | 6,125 | — | — | — | — | label only | — | same multiset as `bhandari-yeast` (F-065) |
| `bhandari-human-random-genomic` | `can-v1` | 593 | 587 | 569 | 519 | 512 | contig name only (`chrM MT`, `KI270762.1 …`), no coordinates or strand | 40.8% | not verified; external test negatives of the authors |

Contig classes of the header loci: Human 55,925 primary, **5,596 on hg38
`_alt` haplotypes**, 12 `_random`, 13 `chrUn` (F-165). Mouse 106,349 primary,
164 `_random`, 7 `chrUn`. Yeast all on the 17 nuclear chromosomes plus `chrM`.

Window anchor (index 700, 0-based, `-700..+299`):

- Human: TSS verified against the exact RefSeq version for 58,816 records;
  2,715 untestable, 4 contradict, 11 on another chromosome (F-055, F-056).
- Mouse: verified for 46,817; 59,692 untestable, mostly predicted `XM`/`XR`
  models (F-056).
- *A. thaliana*: index 700 is a TAIR10 transcript 5' end for 41,539 of 41,591
  evaluated windows (F-077).
- Yeast: index 700 is the transcript start of sacCer3 `ncbiRefSeq` for all
  6,125 (F-047), but **every coding transcript in that table starts at its
  start codon** (F-164). The yeast windows are anchored on the ATG, not on a
  TSS.

## 2. What exists already (R-018 to R-026, R-060)

| Item | Status | Record |
| --- | --- | --- |
| Coordinate convention `range=chr:a-b`, 1-based closed, reverse complement on `-` | verified | F-041 |
| Full recreation of Human, Yeast, nominal Plant from header coordinates | 174,191 of 174,191 identical | F-073 |
| *A. thaliana* exact location (scratch loci, not a contract) | 41,183 single-locus, 411 multi-locus, 77 on Y08501.2 | F-066, F-074; ignored `data/interim/bhandari_history/arabidopsis_loci.json` |
| TSS checks | see §1 | F-047, F-055, F-056, F-077 |
| Duplicates and genomic overlap | Human 43%, Mouse 30% within-class duplicates; *A. thaliana* 17,170 unique windows overlap another by ≥ 1 bp | F-014, F-081, F-082 |
| Data conditions and identifiers | `bhandari-<organism_slug>-reconstructed-v1` planned for mouse and *A. thaliana* | `specs/dataset_condition_policy.md`; `docs/bhandari_nominal_plant_assessment.md` §5 |
| Shuffle negatives | out of the definitive runs except Bhandari workflows whose source design is a shuffle | R-060 |
| Leakage-controlled Human shuffle set (81 nt, seed 42) | built; it is the development dataset of evaluation protocols v1 to v5 | `docs/bhandari_leakage_controlled_processing.md`; F-166 |

The `recon` model to follow is the eukaryotic CNNProm stream (R-109 to R-117):
exact loci (B2), every-locus genomic-overlap edges, ledger per record,
independent audit. Unlike CNNProm, Bhandari has **no native negatives**, so
every Bhandari `recon` dataset needs a control panel built by the project.

## 3. Gaps by criterion

Status per candidate organism. **ok**: evidence exists. **gap**: evidence
missing, closable in a named stage. **block**: a defect that needs an owner
decision before the stage can start.

| Criterion | Human (hg38) | Mouse (mm10) | *A. thaliana* (TAIR10) | Yeast (sacCer3) | Closing stage |
| --- | --- | --- | --- | --- | --- |
| E1 pair contract | gap: no negatives, no pair | gap | gap | gap | C, D |
| E2 DNA alphabet | 58 records non-ACGT | 57 | 27 | ok | D (ledger) |
| E3 cross-label collisions | gap: controls not built | gap | gap | gap | D |
| E4 exact duplicates | 27,227 duplicate 251-nt crops | 32,354 | 3,797 | 112 | D (ledger) |
| E5 train/test overlap | gap | gap | gap | gap | D |
| E6 / R1 class construction | positives: RefSeq TSS, verified for 95.6%; negatives: none | positives verified for 44.0%; untestable `XM`/`XR` majority | verified for 99.7% on TAIR10 | **block**: anchor is the start codon (F-164) | B (admission rule), C, E (manual review) |
| R2 labels independent of strand | gap: controls not built | gap | gap | gap | C, E |
| E7 / R3 organism by accession | ok (F-073) | ok as mouse (F-063, F-073) | ok (F-066, F-074) | ok (F-073) | — |
| E8 declared window length | 30 short windows | 5 | 3 | 3 | B, D (excluded unless the 251-nt window fits) |
| E9 documented crop anchor | ok where TSS verified | ok where verified | ok on TAIR10 | **block** (F-164) | B |
| E10 / R6 similarity-safe split | gap; 5,596 `_alt` records may duplicate primary loci (F-165) | gap | gap; dense overlap (F-082) | gap | B (loci), D (grouping v2 + audit) |
| E11 dependence | gap: vs CNNProm Human/Mouse (EPD), GraphPro Human/Mouse, EPD 128 | gap | gap: vs CNNProm *Arabidopsis* | gap | E |
| E12 external resources | not applicable unless a pretrained baseline is evaluated | — | — | — | E (note only) |
| R4 new immutable build and ledger | gap | gap | gap | gap | D |
| R5 exact integrity repeated | gap | gap | gap | gap | D |
| R7 distributions, dependence, licence, archive | gap; development exposure (F-166) | gap | gap | gap | E |

Further gaps outside the criteria table:

- **Unique placement is not measured.** Header coordinates prove that each
  sequence occurs at the named locus, not that it occurs only there. The
  exact both-strand search of stage B is still needed for every organism.
- **No complete TSS inventory is frozen** for the control exclusion set. The
  acquired annotations are hg38 `ncbiRefSeqCurated` and NCBI AR 109 (human),
  mm10 `ncbiRefSeq` and AR 108 (mouse), TAIR10 Ensembl Plants 31 and the
  TAIR10.1 RefSeq GFFs (*A. thaliana*), sacCer3 `ncbiRefSeq` (yeast, which has
  no TSS). No EPD file is to be downloaded (DE3 of R-109 for CNNProm; to be
  confirmed for Bhandari).
- **CDS controls are out of scope for eukaryotes in version 1** of
  `specs/cds_negative_control_protocol.md`: 251-nt windows cross exon-intron
  boundaries. Yeast is the exception in practice (few introns), but a successor
  protocol is needed in any case.
- **`bhandari-human-random-genomic` cannot serve as controls**: 593 records,
  no coordinates or strand, 24 non-ACGT, mean GC 40.8% against 56.1% for the
  positives.
- **Licence.** No licence file is recorded for the Bhandari Drive folder or
  repository. In `recon`, every row is read from the reference assembly, so
  the Bhandari release contributes coordinates and selection, not sequence.
  The terms of UCSC hg38/mm10/sacCer3, NCBI RefSeq, and TAIR10 still have to be
  read before any derivative is published (stage E).
- **Contract numbering.** The CNNProm eukaryotic stream holds
  `reference_coordinate_mapping_v5`, `homology_grouping_v3`, and
  `grouped_domain_window_build_v4`; the iPro-MP stream (R-118) takes the next
  generic numbers. Generic successors for Bhandari would collide.

## 4. Proposed decisions (stage A, owner)

| ID | Proposal | Alternative |
| --- | --- | --- |
| BA-1 | Scope: Human, Mouse, *A. thaliana* as one `recon` dataset each. Yeast decided by BA-2. | Fewer organisms. |
| BA-2 | Yeast **excluded** from this family: its positives are ATG-anchored (F-164), so R1 fails without an independent yeast TSS map, which would be a new download. | Keep yeast as an "ATG-anchored upstream region" task with its own label; or acquire a yeast TSS map (source, size, and licence to be presented first). |
| BA-3 | Positive sources: Drive `bhandari-human` and `bhandari-nominal-plant` (header coordinates); `bhandari-history-arabidopsis` for *A. thaliana*. History Human and Yeast are not used (duplicates of the Drive multisets). | — |
| BA-4 | Admission of positives (R1): only records whose TSS is verified against a declared annotation: exact `accession.version` match (F-055) for Human and Mouse; a TAIR10 Ensembl 31 transcript 5' end (F-077) for *A. thaliana*. Untestable records are excluded and counted. Mouse falls to at most 46,817 records before deduplication. | Admit every record placed uniquely, with TSS status as a stratum. |
| BA-5 | Assembly frame for stage B: search the full analysis set of each assembly, but admit only positives whose header locus is on a primary chromosome (chr1–22/19, X, Y; `chrM` declared separately). `_alt`, `_fix`, `_random`, and `chrUn` records are excluded and counted (F-165). *A. thaliana*: TAIR10.1 nuclear and chloroplast; the 77 Y08501.2 records excluded (another sequence frame). | Map alt-haplotype hits back to the primary locus. |
| BA-6 | Gate of stage B, fixed before it runs: per organism, at least 90% of admitted strict-DNA positives with exactly one exact locus, and at least 5,000 unique 251-nt positives after exclusions. Multi-locus positives (identical copies) are admitted as in DG2 of R-116, with every locus in the exclusion set and in the overlap edges. | Another threshold. |
| BA-7 | Window: re-extract 251 nt (−200..+50) from the assembly at the verified TSS on the record strand. A record whose 251-nt window does not fit on its contig is excluded. The 1,000-nt release is never cropped in `recon`. | — |
| BA-8 | Negatives: one `genomic_gc_matched` control per positive, following the CNNProm *E. coli* pilot (R-064, R-066): same assembly and strand, nearest-GC-first with a hard ceiling, exclusion radius `r = 250` both strands (R-036) around every TSS of the declared annotation plus every positive locus, no overlap between controls, strict DNA, no identity with any positive or control in either orientation, pair indivisible. Ceiling proposed at ±12 G/C bases (≈5% of 251 nt, the same fraction as ±4 at 81 nt). CDS controls deferred. | Add a CDS panel through a successor CDS protocol. |
| BA-9 | Control placement: same chromosome as the positive; soft-masked (repeat) fraction recorded per window as a diagnostic, not matched. | Match repeat fraction as a second caliper. |
| BA-10 | Identities: `bhandari-homo_sapiens-reconstructed-v1`, `bhandari-mus_musculus-reconstructed-v1`, `bhandari-arabidopsis_thaliana-reconstructed-v1`, each with `source_designation`, `verified_organism`, `designation_conflict` (Mouse: conflict F-063). | — |
| BA-11 | Development exposure (F-166): Human stays in the family with a declared limitation, reported per dataset and left out of any family-level summary test. | Exclude Human from the family. |
| BA-12 | `bhandari-human-random-genomic` is not used; kept as provenance. | — |
| BA-13 | Source-specific contract names to avoid collisions: `bhandari_coordinate_mapping_v1`, `bhandari_genomic_control_v1`, `bhandari_reconstructed_build_v1`, `bhandari_reconstructed_build_audit_v1`; `homology_grouping_v2` unchanged (exact loci only). The eligibility manifest number is set when stage F starts. | Generic numbering. |
| BA-14 | No new download for Human, Mouse, *A. thaliana*. No EPD download (as DE3). | — |
| BA-15 | Inference: within-dataset only; the family has at most 3 datasets and they are expected to depend on CNNProm and EPD (stage E). | — |

## 5. Plan after approval

- **B.** Contract `bhandari_coordinate_mapping_v1` (gate false): exact
  full-length search on both strands of hg38, mm10, TAIR10.1 for the
  admitted positives; agreement of the found locus with the header (Human,
  Mouse) or with the TAIR10 transcript (*A. thaliana*); report unique, multi-
  locus, conflict, and not found per organism against the BA-6 gate. Run only
  on authorization.
- **C.** Control contract per organism with the capacity count before any
  build.
- **D, E, F** as in the task brief.

## 5a. Control capacity evidence (R-127)

| Organism | Unique positives | Genomic: 1:1 at ±12 G/C | Genomic: 1:1 at ±4 | Coding exon: 1:1 at ±12 | CpG at equal GC (pos / genome, GC ≥ 65%) |
| --- | ---: | ---: | ---: | ---: | --- |
| Human | 34,266 | 100% | 100% | 89.3% (all coding space used) | 28 / 21 |
| Mouse | 74,146 | 100% | 96.9% | 45.6% | 27 / 24 |
| *A. thaliana* | 37,855 | 100% | 100% | 61.5% (AT-rich lost) | — |
| Yeast | 6,010 | 100% | 99.9% | 99.9% | — (non-coding only: 66–85%, F-167) |

Reading (F-168 to F-170): the genomic GC-matched panel is feasible for all three
proposed organisms and stays the primary control (BA-8). A coding-exon panel is
not a 1:1 condition in mammals or *A. thaliana*; at most a subsampled
sensitivity panel. The residual CpG gap and the positive-unlabeled risk in the
high-GC stratum are the main threats to the genomic panel; stage C should add a
CpG diagnostic (or second caliper) and a GC-stratified report.

## 6. Reproduction of the stage A counts

Read-only script outside the repository,
`bhandari_inventory.py` (SHA-256 `13670507…`), run in WSL with the project
environment on commit `4a5a23d`; it writes nothing. Inputs:

| File | SHA-256 |
| --- | --- |
| `configs/source_canonicalization_v1.yaml` | `eb5460a0…` |
| `can-v1` canonical manifest | `9fe13870…` |
| `configs/bhandari_history_canonicalization_v1.yaml` | `154e24e5…` |
| `bh-can-v1` canonical manifest | `34b75ea4…` |
| `bhandari-human.csv.gz` | `b4fc09fc…` |
| `bhandari-nominal-plant.csv.gz` | `a32e0adf…` |
| `bhandari-yeast.csv.gz` | `319eb5b9…` |
| `bhandari-human-random-genomic.csv.gz` | `29ee6afd…` |
| `bhandari-history-arabidopsis.csv.gz` | `4d95d569…` |
| `bhandari-history-human.csv.gz` | `e2c54699…` |
| `bhandari-history-yeast.csv.gz` | `908b4d7c…` |
| sacCer3 `ncbiRefSeq.txt.gz` (`ref-acq-v1`) | `1532a7a2…` |

F-164 was counted with `awk` over the genePred table: 6,125 transcripts, 123
non-coding, and `txStart == cdsStart` on `+` (3,031) and `txEnd == cdsEnd` on
`-` (2,971) for all 6,002 coding ones.
