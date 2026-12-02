# Evaluation protocol for the 251 nt eukaryotic datasets

Status: approved by the project owner on 2026-11-23 (R-260); drafted in R-259. The owner fixed the design choices below in
the session of 2026-11-23, before any eukaryotic model was trained on these builds and
before any test result exists. This document authorizes no build, run, release, or gate.
The machine-readable contract is `configs/eukaryotic_evaluation_protocol_v1.yaml`.

It closes the protocol part of DEP-5 of `specs/modeling_methodology.md`. R-163 decided
that the eukaryotic datasets get the same design as the prokaryotic stream, in their own
protocol, kept apart from the prokaryotic domain.

## 1. Scope

- **Datasets.** The five CNNProm eukaryotic datasets in 251 nt windows (−200..+50, TSS at
  index 200; `specs/sequence_window_policy.md`):
  - Human non-TATA;
  - Mouse non-TATA;
  - Mouse TATA;
  - *Arabidopsis* TATA;
  - *Arabidopsis* non-TATA.
- **Domain.** Eukaryotic only. Nothing here is pooled with, transferred to, or compared
  inferentially with the 81 nt prokaryotic datasets (R-163).
- **Status of results.** Descriptive only. Three organisms give three dependency clusters,
  below the 10-cluster minimum of R-121. No result enters a Holm family or carries a
  confirmatory p-value.

## 2. Identities

| Identity | Build | Role |
| --- | --- | --- |
| `<collection_id>-reconstructed-v3` | `configs/cnnprom_eukaryotic_reconstructed_build_v3.yaml` (R-171) | **Primary reading.** Both classes re-read from hg38, mm10, or TAIR10, so positives and negatives share one provenance |
| `<collection_id>.orig-common-v1` | `configs/grouped_domain_window_build_v5.yaml` (R-137) | Beside the primary reading, on matched records. The released negatives reproduce 1990s GenBank clones and the positives the reference (F-162). The gap between the two measures how much a model uses that provenance asymmetry |
| `<collection_id>.genomic-gc-matched-251-v1` (planned) | A new control build (section 5) | Positives of the reconstructed v3 build with one genomic GC-matched control each. Used in the pretraining sensitivity and as a descriptive local test panel |

- **Partitions.** Every identity inherits the per-record partitions of build v5 (test,
  train:0 to train:4), with zero edges across partitions. The reconstructed v3 build
  enforces this already (R-171). The control build must enforce it too.
- **Matched-record comparisons.** The reconstructed and orig panels are compared only on
  records present in both. The control panel is compared with the others only on shared
  positives (R-185 pattern).

## 3. Dependency clusters and cross-dataset exclusion

- **Clusters.** Three, one per organism: human; mouse (TATA and non-TATA); *Arabidopsis*
  (TATA and non-TATA). The TATA and non-TATA datasets of one organism share a genome and
  stay in one cluster.
- **Exclusion ledger.** A eukaryotic exclusion contract, the analogue of exclusion contract
  v3 (R-214 to R-221), is required before any pretraining:
  - It removes from each pool(C) every record linked to a test record of a target in C.
    Human and mouse orthologous promoters can align, so the human pool can carry a mouse
    test record and the reverse.
  - Edge types and thresholds follow homology grouping v4. The eukaryotic contract may
    change them only with a stated reason.
  - A residual test-dependence audit runs with a decision rule fixed before it runs, as in
    R-100 §6.

## 4. Settings

### 4.1 Local

One model per dataset, trained on its training partition and selected on its five inner
folds, then tested once on its test partition. This is the setting of R-149 at 251 nt.

### 4.2 Transfer (cluster-out pretraining and fine-tuning)

This follows the prokaryotic transfer design (R-180 to R-189, R-232). Only the changes
listed here apply:

- **Pools.** For a target in cluster C, the pool holds the training rows of the datasets
  in the other two clusters, after the eukaryotic exclusion ledger. Each pool therefore
  comes from two organisms. This limitation is reported with every transfer result.
- **Primary pool negatives.** The records of the reconstructed v3 build as they are.
  - The prokaryotic ban on source negatives in pools exists because each prokaryotic
    source uses its own construction rule (R-163). All five eukaryotic datasets come from
    CNNProm, which uses one rule: gene fragments after the first exon. So the label does
    not track the construction rule across pool members.
  - The gene-body confound (F-211) stays. It is measured by the references of section 7.
- **Sensitivity pool negatives.** The same pools, with each negative replaced by the
  genomic GC-matched controls of section 5:
  - same fine-tuning data and test panels as the primary pools;
  - read as a seed-paired descriptive comparison;
  - runs only after the control build and its audit pass.
- **Architecture.** The pretraining architecture follows each target's local lock (R-186).
- **Fine-tuning and final fit.** As in the prokaryotic transfer design.
- **Zero-shot.** The pretrained model may score the target's reconstructed v3 test
  partition without fine-tuning, as in R-185. This is inference only and descriptive.

## 5. Genomic GC-matched controls at 251 nt (new build, data stream)

This is a new build adapted from `specs/negative_control_protocol_v2.md`. It needs its own
versioned config, owner authorization, and an independent audit before any use. The
protocol fixes its outline. The build config fixes the exact values with a stated reason.

- **Pairing.** One control per positive of the reconstructed v3 build, on the same
  assembly (hg38, mm10, TAIR10), the same chromosome, and the same strand.
- **Exclusion set.** A margin around:
  - every positive locus of the five datasets on the same assembly;
  - every EPDnew TSS of the organism.
- **Blocked intervals.** Every reconstructed negative locus of the same assembly.
- **Matching.** A GC caliper and a forbidden identity with every positive of the five
  datasets, in both orientations.
- **Partitions.** Each control takes its positive's partition. The build replaces controls
  until no edge crosses a partition, controls included.
- **Reporting.** Losses by reason; the genic and non-genic fraction of controls (E1 of
  `specs/eukaryotic_annotation_covariates.md`); and the CpG observed/expected and
  soft-masked distributions of controls against positives.

## 6. Model groups

| Group | Model | Search | Role |
| --- | --- | --- | --- |
| G3 at 251 nt | CapsProm | Per-dataset TPE in a frozen 251 nt space (section 6.1) | Main model |
| G1 | `cnnprom_table2`, the Table 2 row of each dataset (`specs/cnnprom_published_architecture_baseline.md`) | None | Main comparator |
| G1 S1 | `cnnprom_usual` (200,21,2) on every dataset | None | Sensitivity, beside the Table 2 rows |
| G0 | Logistic regression and XGBoost on k-mer features | The G0 grid (M-6), on inner folds | Classical floor |
| References | Transcript-fraction and GC/CpG references (R-225) | None | Section 7 |

### 6.1 251 nt search space

- **Screening.** A Sobol range-finding screening at 251 nt, like E2, comes first.
  - It runs on the training partitions of the reconstructed v3 build only.
  - It uses selection seed 42 and inner fold 0.
  - Its result fixes the 251 nt ranges of the length-dependent axes: kernel sizes,
    primary-capsule geometry, and routing input size. The space is then frozen in a
    versioned contract.
- **Trial 0.** The 251 nt CapsProm reference (M-13) starts each search as trial 0.
- **Budget.** K trials per dataset, fixed after the screening from measured cost and
  before any test result. This is the M-18d pattern.
- **Lock.** Rule B of M-17: the smallest configuration within δ = 0.01 of the best inner
  MCC.

## 7. Training and inference rules

- **Seeds.** The ten run seeds of the seed policy; selection seed 42; bootstrap seed
  20260715; failed seeds reported, not replaced (R-121 rule 1).
- **Epoch and final-fit rule.** As in `configs/prokaryotic_orig_common_training_v2.yaml`:
  - lower median of the fold best epochs, or their max if the epoch-rule comparison
    (R-471) selects it;
  - maximum 50 epochs, patience 15;
  - final-fit strategy A primary, C as a sensitivity with no p-value.
- **Primary metric.** MCC at threshold 0.5, per panel, never on concatenated panels.
  AUROC is reported beside it.
- **Uncertainty.** A homology-group bootstrap CI per panel. Model differences are
  seed-paired medians with bootstrap CIs. There are no p-values.
- **Test use.** Each test partition is scored once per locked model, after the lock. Test
  results never select anything.

## 8. Reports on every 251 nt test panel

- The transcript-fraction and GC/CpG references, and the genic and non-genic positive
  split, of `specs/eukaryotic_annotation_covariates.md` (R-225).
- The reconstructed and orig panels on matched records; the control panel on shared
  positives.
- Local, transfer (primary and sensitivity pools), and zero-shot results, each per
  dataset, with the two-organism pool limitation.
- `cnnprom_table2` and `cnnprom_usual` as separate strata.

## 9. Work this protocol needs, each authorized separately

1. A eukaryotic eligibility manifest for the reconstructed v3 and orig v5 identities.
   Manifest v5 left this as an open owner decision.
2. A eukaryotic dependency manifest (three clusters) and the eukaryotic exclusion contract
   with its residual audit (section 3).
3. The 251 nt genomic GC-matched control build, its audit, and its admission to the
   eligibility manifest (section 5).
4. The 251 nt CapsProm reference contract (M-13).
5. The 251 nt screening contract and release, then the frozen 251 nt space with K.
6. A eukaryotic training contract (local), then a transfer contract after the local
   locks.
7. The execution gates of this protocol.

The build outputs stay on bioserver03 (R-171). Each step pins the hashes of the earlier
ones.
