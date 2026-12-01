# Datasets

## Active prokaryotic inventory

**Confirmed:** 36 prokaryotic 81-nt datasets, listed with record hashes in `configs/prokaryotic_orig_common_training_v2.yaml`:

- 13 CDBProm/CNNProm datasets (grouped build v3, eligibility manifest v4) and 23 iPro-MP species (grouped build v6, eligibility manifest v5);
- 30 primary datasets in 24 dependency clusters, plus 6 iPro-MP sensitivity datasets inside their clusters (protocol v6, dependency manifest v5);
- homology-grouped train and test partitions with five inner folds, materialized with a hash record in `manifests/provenance/prokaryotic_orig_common_training_v2_materialization/`.

Always take the scope from the contract and manifests, never from a directory listing.

## Conditions

- `orig-common-v1`: released source data, declared filtering only; the primary condition.
- `recon-genomic-v3`: the same 36 datasets rebuilt with genomic GC-matched controls (negative-control protocol v2, build config v3, audit v2); eligibility manifest v6 and v7 admit them for pretraining, zero-shot, and the global configuration (`configs/prokaryotic_recon_training_v1.yaml`).
- `orig-pub`: per-study replays of published results (for example the CNNProm replay, M-1).

## Provenance

Source acquisition v1 holds 210 pinned upstream files in `data/acquired/` and 64 canonical collections in `data/canonical/`; mapping, homology grouping, builds, and audits form a hash chain. Procedures and findings are in `docs/provenance/`; records in `manifests/provenance/`.

## Other data

- Eukaryotic 251 nt: protocol approved (DEP-5); builds v5 and reconstructed v3 exist (R-171), but the training inputs of the protocol are not built.
- GraphPro: excluded and deferred (`configs/graphpro_deferral_policy_v1.yaml`).
- Bhandari: development control; the nominal "Plant" file is mouse `mm10` (F-058 to F-074).
- The October canonical-v3 18-dataset root (`data/processed/assembled_datasets/intra_regenerated_v3_strict_dna/`) is the legacy line.

## Restrictions

RegulonDB-derived controls: row-level facts are redacted and publication needs CCG-UNAM consent (DEP-7, `docs/regulondb_license_compliance.md`); six derived files may go to bioserver04 only (R-415). Datasets are never committed.
