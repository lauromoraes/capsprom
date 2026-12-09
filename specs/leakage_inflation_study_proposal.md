# Leakage Inflation Study (proposal)

Status: draft proposal; owner decision 2026-12-08: level B only ("Só B"). No contract, release, or run exists.
Requested by the project owner on 2026-12-08 to give the thesis direct evidence for
specific objective 1 (how the inherited datasets inflate measured performance).

## 1. Question

How much does train/test leakage raise the MCC that a promoter model reports, and does
the rise grow with model capacity (classical, CNNProm, tuned CapsProm)?

The existing audits show that the leakage exists (`docs/real_negative_dataset_integrity_audit.md`,
`docs/real_negative_dataset_regeneration_report.md`, `docs/near_duplicate_sensitivity_report.md`);
none measures its effect on a score.

## 2. Two leakage levels

The 98.09% test overlap of the legacy pairs comes from append-mode writes in the
project's own legacy cropping notebook, not from the source releases
(`docs/real_negative_dataset_regeneration_report.md`). The study therefore separates two
claims that must not be merged in the thesis:

| Level | Data | What it shows |
| --- | --- | --- |
| A. Pipeline duplication | `data/processed/assembled_datasets/intra` (legacy append data, 98.09% of test rows in overlap) against the regenerated overwrite data | How much the earlier, qualification-stage scores were inflated by the duplication defect |
| B. Split policy | The canonical datasets of the confirmatory scope, split at random by row against the homology-grouped partition of the protocol | How much a random split, the usual practice in the literature, inflates scores relative to a homology-grouped split |

Level B carries the general claim; level A is a documented account of the project's own
earlier numbers.

## 3. Design

### 3.1 Level A: leaked against unseen rows of the same test set (primary for A)

- Train each model on the legacy `intra` training file and score its legacy test file.
- Split the test rows into *leaked* (sequence present in training) and *unseen*.
- Effects per dataset: MCC(full test) − MCC(unseen only), and MCC(leaked) − MCC(unseen).
- Training, model, and negative distribution are fixed, so the contrast isolates
  memorization.
- Known limit: only about 2% of the test rows are unseen, so per-dataset intervals are
  wide; the summary is the median over datasets with a cluster bootstrap, and datasets
  with fewer than a declared number of unseen rows per class (proposed: 20) are reported
  but left out of the median.
- Secondary: rerun the same models on `intra_regenerated_v1` (2.17% overlap) and report
  the full-test MCC against the legacy one.

### 3.2 Level B: random against homology-grouped split (primary for B)

- For each eligible dataset, draw one random row-level split with the same test
  fraction as the protocol partition (partition seed 42, `specs/seed_policy.md`).
- Train the same model on each split and score its own test set.
- Effect per dataset: MCC(random split) − MCC(homology-grouped split), with the
  near-duplicate shares of the random test set (Hamming 1, 2, 4, 8) reported beside it.
- These models are descriptive only. They are trained on rows that belong to
  confirmatory test sets, so their checkpoints and predictions are kept apart and used
  for nothing else; no lock, epoch, or selection is read from them
  (`selection_use_of_test_results` forbidden).

## 4. Models

| Group | Configuration | Fits |
| --- | --- | --- |
| G0 | Logistic regression and XGBoost at the G0 v2 per-dataset grid choice; level A uses the grid of the closest confirmatory dataset | CPU, seeds 42 to 44 for XGBoost |
| G1 | CNNProm usual architecture, as published, epoch rule of the G1 contract | 3 seeds |
| G3 | The G3 refit v3 lock of the matching dataset at its selected epoch, no new search | 3 seeds; only datasets with a lock (no GraphPro) |

Model comparisons use the intersection of datasets on which all three groups ran.

## 5. Reading

Descriptive and exploratory: per-dataset effects with homology-group bootstrap intervals,
the median over datasets, and the median by model group. No p-value. The capacity
question is read from the ordering of the group medians, not tested.

## 6. Constraints

- RegulonDB-derived rows (CNNProm *E. coli*) stay off bioserver04; those jobs run on
  bioserver02 or bioserver03 (`docs/regulondb_license_compliance.md`).
- Scope: prokaryotic 81-nt pairs only. The eukaryotic legacy pairs are out of scope
  until the 251-nt protocol has a model contract.
- Every run needs a versioned contract, an owner-authorized release, and a registry
  entry; checkpoints stay on the host.

## 7. Owner decisions

1. Decided 2026-12-08: level B only. Level A (section 3.1) is kept as a record and is not run.
2. (Not applicable: level A is not run.)
3. Open, proposed: hosts: G0 on bioserver04 (and bioserver02 for RegulonDB rows); G1 and G3 on the GPU
   host that the matched-CNN work leaves free.
4. Open, proposed: thesis placement: a results section under objective 1 and a sentence in the threats
   to validity.
