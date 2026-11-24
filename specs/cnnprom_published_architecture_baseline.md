# CNNProm Published-Architecture Baseline Beyond the Pilot

## Status and scope

Design approved; model implemented (logs R-122, R-123, R-129). The project owner accepted the
framing and approved coverage rule C1 on 2026-11-09. The 36 prokaryotic datasets are
covered by training contract v2 (R-234, R-235) and by three G1 local execution
contracts, `configs/g1_local_cnnprom_{table2_ecoli,table2_bacillus,usual}_v1.yaml`
(R-284; approved in design, R-285). No release exists and no gate is open.

This spec extends `specs/cnnprom_baseline_pilot.md` from the *E. coli* pilot to the other
collections. Everything that spec fixes (sources, D2 to D10, deviations, and what the
comparison cannot claim) applies to every architecture here unless this spec says
otherwise.

The rule is fixed before any test result of any collection other than the pilot. The
pilot itself has no test result yet.

## Framing

The baseline is the **configuration the authors published for each dataset**, trained
under this project's protocol. It is not the authors' tuned model, and the comparison
with CapsProm is descriptive.

The approved wording for results is:

> As a baseline we use the architecture that Umarov and Solovyev (2017) published for
> each dataset, where one exists. The procedure that selected these architectures was
> not reported. They were chosen under partitions, negatives, and criteria different
> from ours, on data that overlap our test sets. Training hyperparameters that the
> article does not give follow the choices in `specs/cnnprom_baseline_pilot.md`. The
> comparison is descriptive.

## Architectures from Table 2

Table 2 of the article gives one architecture per dataset. The text adds that the
architecture usually had one layer of 200 filters of length 21 with pooling 2, and that
two or three layers were sometimes used "to get a proper balance of accuracy" between
classes. Notation is filters, length, pooling; `/` separates layers; pooling 0 means no
pooling (D1).

| Table 2 row | Collection | Window | Architecture | Output shapes | Parameters |
| --- | --- | --- | --- | --- | --- |
| *E. coli* σ70 | `cnnprom-ecoli-sigma70` | 81 | 100,7,0 / 150,21,12 | 75×100, 55×150, 4×150, 600 | 395,236 |
| *B. subtilis* | `cnnprom-bacillus-subtilis` | 81 | 100,15,2 / 250,17,2 | 67×100, 33×100, 17×250, 8×250, 2,000 | 687,736 |
| Human TATA | none in the local data | 251 | 200,21,4 | 231×200, 57×200, 11,400 | 1,476,586 |
| Human non-TATA | `cnnprom-human-non-tata` | 251 | 300,21,231 | 231×300, 1×300, 300 | 64,286 |
| Mouse TATA | `cnnprom-mouse-tata` | 251 | 200,21,6 | 231×200, 38×200, 7,600 | 990,186 |
| Mouse non-TATA | `cnnprom-mouse-non-tata` | 251 | 100,15,2 / 250,21,2 | 237×100, 118×100, 98×250, 49×250, 12,250 | 2,099,736 |
| *Arabidopsis* TATA | `cnnprom-arabidopsis-tata` | 251 | 200,21,4 | 231×200, 57×200, 11,400 | 1,476,586 |
| *Arabidopsis* non-TATA | `cnnprom-arabidopsis-non-tata` | 251 | 200,21,2 | 231×200, 115×200, 23,000 | 2,961,386 |

Every architecture then has the dense ReLU layer of 128 units and two sigmoid outputs.
Parameter counts were computed with PyTorch layers of these shapes. The *E. coli* count
matches the implemented model.

The eukaryotic rows assume the 251 nt windows of `specs/sequence_window_policy.md`,
which equal the article's eukaryotic window. The Human non-TATA pooling of 231 supports
this: it equals the 231 positions left by a length-21 filter on 251 nt, so it is global
max pooling. These rows do not apply to the earlier 81 nt eukaryotic builds, which stay
`window_81nt` provenance.

A Table 2 row applies only to the collection it was reported on. `cnnprom-mouse-tata-dbtss`
has no row.

## Coverage rule

**C1, approved (log R-123).** A collection without a Table 2 row uses the usual
architecture from the article's text, 200,21,2, labeled `cnnprom_usual`. At 81 nt it has
785,386 parameters (61×200, 30×200, 6,000); at 251 nt it equals the *Arabidopsis*
non-TATA row (2,961,386). This covers the CDBProm, iPro-MP, Bhandari, EPD, GraphPro, and
DBTSS collections and any later one.

**C2, rejected.** Collections without a row would get no CNNProm baseline.

C1 was chosen because the usual architecture is the authors' own default, chosen
before any data of this project, and because it does not leave most datasets without a
CNN baseline. The *E. coli* row is not reused for other bacteria: that would claim a
transfer the article does not make.

## Labels and reporting

- `cnnprom_table2` is the architecture of a Table 2 row on its own collection.
  `cnnprom_usual` is the usual architecture.
- Results are reported per dataset with the label. A summary across datasets reports the
  two labels as separate strata or names CNNProm as a family of configurations. It never
  presents them as one model.
- **Sensitivity S1.** `cnnprom_usual` also runs on the Table 2 collections. If a
  conclusion holds under both labels, the open question of how Table 2 was selected
  matters less. S1 is descriptive and never selects a configuration.
- The matched CNN of `specs/substitution_sensitivity_protocol.md` stays the only
  comparison that addresses the effect of capsules.
- These comparisons are descriptive. A confirmatory role needs a versioned contract that
  names it before any test result. `specs/model_group_selection_protocol.md` (R-149)
  proposes G1 as the comparator of its two primary contrasts; the campaign contract would
  carry that role.

## Local and global settings

R-149 defines two settings for the comparison with CapsProm:

- **Local.** One model per dataset: `cnnprom_table2` where Table 2 has a row for the
  collection, `cnnprom_usual` elsewhere (C1). On the 13 prokaryotic datasets this differs
  from the usual architecture only on CNNProm *E. coli* and *B. subtilis*.
- **Global.** One model trained on the pooled training data of all datasets and tested on
  each. It uses `cnnprom_usual`, because Table 2 has no pooled row. The article trained one
  model per organism, so this model follows the article in architecture only. It needs the
  cross-dataset exclusion of `specs/cross_dataset_neighbor_exclusion.md` before it can run.

## Required caveats

Each report that uses this baseline states these points.

1. **Selection not reported.** The article does not report how the architectures were
   chosen: there is no search space, budget, or selection data. Validation data chose only
   the number of epochs. Test Sn and Sp are reported next to each architecture, so test
   use in the choice cannot be excluded. "Calibrated" is an inference. The text speaks of
   the configuration published for the dataset.
2. **Other problem.** Selection used random 70/10/20 partitions, the source negatives,
   and a balance of Sn and Sp. This project uses homology-grouped partitions, genomic
   controls, and MCC. A configuration that suited those conditions need not suit these,
   above all on genomic panels.
3. **Incomplete package.** Only the architecture was published. Learning rate,
   convolution activation, initialization, and the epoch rule come from D3, D5, D7, and D9.
   Any tuning by the authors covered the whole package, and this baseline inherits only
   part of it.
4. **Data overlap.** Table 2 was chosen on the CNNProm data, which contain this project's
   positives and native negatives, test records included. This may favor CNNProm on the
   native panels of every CNNProm collection, not only *E. coli*.
5. **Asymmetric budgets.** CapsProm has no per-dataset tuning: its learning rate of
   0.0001 was fixed once, against capsule saturation, for every dataset. The comparison is a
   per-dataset CNN configuration against a global CapsProm configuration. If CapsProm is
   tuned per dataset later, the report states each side's budget: how many
   configurations, on which data, and by which criterion. Without that, "tuned against
   tuned" cannot be checked.
6. **Partial coverage.** Seven Table 2 rows have a local collection. Human TATA has no
   local data. Every other collection follows the coverage rule.
7. **Family of models.** Across datasets, CNNProm is a set of configurations.

## Before implementation

- Done (R-129): `CnnPromLayered` (`cnnprom_layered`) takes a list of layers, each with
  filters, length, and pooling, where pooling 0 means none. It covers all of Table 2 and
  the usual architecture. The pilot's `CnnProm` stays unchanged, so the *E. coli* state
  hashes and checkpoints stay valid. The `cnnprom_table2` and `cnnprom_usual` labels
  belong in each contract, not in the model.
- Each collection needs its own versioned contract with closed gates. They are created
  only after this rule is approved and the collection's build and protocol exist.
- Batch size 16 applies to every architecture, because the article states it for all.
