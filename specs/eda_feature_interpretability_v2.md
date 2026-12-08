# EDA of the Eligible Scope (version 2)

Status: approved by the project owner on 2026-12-08; execution needs a release. Supersedes `specs/eda_feature_interpretability.md`
(sha256 `3d090f31be34f22806922fa4f9f9fb3ffa1608c43afbe202f70cf70fc1020696`) for every
analysis meant for the thesis. Version 1 and its outputs under `outputs/eda/` stay as
historical records of the earlier data scope.

## Purpose

Characterize the datasets that the thesis analyzes, before any reading of model results,
so that the data chapter can show the problems the protocol answers: what a trivial
reader of composition already separates, how redundant the records are, and how much the
datasets differ. Requested through thesis review findings R36, R37 and R39
(2026-12-08).

The analysis is descriptive. It trains no model, selects no feature, and its outputs may
not inform any model, feature, or hyperparameter choice of a confirmatory experiment.

## Scope

| Set | Datasets | Identity | Pinned by |
| --- | --- | --- | --- |
| Published prokaryotic | 36 (13 CDBProm and CNNProm, 23 iPro-MP) | `<collection>.orig-common-v1` | eligibility manifests v4 and v5 |
| Reconstructed prokaryotic | 36 | `<dataset>.recon-genomic-v3` | `configs/prokaryotic_recon_training_v1.yaml` |
| Eukaryotic | 5 | orig build v5 and reconstructed v3 | `configs/eukaryotic_evaluation_protocol_v1.yaml` |

Each row keeps its analysis scope (primary or sensitivity) and its dependency cluster
(`configs/dataset_dependency_manifest_v5.yaml`).

## Partition policy

- Every sequence-content statistic uses only records whose partition is not `test`.
- Test records contribute only to record counts and to group membership counts, which are
  construction metadata already reported by each build ledger. No test sequence is read
  for its content.
- This relaxes the rule of the E. coli panel analysis (R-076), where test records entered
  only the record counts. The owner accepted the relaxation on 2026-12-08.

## Analyses

**A. Positional profile of the promoters.** Prokaryotic published identities, positives
only, pooled by source. Base frequency and information content (bits) at each position
from $-60$ to $+20$; best match to the $-10$ (TATAAT, $-15$ to $-5$) and $-35$ (TTGACA,
$-40$ to $-30$) consensus, in mismatches, for positives and negatives.

**B. Composition shortcuts.** Per dataset and class, published and reconstructed
identities side by side: GC fraction, and the fraction of the window inside an annotated
coding sequence of the dataset's assembly, read from the GFF annotation of every
assembly (owner decision, 2026-12-08). The separation that each covariate alone
reaches is the AUROC of the raw covariate (a rank statistic; nothing is fitted). For the
eukaryotic sets, GC fraction and CpG observed-to-expected ratio by class.

**C. Redundancy.** Per dataset, the distribution of homology-group sizes and the fraction
of records in groups of more than one record. From the group sizes alone, the expected
fraction of test records that would have a homologous training record under a random
80/20 split by record. This describes structure only; the score inflation that such a
split causes is measured by the leakage inflation study
(`specs/leakage_inflation_study_proposal.md`, level B), not here.

**D. Heterogeneity.** Per dataset and per dependency cluster: training size, class ratio,
and mean GC fraction by class.

**E. Recurrent 3-mers.** The count behind the earlier thesis figure, repeated on the
training partitions of the 36 published prokaryotic identities: per dataset, the 25
3-mers with the largest absolute promoter-minus-non-promoter frequency difference, with
the sign of each.

## Not in scope

Physicochemical profiles, projections (PCA, t-SNE), sampling, any model, and any test
content.

## Outputs

One CSV per analysis and a short report with the hashes of every input, under the output
directory of the config. Thesis figures follow `specs/thesis_figure_spec.md` in a later
step and are shown as drafts before insertion.

## Execution

CPU only, on bioserver04 (owner decision 2026-12-05). RegulonDB-derived rows may be sent
there for this analysis (owner decision 2026-12-08); the transfer is recorded in the
research log and in the release. Inputs are checked against the pinned build manifests
before any statistic is computed; a mismatch stops the run.
