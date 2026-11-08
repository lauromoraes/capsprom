# Cross-Dataset Neighbour Exclusion

## Status and scope

Design draft (2026-11-08, log R-100). Machine-readable contract:
`configs/cross_dataset_neighbor_exclusion_v1.yaml`, every gate false. It has
no state file, so it is not yet immutable. Nothing in this document has run
on real data. It changes no build, partition, contract, or run. It becomes
binding only through a successor of `configs/evaluation_protocol_v4.yaml`
that adopts a global model.

Scope: the 13 prokaryotic 81-nt datasets of the active eligibility scope
(`configs/dataset_eligibility_manifest_v3.yaml`, which inherits the 18
eligible datasets of v1): the 11 CDBProm datasets and CNNProm *B. subtilis*
and *E. coli*. The five 251-nt eukaryotic datasets, the three
graphpro-reconstructed-v3 candidates, and the development panel
`cnnprom-ecoli-sigma70.recon-genomic-v2` are out of scope. Adding any of them
needs a new version (§9).

## 1. Problem

The dependency cluster of `configs/dataset_dependency_manifest_v4.yaml` has
two roles today:

1. **Leakage barrier.** Per-dataset models never train on another dataset, so
   records that align across datasets cannot leak. A global model trained on
   the pooled training partitions loses this barrier. CDBProm
   *S. Typhimurium* has 294 records with an alignment neighbour in CNNProm
   *E. coli*, *K. pneumoniae* 214 in *S. Typhimurium* and 173 in *E. coli*,
   and CDBProm *B. amyloliquefaciens* 72 in CNNProm *B. subtilis* (R-033,
   F-114). A global model evaluated on one of these test sets would have
   trained on near copies of its test records.
2. **Inference unit.** Dataset effects within a cluster are aggregated before
   cross-dataset tests, because related datasets are not independent.

This design replaces role 1 for a global model with record-level exclusion.
Role 2 stays with the dependency cluster (§6). Within-dataset dependence stays
with homology grouping (`specs/homology_grouping_protocol.md`); this design
adds nothing inside a dataset.

## 2. Principle

When dataset D is evaluated, the global model must not train on, or be
selected with, any record of another dataset that is linked to any record of
D. The exclusion set E(D) is defined by sequence similarity at the record
level, with the same thresholds that define within-dataset homology groups,
so that the barrier across datasets is the same as the barrier inside a
dataset. Where datasets share their original source, similarity is not a
sufficient criterion and the whole dataset is excluded.

E(D) is specific to D. A record excluded for D stays valid for every other
evaluated dataset, including its own.

## 3. Method

### 3.1 Records

Every record of the 13 datasets enters, train and test, with its label and
its partition in the active grouped build. Record identifiers are namespaced
as `<dataset_id>:<record_id>` so that they are unique across datasets.
Sequences are the domain windows the model sees (81 nt).

### 3.2 Cross-dataset edges

One pooled search over all records. An edge joins records r and s of
different datasets when any of the following holds:

| Edge type | Criterion |
| --- | --- |
| `exact_forward` | identical sequences |
| `exact_reverse_complement` | r equals the reverse complement of s |
| `hamming` | Hamming distance ≤ ⌊0.20 × L⌋ (16 at 81 nt) on either strand, equal lengths only, exact pigeonhole index |
| `alignment` | MMseqs2 hit with identity ≥ 0.80 and coverage ≥ 0.80 of both sequences (`--cov-mode 0`), both strands |

Exact identity is a special case of the Hamming edge. It is kept as its own
type because the ledger reports it separately and because it is the evidence
the earlier manifests used. MMseqs2 parameters are those pinned in
`configs/homology_grouping_v1.yaml` (§4 of the homology protocol): `easy-search`,
`--search-type 3`, `--strand 2`, `-k 9`, `-e 0.001`, `--max-seqs 1000`, the
run failing if any query reaches the cap, and `--split-memory-limit 3G`.
Self-hits and same-dataset hits are dropped; same-dataset dependence is the
homology grouping's concern. The binary is the one pinned by every grouped
build (SHA-256 `b7ef6e0e…`).

Edges are label-blind. A neighbour of either label is excluded: a same-label
neighbour leaks a near copy of the answer, and an opposite-label neighbour
leaks a contradicting copy whose effect on the test score has no known sign.

Genomic-overlap edges are not used in v1. Cross-dataset pairs in scope come
from different organisms or from assemblies that are not verified for all
datasets (F-104, F-145), and the edges of §3.2 already join records whose
windows share 65 nt or more.

### 3.3 Exclusion set

For an evaluated dataset D with record set R(D), train and test:

```text
N(D) = { s : s in R(D'), D' != D, and an edge joins s to some r in R(D) }
S(D) = union of R(D') over every D' that shares a source pool with D
E(D) = N(D) ∪ S(D)
```

Neighbours of D's training records count, not only those of its test
records, because D's training records are the validation records of the
global inner folds (§3.5). A neighbour of a training record of D in another
dataset's training partition would otherwise leak into model selection.

Because E(D) uses every record of D and of the other datasets, it does not
depend on any partition. A successor build that regroups a dataset (for
example to close the genomic-overlap crossings of F-145 and F-148) changes
the training pools and the partition columns of the ledger, not E(D).

### 3.4 Shared source pools

Rule `shared_source_pool` of the dependency manifest puts datasets derived
from one source pool into one cluster. Alternative transformations of one
pool can share records that no longer align (different crops, shifted or
reverse-complemented windows, regenerated negatives from the same loci), so
a similarity search cannot be trusted to find every dependent record. When D'
shares a source pool with D, all of R(D') enters E(D), and the ledger records
each such record with edge type `shared_source_pool`.

Dependency manifest v4 names the rule but does not record, per cluster,
whether a join came from a shared pool or from observed overlap. The two
multi-dataset clusters in scope, `bacillus-cross-source` and
`enteric-cross-source`, were formed from observed exact or alignment overlap
between CDBProm and CNNProm and between CDBProm organisms (R-033, F-114).
This draft therefore declares no shared-source pair among the 13 datasets.
The owner must confirm this list before the gate opens (§10). If the
development panel ever enters scope, it shares its positives with
cnnprom-prokaryotic-Ecoli (F-137) and the rule applies in both directions.

### 3.5 Training and selection for D

When D is evaluated:

- the global training pool is train(D) together with every train(D'), D' ≠ D,
  minus E(D);
- test(D) is unchanged; E(D) never removes a record from test(D);
- test partitions of other datasets never enter training, whatever E(D) says;
  their neighbours are in the ledger for completeness;
- global inner folds are built over the retained training pool with groups
  equal to the connected components of the within-dataset homology groups
  joined by the cross-dataset edges of §3.2 among retained records, so no
  pair of linked records straddles a fold boundary; folds are stratified by
  dataset and label, five folds, seed 42;
- model and epoch selection use only these folds. No test outcome of any
  dataset selects anything.

This yields one global model per evaluated dataset, configuration, and seed:
13 training pools rather than one. §10 lists a single-pool alternative.

### 3.6 Exclusion ledger

One row per (evaluated record, excluded record) pair, plus one row per record
excluded by a shared source pool. Fields are listed in the contract. The
ledger stores record identifiers, labels, partitions, and edge measurements,
never sequences. It is generated, hashed, and not committed. The training
pool for D is a pure function of the ledger and the build, so its SHA-256 is
recorded with every global run.

## 4. Parameters

Primary parameters copy homology grouping v1 and the Hamming rule of
`configs/homology_grouping_v1.yaml`. Their rationale is in §4 of the homology
protocol and is not restated. The single addition is the exact-identity edge
type, which changes no edge set.

## 5. Predeclared sensitivity analyses

Fixed before any global model is trained or any test result is seen:

- **(a) Looser thresholds.** Two variants, each a full rerun of §3:
  - (a1) identity 0.60 at coverage 0.80, with the Hamming edge at
    ⌊0.40 × L⌋ (32 at 81 nt), its ungapped equivalent;
  - (a2) identity 0.80 at coverage 0.50, Hamming edge unchanged.
  At 81 nt, a random pair of uniform sequences reaches 32 or fewer
  mismatches on one strand with probability 1.5 × 10⁻¹¹, or about 0.02
  expected chance edges over the roughly 6.6 × 10⁸ pairs and two strands in
  scope, so (a1) creates almost no chance edges for uniform DNA. Low-complexity
  and AT-rich windows raise this probability, and (a1) reports how many of
  its edges join low-complexity records. MMseqs2 recall at 0.60 is
  limited by `-k 9` and `-e 0.001`; the sensitivity run records the share of
  (a1) Hamming edges that alignment misses, as F-090 did for the primary
  setting.
- **(b) Whole-cluster exclusion.** E(D) is every record of every other
  dataset in D's dependency cluster, together with N(D) of the primary rule.
  This reproduces the barrier of the per-dataset models for cluster members
  and bounds what record-level exclusion leaves.

Each sensitivity reports, per evaluated dataset, the size of E(D) by source
dataset and label, and the test metrics side by side with the primary rule.
None of them selects a model or a rule.

## 6. Inference unit

The dependency cluster of the active dependency manifest stays the primary
unit of cross-dataset inference. In scope, the 13 datasets form 10 clusters
(`enteric-cross-source` with three datasets, `bacillus-cross-source` with two,
eight singletons), which meets the minimum of ten for the Wilcoxon test.
Exclusion makes training pools independent of linked records; it does not
make test sets independent, since linked records stay in their own test
partitions. The dataset is the unit of a predeclared sensitivity analysis
(13 units).

Any change to the primary unit requires a residual dependence audit, decided
and run before any test result. Its minimum content:

- cross-dataset edges between the test partitions of every pair of datasets
  that the change would treat as independent, by edge type and label;
- the share of each pair of training pools that the two global models share,
  which measures how much the per-dataset effects are correlated through
  training;
- the decision rule that turns these counts into independent units, fixed in
  the contract before the audit runs.

## 7. Bias of the removal

E(D) removes exactly the training records that are most similar to D. The
global model evaluated on D therefore sees less in-distribution training data
than a model trained without exclusion, and less than D's own training
partition supplies to a per-dataset model when D's cluster contains other
datasets. The estimate is expected to be conservative. The size of the bias
is not known and varies by dataset: it is largest for members of
`enteric-cross-source` and `bacillus-cross-source` and near zero for the
singleton clusters, which have few or no cross-dataset neighbours (F-114).
Removal can also shift the class balance of the training pool, because
conserved promoters are more likely to align across related organisms than
downstream negatives (most cross-dataset hits in F-114 are same-label
positives).

Every report of a global model states, per evaluated dataset: |E(D)| by
source dataset, label, and edge type; the retained training size and class
balance; and the direction of the expected bias. A comparison between the
global model and per-dataset models is reported with this caveat and is not
read as a pure effect of pooling.

## 8. Relation to the dependency manifest

| Role | Per-dataset models | Global model under this design |
| --- | --- | --- |
| Leakage barrier across datasets | separate training sets | E(D), record-level, plus whole datasets for shared source pools |
| Leakage barrier within a dataset | homology groups | homology groups, unchanged |
| Inference unit | dependency cluster | dependency cluster (primary), dataset (sensitivity) |

The dependency manifest is read, never edited. Its cluster identifiers define
sensitivity (b) and the inference unit. Its `shared_source_pool` rule defines
S(D), through the explicit list in the contract. Any cluster change goes into
a successor manifest, and this contract then needs a successor version too.

## 9. Limitations

- Coverage 0.80 misses overlaps shorter than 65 nt between datasets; (a2)
  bounds this.
- Exclusion does not catch dependence that leaves no sequence trace, such as a
  shared regulon or a shared annotation pipeline. The shared-source rule
  covers only declared pools.
- Sequence edges ignore genomic coordinates; two windows of the same locus
  that share fewer than 65 nt across datasets are not linked.
- The 13 training pools differ, so per-dataset effects of the global model
  are not computed on one model. The correlation that a shared training pool
  induces between those effects is not modelled; the cluster unit mitigates
  it for linked datasets only.
- Eukaryotic datasets, candidates, and development panels are out of scope.
  Extending the scope needs a new contract and a new pooled search, because E(D)
  depends on every dataset in the pool.

## 10. Owner decisions before any gate opens

1. Confirm that no pair of the 13 datasets shares a source pool, or name the
   pairs.
2. Confirm how rule (a) is read: two variants (a1, a2) as above, and whether
   the Hamming edge loosens with identity in (a1).
3. Choose between one global model per evaluated dataset (13 training pools,
   this draft) and one model trained without the union of all E(D), which
   tests every dataset with a single model at the cost of removing every
   linked training record for everyone.
4. Approve the global inner-fold construction of §3.5.
5. Approve the content of the residual dependence audit of §6.
6. Decide whether test partitions of other datasets may ever enter the global
   training pool (this draft says never).
7. Choose the partition source: grouped build v1 for twelve datasets and v2
   for CNNProm *E. coli*, or a successor build that closes the
   genomic-overlap crossings of F-145 first.

## 11. Cost estimate

Not measured; derived from file counts and earlier runs.

- **Records.** About 36,200 records of 81 nt (sum of the v3 filtered counts
  in the file names that grouped build v1 pins), 2.9 million nucleotides.
- **Search.** One pooled all-versus-all run. R-033 already searched a larger
  pool, all 18 eligible datasets at 81 nt, with the same settings on the
  6 GB audit workstation, so memory is not a constraint. Expected wall time
  is minutes, under an hour at worst. The hit table has at most 1,000 hits
  per query and is expected to stay well under 100 MB.
- **Hamming, primary.** 17 blocks of 4 to 5 nt give about 2,000 candidates
  per record over both orientations, or about 7 × 10⁷ distance checks in the
  existing pure-Python index: minutes for uniform sequences, under an hour
  with the skew of AT-rich and low-complexity windows. Same-dataset pairs
  are computed and dropped.
- **Sensitivities.** (a2) and (a1) each repeat the search. The (a1) Hamming
  bound of 32 makes the pigeonhole blocks 2 to 3 nt long, so nearly all
  6.6 × 10⁸ pairs become candidates. A vectorized one-hot kernel needs about
  8.5 × 10¹¹ multiply-accumulates over both strands, minutes on a CPU in
  chunks; the pure-Python index would take many hours. (b) needs no search.
- **Ledger.** One row per cross-dataset pair. F-114 counts suggest
  thousands of rows, a few hundred kilobytes.
- **Training, the dominant cost.** With about 29,000 training records, each
  of the 13 pools is about ten times a pilot *E. coli* training set. Scaling
  F-151 linearly (1,648 s over 4,576 epochs, about 0.4 s per epoch for
  CapsProm on pilot inner folds of about 2,500 records on the RTX 3060)
  gives about 4 s per epoch, about 20 minutes for five inner folds and one
  final fit at up to 50 epochs, and about 45 GPU-hours for 13 pools and 10
  seeds of one CapsProm configuration.
  CNNProm costs about two thirds of that. The single union pool of §10.3
  divides training cost by 13.

## References

`specs/homology_grouping_protocol.md`; `specs/statistical_evaluation_protocol.md`;
`docs/dataset_dependency_audit.md`; findings F-114, F-126, F-137, F-145, F-148.
