# Annotation and sequence covariates for the 251 nt eukaryotic windows

Status: approved by the project owner on 2026-11-17 (R-225), before any test result exists.
This document authorizes no build, run, or gate. The eukaryotic protocol of R-163 (DEP-5)
does not exist yet. That protocol, and every eukaryotic training or evaluation contract
written under it, carries these reports.

## 1. Scope and reason

- **Datasets.** The five CNNProm eukaryotic datasets in their 251 nt windows (−200..+50):
  Human non-TATA, Mouse non-TATA, Mouse TATA, *Arabidopsis* TATA, and *Arabidopsis*
  non-TATA.
- **Identities.** The orig build v5 and the reconstructed build v3 (R-171).
- **Not covered.** The 81 nt prokaryotic windows. They follow
  `specs/negative_control_protocol_v2.md` §6 (R-211, R-223).
- **Confounds.** The negatives are gene fragments taken after the first exon, and the
  positives are EPDnew TSS windows. The class contrast therefore also separates gene body
  from promoter region, and in mammals CpG-island composition from gene-body composition.
- **Evidence.** F-211, measured on training partitions only, shows both confounds:
  - transcript-span fraction: AUROC 0.13 to 0.25;
  - GC and CpG observed/expected: AUROC 0.75 to 0.90, with GC inverted in *Arabidopsis*.

## 2. Covariates

Each window gets these values:

- **Transcript fraction (E1).** The fraction of its 251 bases inside any annotated
  transcript span, on either strand.
  - Annotations: hg38 `ncbiRefSeqCurated` and mm10 `ncbiRefSeq` (reference acquisition
    v1), and the TAIR10 RefSeq GTF, GCF_000001735.4 (v6).
  - A window is genic when at least 126 of its bases are inside a transcript span.
- **Sequence composition (E2).** GC fraction, and CpG observed/expected
  (CpG count × L / (C count × G count)), from the window sequence.
- **Descriptive only.**
  - The soft-masked repeat fraction, read from the reference twoBit (E3).
  - The exon fraction.

Records without a locus get E2 only. They are reported in an `unlocated` stratum. A record
with several loci is genic only if it is genic at every locus; otherwise it goes to a
`mixed` stratum, reported apart.

## 3. Reports

- **Transcript-fraction reference.** A one-feature logistic regression on the transcript
  fraction, fitted on training only.
- **Sequence-only reference.** A logistic regression on GC and CpG observed/expected,
  fitted on training only. It extends the GC-only reference of R-052.
- **Reporting.** Both references give MCC and AUROC beside every model on every 251 nt test
  panel, with a paired bootstrap on shared test indices.
- **Positive-side split.** On each panel, AUROC and recall at the model's chosen threshold
  are reported for two subsets:
  - genic positives against all negatives;
  - non-genic positives against all negatives.

  The fraction of genic positives is reported for each panel.
- **No genic and non-genic strata.** The window-level strata of R-211 are not used here. By
  construction almost every negative is genic (F-211: 4 of 14,515 Human negatives are
  not), so the non-genic stratum would be empty or below the size rule.
- **Distributions.** E3, the exon fraction, and the per-label distributions of every
  covariate are reported for each panel. In *Arabidopsis*, positives are more soft-masked
  than negatives (F-211). That is reported and not interpreted.
- **Small subsets.** A subset with fewer than 30 positives or 30 negatives in a panel is
  reported as counts only.

## 4. Status

- **Descriptive.** These results are outside any Holm family and carry no confirmatory
  p-value. They are never used to select a model, a threshold, or anything else.
- **Reading a model.** A model is read as learning promoter signal beyond annotation and
  composition only by its margin over both references.
- **Test records.** Computing the covariates reads only the identity, sequence, and
  coordinates of test records.
