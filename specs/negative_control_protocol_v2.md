# Negative-Control Protocol, Version 2: Genomic Controls for the 36 Prokaryotic Datasets

## Status and scope

This is a design draft, dated 2026-11-14 and logged as R-191. Its machine-readable contract
is `configs/negative_control_evaluation_v3.yaml`, with every gate false and no state file.
Nothing in it has run.

This version is a successor of `specs/negative_control_protocol.md` (version 1) for one
condition and one scope:

- **Condition:** `genomic_gc_matched`.
- **Scope:** the 36 prokaryotic 81-nt datasets of eligibility manifest v5 (R-162).

Two uses need these controls:

- the pretraining pools of cluster-out transfer (R-163, R-180, R-181);
- the zero-shot test panel (R-185).

Version 1 stays in force for everything else:

- the source-native, shuffle, CDS-derived, and multi-negative conditions;
- the eukaryotic datasets;
- the GraphPro work and its execution gates.

The E. coli pilot under `configs/negative_control_evaluation_v2.yaml` is unchanged.

This version changes no build, partition, label, contract, or run. The local setting and
fine-tuning keep the `orig-common-v1` identities and their source negatives (R-163).

## 1. What changes from version 1

| Topic | Version 1 | Version 2 |
| --- | --- | --- |
| Which positives get a control | Each independently verified TSS | Each positive with a usable mapped locus, anchored on the declared TSS index (R-184). The E9 v4 status is recorded per record, not required |
| Scope of the genomic condition | Feasibility per organism, one pilot | All 36 prokaryotic datasets, as `recon` identities |
| Role | Sensitivity and reconstructed condition | Pretraining negatives (only) and the zero-shot test panel |
| Partition | Not fixed | Inherited from the `orig-common-v1` positive. A control linked across partitions is replaced from its own candidate set (R-185) |
| Execution gates | GraphPro-centred sequence | Rewritten for this scope (§9) |

The construction rules of §3 are those of the *E. coli* pilot
(`configs/cnnprom_ecoli_genomic_control_pilot_v2.yaml`, R-064 to R-067). They are restated
here for every dataset, with two exceptions: the pilot's cross-partition rule, which dropped
the pair, is replaced by the substitution rule of R-185, and §3.2 adds same-assembly
datasets to the exclusion set.

## 2. Positives

- **Source records.** Each positive of a dataset's `orig-common-v1` identity:
  - grouped build v3 for the 13 datasets of manifest v4;
  - grouped build v6 for the 23 iPro-MP collections.

  Labels never change. Windows are never re-cropped.
- **Locus.** The positive's locus comes from the active coordinate mapping (v4 or v6) on the
  declared assembly. Records with status `verified` use their single locus.
- **Multi-locus records.** These are records whose sequence has more than one exact locus.
  They follow the pilot rule:
  - a record is resolved only when a source-declared coordinate or name singles out one
    locus within ±2 nt;
  - otherwise it leaves the `recon` panel, with reason `multiple_loci_unresolved`, and all
    its loci enter the exclusion set.
- **Records without a locus.** Unmapped records and the R-134 exclusions never enter `recon`.
- **Anchor.** The TSS is the declared index (60 for an 81-nt window) on the mapped locus. No
  window is re-centred on a map TSS. The E9 v4 status (`independently_verified`,
  `extraction_verified`, `declared_only`, `no_map`) is copied into the ledger, so that the
  verified-TSS sensitivity (R-170, R-183) can be read from the records.

## 3. Controls

### 3.1 One control per positive

- **Count.** Exactly one control per positive.
- **Source.** The control comes from the same assembly and the **same replicon (contig)** as
  its positive.
- **Shape.** It has the same 81-nt length and the same strand.
- **Pair.** The positive and its control form one indivisible pair.

### 3.2 Exclusions

A candidate window is rejected if any of the following holds:

- **TSS margin.** It lies within 100 nt of any of these, on either strand (r = 60 nt
  upstream plus a 40-nt margin, R-036):
  - every locus of every positive of every eligible dataset on the same assembly;
  - every TSS of the primary maps acquired for that organism in E9 v4 (R-164 to R-169);
  - for *E. coli*, the RegulonDB union (§7).
- **Native negatives.** It overlaps a native negative window of any dataset on the same
  assembly. The two negative panels then share no bases.
- **Other controls.** It overlaps another selected control.
- **Strict DNA.** It contains a base outside strict DNA.
- **Contig origin.** It spans the origin of a circular contig, which R-134 does not search.
- **Identity.**
  - It is identical to a positive or to another control, forward or as a reverse complement.
  - It is identical to any 81-nt positive of the 36 datasets, in either orientation.

### 3.3 Selection

- **Rule.** Nearest GC first (R-066). Among admissible windows, the control is the one with
  the smallest absolute G/C-count difference to its positive.
- **Caliper.** A difference of 4 bases is a hard ceiling.
- **Ties.** Windows at one distance are tried in a permutation seeded by the sampling seed
  and the positive's locus.
- **Order.** Positives are processed in stable source order.
- **Seed.** The proposed sampling seed is `20261114`. It is a new dated value and unused
  (`specs/seed_policy.md`). The owner confirms it.
- **Failure.** A positive with no admissible window after an exhaustive scan leaves the
  `recon` panel, with reason `no_admissible_control`.
- **Counters.** Rejection counters are kept per positive.

### 3.4 Capacity check

Before any control is generated, each run reports a static capacity check per dataset:

- the number of admissible windows;
- the positives by their nearest available GC distance;
- the admissible windows that equal an active positive.

It ignores competition between positives, so real failures are counted at construction.

## 4. Grouping and partitions (R-185)

- **Positives.** Each positive keeps the homology group and the partition (test or train
  fold) of its `orig-common-v1` record. Its control inherits both. The native split is never
  recomputed.
- **Grouping protocol.** Edges follow homology grouping v2, the protocol of builds v3 and v6:
  - alignment;
  - Hamming;
  - every-locus genomic overlap.

  The edge records are every native record of the dataset plus every control.
- **Cross-partition rule.** A control with an edge to a record of another partition is
  replaced by the next admissible candidate of its own candidate set:
  - the candidates are tried in the seeded order of §3.3, under the same check;
  - each replacement is recorded in the ledger.

  If no candidate passes, the pair leaves the `recon` test or train panel with reason
  `no_partition_safe_control`. The positive stays in its native identity.
- **Requirement.** Zero edges across partitions after construction.
- **Cross-dataset links.** These are not resolved here. They are the job of the exclusion
  v2 search (R-187, R-188), which covers both identities.

## 5. Identities and outputs

- **Identity.** Each dataset gets a `recon` identity: `<dataset_id>.recon-genomic-v3`. That
  is the next free version after the pilot's `recon-genomic-v2`.
- **Contents.** The `recon` identity holds the retained pairs only.
- **Outputs per dataset.** These are generated, hashed, and not committed:
  - `records.csv`, with id, sequence, label, group, partition, pair id, and E9 status;
  - a pair and exclusion ledger;
  - `control_failures.csv`;
  - the replacement log;
  - a build manifest.

## 6. Evaluation use

- **Pretraining.** The training condition is `genomic_gc_matched` only (R-163). Source
  negatives never enter it.
- **Zero-shot test panels** (R-185):
  - **Secondary result:** the `recon` test panel.
  - **Sensitivity:** the `orig-common-v1` test panel.
  - **Comparison:** the two are compared only on the positives that have a valid pair in
    both.
- **Metrics.** MCC is reported per panel and never on concatenated panels. AUROC is reported
  beside MCC in every comparison across identities.
- **References.** The GC-only reference is reported beside every model (R-052). The residual
  GC gap is a diagnostic, not a construction input (R-066).

## 7. RegulonDB

The *E. coli* margin needs the RegulonDB union. Two datasets are affected:

- CNNProm *E. coli*;
- iPro-MP 10.

RegulonDB row-level data stay on this machine (`docs/regulondb_license_compliance.md`).
The *E. coli* builds therefore run locally, unless the owner decides otherwise after a
compliance check. Their outputs are genome windows of the NCBI assembly and need their own
check before they go to a host.

The other 34 datasets do not use RegulonDB and may run on bioserver03.

## 8. Limitations

- **Unannotated promoters.** Controls carry positive-unlabeled uncertainty. Absence from the
  TSS inventory does not prove inactivity. The uncertainty is larger in the 10 datasets
  without a primary map (F-189), where the margin holds only the dataset's own positives.
- **Unverified anchors.** A declared anchor that is wrong by more than the margin would put
  the margin in the wrong place. E9 v4 bounds this where maps exist.
- **Different selection rule.** Nearest-GC selection differs from the first-accepted rule of
  the GraphPro v3 panels, so their GC gaps are not compared as one rule.
- **Composition across replicons.** Controls stay on their positive's replicon, so plasmid
  positives get plasmid controls.

## 9. Execution gates (in order)

1. Approve this protocol, including the seed and the identity name.
2. **Inventory, without generating controls.** For each dataset, record:
   - the assembly and replicons;
   - the TSS inventory for the margin;
   - the static capacity check.
3. Owner decision on the *E. coli* builds and RegulonDB (§7).
4. A build config, and a builder reusing `capsprom.data.ecoli_genomic_pilot`, fixture-tested.
5. The authorized build, per dataset, resumable.
6. An independent audit:
   - exclusion violations;
   - zero cross-partition edges;
   - GC and positional distributions;
   - identity with any active positive;
   - replacement and failure counts.
7. An eligibility manifest successor that admits the `recon` identities for pretraining and
   zero-shot use only.

## References

- `specs/negative_control_protocol.md` (version 1)
- `configs/cnnprom_ecoli_genomic_control_pilot_v2.yaml`
- `specs/sequence_window_policy.md`
- `specs/seed_policy.md`
- `specs/cross_dataset_neighbor_exclusion_v2.md`
- Decisions R-036, R-052, R-064 to R-067, R-134, R-163, R-170, R-184, R-185, and R-187 to
  R-188
- Finding F-189
