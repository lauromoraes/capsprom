# Negative-Control Protocol, Version 2: Genomic Controls for the 36 Prokaryotic Datasets

## Status and scope

This protocol was drafted on 2026-11-14 (R-191) and approved by the owner on 2026-11-15
(R-199), with the seed and identity name of §3.3 and §5. Its machine-readable contract is
`configs/negative_control_evaluation_v3.yaml`, with no state file. Construction stays
closed until the gates of §9 open in order. Nothing in it has run.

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
  All their loci enter the exclusion set in every case. They are resolved in this order
  (R-194):
  - by the pilot rule, when a source-declared coordinate or name singles out one locus
    within ±2 nt (status `multiple_resolved`);
  - otherwise, when every locus lies on one replicon, by the lowest start coordinate, then
    the + strand (status `multiple_resolved_same_replicon`). The window is identical at
    every copy, so the choice fixes only the strand and position recorded; these
    positives are left out of positional analyses;
  - otherwise, when the loci span replicons, the record leaves the `recon` panel with
    reason `multiple_loci_cross_replicon`, because the choice would set the composition
    the control is drawn from.

  High-copy records (5 or more loci) are kept: homology grouping joins identical copies
  into one group. The inventory counts 1,099 same-replicon and 292 cross-replicon records
  among the 1,391 multi-locus positives (R-194).
- **Records without a locus.** Unmapped records and the R-134 exclusions never enter `recon`.
- **Anchor.** The TSS is the declared index (60 for an 81-nt window) on the mapped locus. No
  window is re-centred on a map TSS. The E9 v4 status (`independently_verified`,
  `extraction_verified`, `declared_only`, `no_map`) is copied into the ledger, so that the
  verified-TSS sensitivity (R-170, R-183) can be read from the records.
- **Anchor classes (R-197).** Five datasets enter the offset stratification as their own
  class and are reported as anchor limitations (§8):
  - CNNProm *B. subtilis*, with a uniform +1 shift (F-198);
  - CDBProm *B. amyloliquefaciens*, iPro-MP 02, iPro-MP 15, and iPro-MP 16, with no TSS
    signature near index 60 (F-198).
- **Verified-TSS filter (R-197).** The four datasets without a signature are left out of the
  R-170 verified-TSS sensitivity, whatever their E9 v4 status. Their records keep the
  status in the ledger.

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
- **Amendment (R-206, build config v2).** In repeat-rich genomes the rule above did not
  converge (F-199): a replaced control landed in another copy of the same repeat family and
  linked again. Build config v2 keeps the rule and adds three refinements:
  - **One side per control-control edge.** When two controls of different partitions are
    linked, only one is replaced: the one with the smaller SHA-256 of `<seed>:<control id>`.
    The choice never looks at the partition. A control linked to a native record is always
    replaced.
  - **Family ban.** A replaced start also bans, for that positive, every window that shares
    a canonical (strand-invariant) 21-mer with the replaced window, so the next candidate
    comes from another family. Repeats are not masked globally: a control inside a repeat
    stays allowed unless it links partitions.
  - **Cap.** A positive replaced 50 times and linked again leaves the panel with reason
    `replacement_cap_reached`, counted with the other exclusions against the limitation
    threshold. The cap was fixed before the v2 build.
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
  - **Sensitivity:** the `orig-common-v1` test panel. Its negatives follow four different
    constructions across the collectors, so every report of this panel names the construction
    of each dataset (§8).
  - **Comparison:** the two are compared only on the positives that have a valid pair in
    both.
- **Metrics.** MCC is reported per panel and never on concatenated panels. AUROC is reported
  beside MCC in every comparison across identities.
- **References.** The GC-only reference is reported beside every model (R-052). The residual
  GC gap is a diagnostic, not a construction input (R-066).
- **CDS-only reference (R-211).** Controls fall in coding sequence at the genome rate and
  positives far less (F-204), and controls matched on CDS class do not fit in most dense
  iPro-MP datasets (F-205). The panels therefore stay GC-matched only, and coding status is
  handled at evaluation:
  - **Covariate.** Each window gets its number of bases inside a CDS on either strand,
    from the RefSeq annotation of its exact assembly. A window is coding when at least 41
    of its 81 bases are.
  - **Reference.** A one-feature logistic regression on the CDS base fraction, fitted on
    training only, like the GC-only reference. Its MCC and AUROC are reported beside every
    model on every `recon` panel, with a paired bootstrap on shared test indices.
  - **Stratified view.** MCC and AUROC are also reported on the coding and non-coding
    strata of each panel.
  - **Interpretation.** A model is read as learning promoter signal beyond coding status
    only by its margin over the CDS-only reference. The reference is descriptive and never
    used for selection.
- **Intragenic and intergenic positives (R-223).** F-210 shows that cross-species neighbours
  with opposite labels come from TSSs inside conserved genes. This was fixed before any test
  result. It applies to the 81 nt prokaryotic windows only. The 251 nt eukaryotic windows
  follow their own protocol (R-163), where coding fraction is not the relevant covariate, and
  get a separate item.
  - **Definition.** The coding rule above is used unchanged: at least 41 of 81 bases in a CDS
    on either strand, from the annotation of the exact assembly. A TSS in a tRNA or rRNA
    counts as non-coding.
  - **Scope.** The coding and non-coding strata above extend to every 81 nt test panel:
    `orig-common-v1` and `recon`, the local and transfer settings, and every model group.
    Source negatives get the covariate from their own coordinates.
  - **Positive-side split.** On each panel, AUROC and recall at the model's chosen threshold
    are reported for two subsets:
    - intragenic positives against all negatives;
    - intergenic positives against all negatives.

    The fraction of intragenic positives is reported for each panel. MCC is not computed on
    this split, because it would need a negative subset that this split does not define.
  - **Several loci.** A record is coding only if it is coding at every locus. If its loci
    disagree, it goes to a separate `mixed` stratum, reported apart.
  - **Small strata.** A stratum or subset with fewer than 30 positives or 30 negatives in a
    panel is reported as counts only, without metrics.
  - **Status.** Descriptive. These results are outside the Holm family, carry no
    confirmatory p-value, and are never used to select a model, a threshold, or anything
    else.
  - **Where it is computed.** Computing the covariate reads only identity and coordinates of
    test records. The recon training and evaluation contract (DEP-8) and the evaluation
    contracts of the transfer setting carry these reports when they are written. No
    existing contract with a state changes.

## 7. RegulonDB

The *E. coli* margin needs the RegulonDB union. Two datasets are affected:

- CNNProm *E. coli*;
- iPro-MP 10.

RegulonDB row-level data stay on this machine (`docs/regulondb_license_compliance.md`).
The owner chose option (a) of R-192 (R-198):

- **Build.** The two *E. coli* builds run on this machine, where the RegulonDB union is
  read. The exclusion intervals and every acquired file stay here.
- **Panels.** Their `recon` panels are genome windows of the NCBI assembly and hold no
  acquired file. They may go to bioserver03 as training and test panels, as in R-085,
  R-152, and R-172. Nothing is sent before the run that uses them is authorized.
- **Check before sending.** The transfer holds only the `recon` panel records. The pair and
  exclusion ledger stays local when it names a RegulonDB-derived reason or interval.

The other 34 datasets do not use RegulonDB and may run on bioserver03.

## 8. Limitations

- **Unannotated promoters.** Controls carry positive-unlabeled uncertainty. Absence from the
  TSS inventory does not prove inactivity. The uncertainty is larger in the six datasets
  without a primary map, where the margin holds only the dataset's own positives. The count
  was 10 under the E9 v4 audit (F-189). E9 audit v5 verified iPro-MP 15 *P. putida* against
  its PPD source study and took it out of that set (F-232); E9 audit v6 then verified
  iPro-MP 13 and CDBProm *Anabaena* against Mitschke et al. 2011b and CDBProm
  *S.* Typhimurium against Kröger et al. 2012, all as source maps, leaving CDBProm
  *H. pylori* and *B. amyloliquefaciens*, iPro-MP 12, 22, 23, and CNNProm *B. subtilis*
  (F-233).
- **Unverified anchors.** A declared anchor that is wrong by more than the margin would put
  the margin in the wrong place. E9 v4 bounds this where maps exist. Five datasets carry a
  known anchor limitation (R-197, F-198): CNNProm *B. subtilis* is shifted by +1, which the
  100-nt margin absorbs, and four datasets show no TSS signature near index 60, so their
  margin rests on an anchor that the sequences do not support. iPro-MP 16 also carries a
  strong motif at +1 to +10, a possible shortcut signal.
- **Different selection rule.** Nearest-GC selection differs from the first-accepted rule of
  the GraphPro v3 panels, so their GC gaps are not compared as one rule.
- **Composition across replicons.** Controls stay on their positive's replicon, so plasmid
  positives get plasmid controls.
- **The source panel is not one condition.** The source canonicalization contract
  (`configs/source_canonicalization_v1.yaml`) declares four distinct native-negative
  constructions across the 36 datasets: `negative_downstream`, one per positive, in the
  CDBProm datasets; `negative_opposite_strand_cds` in the two CNNProm datasets; and
  `negative_cds` plus `negative_intergenic`, one of each per positive, in the iPro-MP
  datasets. In the CDBProm datasets the source condition is therefore a paired
  downstream-window condition, so a positive read against its source negative is in part a
  promoter read against a downstream region. This is declared in the contract, not inferred
  from a result. Two consequences for reports that use source negatives. First, any figure
  aggregated over collectors has no single referent: the positional one-hot advantage over
  k-mers on source negatives (+0.062) was measured over 13 datasets described as
  opposite-strand CDS, which the contract supports for two of them (R-582), and the 70 of 81
  positions that exceed the permutation limit against native negatives are not broken out by
  dataset (F-141). Second, the per-dataset effect is unmeasured, so the share of source-panel
  discrimination that the construction explains is unknown. Controls built by this protocol
  are unaffected: they carry no proximity bias to their positives over the 36
  `recon-genomic-v3` panels (F-203). Whenever source negatives are reported, the construction
  is named per collector.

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
- Decisions R-036, R-052, R-064 to R-067, R-134, R-163, R-170, R-184, R-185, R-187 to
  R-188, R-192, R-194, R-197, R-198, and R-199
- Finding F-189
