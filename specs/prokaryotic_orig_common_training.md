# Training Contract for the 13 Prokaryotic Datasets

## Status and scope

Approved by the project owner on 2026-11-10 (logs R-136, R-155). The contract is
`configs/prokaryotic_orig_common_training_v1.yaml`. Only `owner_contract_approval` is
open; every execution gate is false, no state file exists, and nothing was materialized
or run.

It covers the 13 prokaryotic 81-nt datasets of grouped build v3 that eligibility
manifest v4 approved (R-108): 11 CDBProm datasets plus CNNProm *E. coli* and
*B. subtilis*. The condition is `orig` and the protocol is `common`: homology-grouped
partitions and the source negatives, with one test panel per dataset. The eukaryotic and
iPro-MP datasets are out of scope until their builds exist.

## What it fixes

The contract fixes what every model group shares, so that each group contract and each
execution contract can pin one hash:

- **Inputs.** Evaluation protocol v5, build v3 with its state and audit, eligibility
  manifest v4, dependency manifest v4, and homology grouping v2, each by SHA-256. The
  `records.csv` of each dataset is pinned too.
- **Partitions.** The test partition and the five inner folds come from the
  `partition` column of build v3 (`test`, `train:0` to `train:4`). Test fraction 0.2,
  seeds 42, and 0 crossing pairs (F-156). The runner's own fold writer is not used,
  because it ignores homology groups.
- **Seeds.** The ten run seeds of evaluation protocol v5, with no reserve block.
- **Neural training.** Inner-validation MCC, the lower-median epoch rule per dataset,
  model configuration, and seed, a ceiling of 50, patience 15, and a full refit at the
  selected epoch. These are the values of evaluation protocol v5.
- **G1, CNNProm.** The published-architecture baseline is the only model group this
  draft defines. That group's rules are already approved (R-122, R-123), and its model
  exists (R-129).

## G1 under this contract

| Label | Datasets | Layers | Parameters |
| --- | --- | --- | --- |
| `cnnprom_table2` | CNNProm *E. coli* | 100,7,0 / 150,21,12 | 395,236 |
| `cnnprom_table2` | CNNProm *B. subtilis* | 100,15,2 / 250,17,2 | 687,736 |
| `cnnprom_usual` (C1) | the 11 CDBProm datasets | 200,21,2 | 785,386 |
| `cnnprom_usual` (S1) | CNNProm *E. coli* and *B. subtilis* | 200,21,2 | 785,386 |
| `cnnprom_usual` (global) | one model on the pooled training data of the 13 datasets | 200,21,2 | 785,386 |

The first three rows form the local setting of `specs/model_group_selection_protocol.md`
(R-149) and the last row its global setting. That makes 15 local dataset-configuration
pairs and one pooled model, 10 seeds, and 5 inner folds plus one final fit each: 960
fits. The pooled model waits for the cross-dataset exclusion of R-100. Batch size, learning rate, and the other choices follow D1 to D10
of `specs/cnnprom_baseline_pilot.md`.

The proposal is three local execution contracts: one for each Table 2 dataset, and one
for `cnnprom_usual` over all 13 datasets. The pooled model gets a fourth once R-100 is
adopted. The runner takes one architecture per contract.
Job keys name no model, so each label gets its own MLflow experiment.

## What it leaves to other contracts

- **G0, G2a, and G3** get their search spaces, budgets, and selection rules from their
  group contracts under `specs/model_group_selection_protocol.md`. The selection seed,
  42 (D4, R-150), applies only to groups that search.
- **Pooled models** across datasets, global G1 and global G3, need the record-level
  exclusion of R-100. Per-dataset models do not.
- **Failure handling** (R-121) binds once written into the successor of evaluation
  protocol v5.

## Pending before execution

1. Owner approval of the contract.
2. A reader from build-v3 `records.csv` to the existing writer
   `pilot_panels.write_condition`. It checks the pinned hash, and it stops on an unknown
   partition value or a group that spans partitions.
3. The execution gates of evaluation protocol v5.
4. RegulonDB: the CNNProm *E. coli* panels derive from RegulonDB, so running them on a
   remote host needs the owner's decision under `docs/regulondb_license_compliance.md`.

## Version 2 (approved, logs R-234 and R-235)

`configs/prokaryotic_orig_common_training_v2.yaml` is the successor for the 36 prokaryotic
datasets under evaluation protocol v6 (DEP-1 of `specs/modeling_methodology.md`). It is
approved in design (R-235), with every execution gate closed. Version 1 stays unchanged and
approved, because `configs/capsprom_g3_screening_v1.yaml` pins it.

What changes from version 1:

- **Scope.** The 13 datasets of grouped build v3 (eligibility manifest v4, same records
  hashes as version 1) and the 23 iPro-MP datasets of grouped build v6 (eligibility
  manifest v5), each entry with its build and analysis scope: 30 primary datasets in 24
  clusters and 6 sensitivity datasets. Protocol v6 names manifest v5 and accepts no
  successor; manifest v6 adds only `recon` identities, which this contract does not use.
- **Rules.** Evaluation protocol v6, with its failure types (R-121). The final fit is
  strategy A, with C as a predeclared sensitivity (R-189).
- **G1.** `cnnprom_table2` on CNNProm *E. coli* and *B. subtilis*, `cnnprom_usual` on the
  other 34 datasets by C1, and S1 on the two CNNProm datasets: 38 dataset-configuration
  pairs and 2,280 fits. The pooled global entry is removed, because cluster-out transfer
  replaced the pooled setting (R-180); transfer gets its own contract after the E3 locks.
- **Host.** CNNProm *E. coli* panels may go to bioserver03, never an acquired RegulonDB
  file (R-172).
- **Reports.** Every test panel carries the GC-only and CDS-only references, the coding and
  intragenic strata, and the rule (ii) sensitivity (R-211, R-223, R-182).
- **Reading and subsets.** Each entry is read through the records path of its build
  (`common_training.records_path_pattern`). A screening config may name a pinned subset;
  `g3_screening.screened_entries` checks each pin against the contract's records hash.
  Screening v2 (`configs/capsprom_g3_screening_v2.yaml`) pins this contract and screens the
  23 iPro-MP datasets.
