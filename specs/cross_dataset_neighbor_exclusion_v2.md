# Cross-Dataset Neighbour Exclusion, Version 2

## Status and scope

This design was drafted on 2026-11-14 (R-187) and approved by the owner the same day
(R-188). It has no state file. Every execution gate of its machine-readable contract,
`configs/cross_dataset_neighbor_exclusion_v2.yaml`, is false. Nothing in it has run on
real data.

**Contract v3 (R-214).** `configs/cross_dataset_neighbor_exclusion_v3.yaml` keeps this design and
re-pins its inputs to eligibility manifest v6 and the `recon` build v3 with audit v2. It
records the owner confirmations of §3.4 (F-206) and §3.5, and the fixture-tested interface in
`capsprom.data.cross_dataset_exclusion`. The search, ledger, residual audit, pretraining,
and test gates stay closed. The epoch and final-fit rule (R-163 point 2b) is still open and
blocks pretraining only.

It supersedes `specs/cross_dataset_neighbor_exclusion.md` (v1, R-100). V1 has no state
file and stays unchanged as the record of the first design. This version
applies the owner decisions on R-163:

- the transfer design itself (R-180);
- which datasets are donors and which are targets (R-181);
- the exclusion set and the residual test-dependence audit (R-182);
- the sensitivities (R-183);
- the TSS anchor (R-184);
- the zero-shot tests (R-185);
- the pretraining architecture (R-186).

The scope is the 36 prokaryotic 81-nt datasets of eligibility manifest v5 (R-162):

- the 13 datasets of manifest v4, in grouped build v3;
- the 23 iPro-MP collections, in grouped build v6.

Their dependency clusters come from dependency manifest v5 (rule (c), R-157, R-158). The
eukaryotic datasets are out of scope. They get their own protocol (R-163, domains kept
apart).

## 1. What changes from v1

| Topic | v1 (R-100) | v2 |
| --- | --- | --- |
| Model that uses the exclusion | One global model on the pooled training data | Pretraining for cluster-out transfer (R-180) |
| Unit that is left out | Dataset D | Dependency cluster C of the target D |
| Exclusion set | E(D): neighbours of D | E(C): neighbours of any dataset in C |
| Pool | train(D) plus the other train partitions, minus E(D) | Only the train partitions outside C, minus E(C). train(D) never enters pretraining |
| Identities searched | One identity per dataset | `orig-common-v1` and `recon` of each dataset (R-182, R-185) |
| Donor negatives | Source negatives | Only `genomic_gc_matched` controls (R-163) |
| Shared source pools | A whole dataset excluded | Subsumed by leaving the cluster out (§3.4) |
| Whole-cluster sensitivity (b) | A sensitivity | The primary design, so it is removed |
| Residual test dependence | Audit content left open | Audit with decision rule (ii), fixed here (§6) |
| Sensitivities | (a1), (a2), (b) | Two tiers (R-183, §5) |
| Scope | 13 datasets, 10 clusters | 36 datasets. The primary scope has 30 targets in 24 clusters |

## 2. Principle

When a target dataset D in cluster C is fine-tuned and tested, its pretrained model must
not have trained on, or been selected with, any record linked to a record of C. The link is
sequence similarity, measured at the record level with the thresholds that define
within-dataset homology groups. The barrier across datasets is therefore the same as the
barrier inside a dataset.

The rule applies to every record of every dataset in C:

- train and test partitions;
- both the `orig-common-v1` and the `recon` identity.

Train records count because:

- D's inner folds select the fine-tuning;
- the train records of the other datasets in C are their own fine-tuning data.

## 3. Method

### 3.1 Records

Every record of the 36 datasets enters the pooled search, train and test, in both
identities:

- **`orig-common-v1`:** the records of builds v3 and v6. They are used for the targets'
  fine-tuning, the main test, and the residual audit.
- **`recon`:** the positives with their `genomic_gc_matched` controls, built for every
  dataset. They are used for donor pretraining and for the targets' zero-shot test
  (R-185).

These builds do not exist yet. Each one needs its own config, build, ledger, and audits, and
each is authorized separately (R-163).

The identifier namespace is `<dataset_id>.<identity>:<record_id>`. Windows are the 81-nt
domain windows anchored on the declared TSS index, with no re-centring (R-184).

### 3.2 Edges

One pooled all-versus-all search runs over every record of §3.1. The edge types and
thresholds are unchanged from v1 §3.2:

- `exact_forward`;
- `exact_reverse_complement`;
- `hamming` at ⌊0.20 × L⌋ (16 at 81 nt), on either strand;
- `alignment`: MMseqs2 with identity and coverage ≥ 0.80 of both sequences (`--cov-mode 0`)
  on both strands. The pinned parameters and binary (`b7ef6e0e…`) are those of the grouped
  builds.

Edges are label-blind.

Hits between two records of the same dataset are dropped, in either identity. Within a
dataset, the two identities share the positives by construction, and same-dataset
dependence belongs to homology grouping.

Genomic-overlap edges are not used, as in v1 §3.2.

### 3.3 Exclusion set and pretraining pool

For a target D in cluster C, let R(C) be every record, in either identity, of every dataset
in C:

```text
N(C) = { s : s is a record of a dataset outside C, and an edge joins s to some r in R(C) }
E(C) = N(C)
pool(C) = recon train partitions of every eligible dataset outside C (R-181), minus E(C)
```

The pool has these properties:

- It depends on C only. Every target in C shares the same pool, and only the architecture
  changes with D (R-186).
- Its negatives are only `genomic_gc_matched` controls. Source negatives never enter it.
- The test partitions of every dataset never enter it.
- A record excluded from pool(C) stays valid for every other cluster.
- E(C) uses every record of R(C), so it does not depend on any partition. The partitions
  enter only the ledger columns and the pool.

### 3.4 Shared source pools

V1 excluded a whole dataset that shares its source pool with D. Rule (c) puts every
same-strain or same-species pair into one cluster, so every shared source among the 36
datasets is already inside a cluster and leaves with it. One example is CNNProm *E. coli*
and iPro-MP *E. coli*, both in `enteric-cross-source`.

The draft declares no shared-source pair across clusters. The owner confirms this list
before the gate opens (§10).

### 3.5 Pretraining selection

Pretraining selects its epochs and its final fit on inner folds of pool(C) only. No record
of C is seen. The inner folds are built as follows:

- 5 folds, seed 42;
- stratified by dataset and label;
- grouped by the connected components of the within-dataset homology groups, joined by the
  cross-dataset edges of §3.2 among the retained records;
- 0 edges across fold boundaries.

The epoch rule and the final-fit rule are R-163 point 2b. They are decided after the
final-fit strategy pilot (R-174 to R-179), and this draft leaves them open.

### 3.6 Ledger

The ledger has one row per pair of a record of C and an excluded record. Its columns are
those of v1, plus `evaluated_cluster`, `evaluated_identity`, and `excluded_identity`.

It stores identifiers, labels, partitions, and edge measurements, never sequences. It is
generated and hashed, and it is not committed.

pool(C) is a pure function of the ledger and the builds. Its SHA-256 is recorded with every
pretraining run.

## 4. Parameters

The primary parameters are unchanged from v1 §4 and from homology grouping. Exact Hamming
pairs at the primary and looser bounds use the GPU one-hot kernel of
`src/capsprom/data/gpu_hamming.py`.

## 5. Predeclared sensitivities (R-183)

The sensitivities are fixed before any pretraining or test result. None of them selects
anything. They have no confirmatory p-value and do not enter the Holm family.

| Tier | Sensitivity | Pool change | Seeds |
| --- | --- | --- | --- |
| 1 | No iPro-MP donors: pool(C) restricted to the 13 datasets of manifest v4 | New pools | 10 |
| 1 | Verified TSS only: donors and targets restricted to the positives and datasets of R-170, with their paired controls | New pools | 10 |
| 1 | Residual test dependence, rule (ii) (§6) | None; test records filtered | n/a |
| 2 | (a1): identity 0.60, coverage 0.80, Hamming ⌊0.40 × L⌋ | New E(C) | 42–44 |
| 2 | (a2): identity 0.80, coverage 0.50, Hamming unchanged | New E(C) | 42–44 |
| 2 | No *H. volcanii* donor. The archaeon's own results are read separately | New pools | 42–44 |
| 2 | Leave only D out, in clusters with more than one dataset: pool(D) = train outside D minus E(D) | New pools | 42–44 |

Rules that apply to every sensitivity:

- **Coverage.** Every sensitivity runs on the 24 primary clusters, for G3 and G1, in the
  transfer setting.
- **Seeds.** Tier 2 seeds are those of the primary analysis. Each seed runs the whole
  pipeline: pretraining and fine-tuning.
- **Pool-change rule (tier 2).** Before any training, the change of each pool is computed. A
  cluster is retrained only if its pool changes by more than 1% of its records. Otherwise
  the primary result is reused. The change is reported for every cluster, whether retrained
  or not.
- **Robustness.** A primary conclusion is robust to a sensitivity when both of these hold:
  - the median over clusters of the paired difference keeps its sign;
  - the primary point estimate lies within the sensitivity's 95% cluster bootstrap interval.

## 6. Residual test-dependence audit (R-182, rule ii)

Exclusion makes the pretraining pools free of linked records. It does not make the test
sets independent. Rule (c) leaves alignment links between clusters (F-183, F-184), so the
audit is fixed here, before it runs and before any test result.

It reports:

1. **Test-to-test neighbour pairs.** For every pair of datasets in different clusters, the
   cross-cluster neighbour pairs between test(D) and test(D′), by edge type and label. It
   uses the `orig-common-v1` identity, and the `recon` identity for zero-shot.
2. **Pool overlap.** The overlap between pool(C) and pool(C′) for every pair of evaluated
   clusters.

Decision rule (ii):

- The primary analysis is unchanged.
- A predeclared sensitivity recomputes the test metrics of each dataset without its test
  records that have a neighbour in the test partition of another cluster. It then repeats
  the cross-cluster aggregation.
- No model is retrained.
- Rule (c) is supported if the conclusion meets the robustness criterion of §5. Any change
  is reported and is never used to select anything.

## 7. Bias of the removal

V1 §7 applies to cluster-out pretraining, more strongly. pool(C) lacks:

- the training records most similar to C;
- the whole of C itself.

Transfer estimates are therefore expected to be conservative where C has close relatives in
other clusters.

Every report states, per cluster and target:

- |E(C)| by source dataset, label, edge type, and identity;
- the size and class balance of pool(C);
- the share of pool(C) from iPro-MP;
- the expected direction of the bias.

## 8. Relation to the other contracts

The exclusion reads the following inputs and edits none of them:

- dependency manifest v5;
- eligibility manifest v5;
- builds v3 and v6;
- the `recon` builds.

The clusters define C, the unit of transfer, and the primary inference unit.

It binds through a successor of the training contract under evaluation protocol v6. The
gate `record_level_cross_dataset_exclusion_complete` of protocol v6 opens only after this
contract has run. Any cluster change means a successor dependency manifest and a successor
of this contract.

`specs/negative_control_protocol.md` still says that one control is built for each
independently verified TSS. Under R-184 the anchor is the declared index. That protocol
needs its own successor, as R-163 lists, before any `recon` build runs.

## 9. Limitations

The limitations of v1 §9 still apply: short overlaps, dependence with no sequence trace,
and windows of one locus that share fewer than 65 nt.

v2 adds these:

- **Untested pretraining configuration.** pool(C) is about ten times train(D). The locked
  local configuration of D may underfit it (R-186).
- **Unannotated promoters.** `genomic_gc_matched` controls carry positive-unlabeled
  uncertainty, which is larger in poorly annotated organisms (R-163).
- **One source dominates.** About 85% of the pretraining positives come from one source
  procedure (PPD). The tier-1 no-iPro-MP sensitivity bounds its effect.
- **Unequal test balance.** MCC is not comparable between the 1:1 `recon` tests and the
  source tests, so AUROC is reported beside MCC (R-185).

## 10. Owner decisions before any gate opens

1. Approve this design (done, R-188).
2. Confirm that no shared-source pair crosses clusters (§3.4).
3. Approve the pretraining inner-fold construction (§3.5). It is v1's open point 4.
4. Decide R-163 point 2b, the epoch and final-fit rule, after the final-fit pilot.
5. Authorize the `negative_control_protocol` successor and the 36 `recon` builds, each
   separately.
6. Authorize the pooled search, the ledger build, and the residual audit, each separately.

## 11. Cost estimate

These figures are not measured.

- **Records.** About 0.6 million records of 81 nt:
  - 357,245 in the `orig-common-v1` identity (F-183);
  - about 0.25 million in the `recon` identities, roughly two per positive.
- **Search.** One pooled MMseqs2 run, with the settings that searched 357,245 records in the
  C6 audit (R-156).
- **Hamming.** Run on the GPU one-hot kernel. (a1) is a separate run.
- **Ledger.** One row per pair, generated per cluster. Per-cluster pools are derived without
  a new search.
- **Training.** Training dominates, and it belongs to the training contract:
  - pretraining at most 30 times per seed and model group in the primary analysis (R-186);
  - tier 1 adds about 1.1 times the primary transfer cost;
  - tier 2 is bounded by 3 seeds and the pool-change rule.

## References

- `specs/cross_dataset_neighbor_exclusion.md` (v1)
- `specs/homology_grouping_protocol.md`
- `specs/negative_control_protocol.md`
- `specs/statistical_evaluation_protocol.md`
- Decisions R-157, R-158, R-162, R-163, R-170, and R-180 to R-186
- Findings F-183, F-184, F-189, and F-192
