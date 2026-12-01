# Decision Record

A concise index. Rationale lives in `docs/provenance/research_log.md` (R-numbers), the decision tables of `specs/modeling_methodology.md` (M-*, DEP-*) and `specs/model_group_selection_protocol_v2.md` (D1 to D8), and the specs they cite.

## Foundations (October)

- Infrastructure before capsule complexity; MCC primary; ten run seeds; folds and seeds are never independent datasets.
- Bhandari is a development control; GraphPro is deferred with its artifacts preserved.
- Versioned contracts, atomic state, resumable runs, explicit releases, and structurally closed final and test gates.

## Data and protocol (October to November)

- Data conditions `orig` (with protocols `pub` and `common`) and `recon` (2026-10-29, `specs/dataset_condition_policy.md`).
- Data provenance policy and source acquisition v1 (`specs/data_provenance_policy.md`).
- Seed policy with a reserved block of ten seeds (R-059).
- Grouped builds v3 and v6 with genomic-overlap edges; eligibility manifests v4 to v7; dependency manifest v5, species-level clusters (R-157, R-158).
- Evaluation protocol v6 (R-162) over 36 datasets, 30 primary in 24 clusters; execution successor (R-292, R-293); final-fit strategy A primary, C sensitivity (R-189).
- Cluster-out pretraining and zero-shot replace the pooled global model (R-180 to R-188); exclusion contract v3 (R-214 to R-221).
- `recon` training contract (DEP-8) and eukaryotic 251-nt protocol (DEP-5), approved R-260.

## Model groups

- G1 is the published CNNProm (R-122, R-123, R-155); G1 local contracts R-284, R-285.
- G3: frozen space (R-279), no starting trial (R-280), local study (R-281), stage-3 contract (R-306), epoch-floor sensitivity (R-317).
- G0 grid M-6 (R-345); v2 with C extended and the logistic regression locked at the highest inner MCC, v2 primary (R-367, R-368).
- E15 and E16 study contracts (R-262, R-264, R-373, R-406); G2a matching rule D3 (M-7, R-264); residual stem axis (R-416).
- M-1 CNNProm orig-pub replay (R-343, R-353); M-3 wording (R-329); M-16 Holm families (R-379).
- Model group selection protocol v2 (R-376).

## Operations

- Distributed execution: bioserver03 coordinates, workers pull units (R-337, R-351); homegpu01 as an intermittent worker (R-336).
- G0 runs on bioserver04 under `/mnt/data/dprom` (R-345, R-354).
- Six RegulonDB-derived files may go to bioserver04 only, for remote checks (R-415).
- Runs so far are exploratory; definitive runs only after every protocol is set (owner).
