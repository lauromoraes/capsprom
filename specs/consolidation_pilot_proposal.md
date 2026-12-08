# Consolidation pilot (pilot K; proposal)

## Status

Drafted 2026-12-07 at the owner's request ("Desenhe o piloto de consolidação"). It implements
the consolidation pilot of `specs/capsprom_consolidation_and_promoter_capsules_proposal.md`
section 2.2, with levers X2 and X3 of section 2.3 as further arms (R-782). The kernel arm K5
was dropped after R-784 corrected the X4 kernel lead; kernels go to a separate primary-kernel
pilot (pilot J, R-785). The owner accepted the six recommendations of section 8 ("Aceito as
seis", R-825); the contract `configs/modeling_pilot_k_v1.yaml` is drafted and awaits approval.
Nothing is run, and no gate, release, dataset, or split changed. No test partition was read.

## 1. Question

Does one predeclared change to the input or the first layer of the G3 lock raise its
inner-validation MCC by at least δ = 0.01 on two of the three shared pilot datasets, without
costing the third?

## 2. Evidence

- **Second input (A4).** Pilot P's multi-branch CapsProm, one-hot plus a 3-mer and GC vector
  branch fused at the capsule set, gave +0.010, +0.030 and +0.026 over the one-hot model, and
  +0.042 and +0.031 over its permuted-vector control on the two larger datasets (R-239, F-213).
  It is the only signal above seed noise in the cross-pilot comparison (proposal section 1.3,
  reading 5). It ran on an older data identity, at the reference configuration, and without F1
  or SB2; it was never combined with a G3 lock.
- **Shift augmentation (X2).** Never tested. Reverse-complement augmentation hurt because the
  windows are oriented (F-226); a shift of a few nucleotides keeps the orientation and mimics
  the uncertainty of the annotated TSS. The risk is blurring the position signal the lock uses
  (F-203).
- **Exponential first-layer activation (X3).** Exponential activations in the first
  convolution give cleaner, more robust motif filters in genomic CNNs (Koo and Ploenzke 2021).
  It is a one-line change; its risk is a slow start, which F1 and SB2 now guard against.
- **Smaller kernels (X4), dropped.** R-780 read a lead toward smaller kernels; R-784 found its
  rank correlations biased by ties. The convolution-kernel lead is gone, and on the trio the
  primary kernel points the other way, so no kernel arm is run here. The separate primary-kernel
  pilot (pilot J, R-785) takes the question on the datasets with the strongest lean.
- **What is already settled.** Label-noise losses (R-777), the seed ensemble (R-670), residual
  stem blocks (R-647), stem normalization (R-485), BatchNorm before the squash (R-754), weight
  decay, dropout, OrthCaps pruning and RC equivariance are not repeated here.

## 3. Setting

- **Model and training.** The G3 lock of each dataset under the G3 refit v3 training (F1, SB2,
  twice the lock's rate, Adam, patience 15, at most 50 epochs), five inner folds of training
  contract v2, epoch chosen on validation MCC (rule A).
- **Datasets (3).** The shared trio of pilots Q to Y: *C. pneumoniae* (CDBProm), *E. coli* σ70
  (CNNProm) and *P. putida* (iPro-MP 15), all `orig-common-v1`. *P. putida* sits at a label-noise
  ceiling (F-227, R-777), so in practice an arm must gain on the two others.
- **Seeds.** 13, 29, 42, 71 and 101, the first five run seeds of the refit v3.
- **Validation.** Unchanged for every arm: original windows, no augmentation.

## 4. Arms

Each arm changes one thing on top of the v3 lock, with one predeclared value (no tuning).

| Arm | Change | Value | Code |
| --- | --- | --- | --- |
| K0 | anchor: the G3 refit v3 inner folds as run | — | reused |
| K1 | second input: the A4 3-mer and GC branch fused at the capsule set | pilot P branch size | `BranchCapsProm` exists; joins the G3 engine with F1 and SB2 |
| K2 | information control for K1: the same branch with its vector permuted across records (A6) | one permutation per fold job | exists |
| K3 | shift augmentation of training windows | uniform shift in {−2, …, +2} nt per row and batch, vacated positions zero | new, about 20 lines |
| K4 | exponential activation after the first convolution | exp in place of ReLU | new, one option |

- **K0 reuse.** The 75 anchor fold results come from the pinned v3 plan, not rerun. Before any
  new fit, one anchor job (*C. pneumoniae*, seed 13, fold 0) is rerun on the pilot's host and
  interpreter; its best epoch and best validation MCC must equal the plan's within 1e-12, or the
  run stops (the check of pilots V and Z).
- **K2 is read only with K1.** A K1 gain counts as information from the second input only if
  K1 − K2 also reaches +δ on the same datasets.
- **Out of scope.** The SparseCapsProm head T3-i6-o16 (a parsimony variant, not a gain; the T0
  readout R-752 already covers smaller capsules), combinations of arms, pretraining (X6), and kernel sizes (the separate
  primary-kernel pilot).

## 5. Size and cost

3 datasets × 4 new arms × 5 seeds × 5 folds = 300 fits, plus one check job. *P. putida* holds
most of the rows; from pilot Z's fit times (316 fits in 3.5 h, mostly on larger sets), about
2 to 3 h on one GPU, rough. Host as decided by the owner (section 8).

## 6. Readout

- **Estimate.** Per (dataset, arm), the median over seeds of the paired difference (Kk − K0) of
  the five-fold mean best validation MCC.
- **Rule (δ = 0.01), per arm.** Helps when the difference is at least +δ on at least two of the
  three datasets and not below −δ on any, with no more collapsed folds (best validation MCC
  below 0.05) than K0 in any dataset. K1 additionally needs K1 − K2 ≥ +δ on the same datasets.
- **Descriptive.** Best epochs and late starts; parameters and fit time per arm; the seed SD;
  for K3 and K4, the first-layer filter match to the σ70 −10 and −35 boxes.
- **Reading limits.** Five seeds give little power near δ; three datasets are a narrow base.
  A helping arm supports only a successor G3 contract on all 36 datasets (a v4 refit), never a
  change of v3.

## 7. Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| The A4 gain was the reference configuration's, not the lock's | K1 null at the lock | K2 control; the rule needs two datasets |
| The vector branch carries GC, which the reconstructed negatives equalize (F-203) | a gain that does not transfer to the GC-matched test negatives | reported as a limit; a successor contract reads it on both negative types |
| Shift blurs position | K3 loses on the position-driven datasets | one moderate value; validation unshifted |
| Exponential activation overflows or starts late | collapse or late start | F1 and SB2 in the anchor training; collapses counted in the rule |
| Forking paths: arms chosen from earlier results on the same trio | optimistic reading | rule fixed before the run; a gain needs the 36-dataset successor |
| Timing against the v3 test evaluation | a change chosen after test scores would use test outcomes | run and read before the v3 test release is authorized, or treat any gain as a successor only |

## 8. Owner decisions

Answered 2026-12-07: "Aceito as seis" (R-825), each as recommended below.

- D1. Arms: K1 to K4 as above (recommended), or a subset (for example K1 and K2 alone, 150 fits).
- D2. Datasets: the shared trio (recommended, comparable with pilots Q to Y), or the trio plus
  two clean iPro-MP sets (01, 09), which adds 250 fits.
- D3. Seeds: five (recommended; the trio's seed SD is up to 0.007), or three.
- D4. Shift value: ±2 nt (recommended), or ±1 nt and
  ±3 nt as two arms, which adds 75 fits.
- D5. Timing: read this pilot before authorizing the v3 test release (recommended), or open the
  v3 test first and treat any gain as a successor.
- D6. Host: bioserver03 in its queue, or homegpu01. The contract takes bioserver03: the K0
  equivalence check needs the interpreter and GPU of the v3 epoch stage.

## 9. References

- Koo, P. K. and Ploenzke, M. (2021). Improving representations of genomic sequence motifs in
  convolutional networks with exponential activations. *Nature Machine Intelligence* 3, 258–266.
- Research log: R-239 (pilot P), R-647, R-670, R-754, R-752, R-777, R-780, R-784, R-785.
