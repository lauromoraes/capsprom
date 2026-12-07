# Primary-kernel pilot (pilot J, from lever X4; proposal)

## Status

Drafted 2026-12-07 at the owner's request: "tenho interesse em explorar kernels menores" and
"aceito", then "Corrigir e reduzir" after the correction R-784 removed the convolution-kernel
lead. The kernel test is reduced to the primary kernel, and moves out of the consolidation
pilot (R-782, arm K5). Nothing runs before a contract is approved and a release opens a gate.

## 1. Question

Does a primary-capsule kernel one step below the frozen space (5 instead of 7) raise the
inner-validation MCC of the G3 lock on the datasets whose search criterion leans toward small
primary kernels?

## 2. Evidence

- **Lean.** Over the 36 G3 search ledgers, the median Spearman correlation of the primary
  kernel with the criterion is −0.20, with 15 datasets below −0.3 and 4 above +0.3 (R-784).
  The convolution kernel shows no trend (−0.05).
- **Edge.** The frozen space allows primary kernels 7 to 15 (`configs/capsprom_g3_frozen_space_v1.yaml`);
  12 of the 36 locks sit at 7 (R-780). Kernel 5 has never been fitted for G3.
- **Size of the room.** The criterion is one seed; the best trial exceeds the lock by a median
  0.007 (R-780), and the between-seed SD of the lock reaches 0.06 (F-193). A gain, if any, is
  expected near δ.

## 3. Design

- **Anchor (J0).** The G3 refit v3 inner folds as run (`configs/capsprom_g3_local_final_v3.yaml`,
  plan `outputs/remote_snapshots/capsprom_g3_local_final_v3/plan_state.json`), not rerun. One
  equivalence-check job reruns a v3 fold first: best epoch equal and best validation MCC within
  1e−12, or the run stops (as in pilot Z).
- **Arm (J1).** The lock of each dataset with `primary_kernel` 5 and nothing else changed:
  same v3 training (F1, SB2, twice the lock's rate), data, folds, epoch rule, patience.
- **Datasets (fixed by rule, from the search ledgers only).** The six datasets whose lock sits
  at primary kernel 7 with the strongest negative lean (Spearman −0.59 to −0.45):
  iPro-MP 17 *S. meliloti*, CDBProm *K. pneumoniae*, iPro-MP 18 *S. aureus*, iPro-MP 14
  *P. riograndensis*, iPro-MP 04 *C. jejuni* RM1221, CDBProm *S.* Typhimurium. All six are in
  the primary analysis scope.
- **Seeds.** 13, 29, 71 of the v3 run seeds. Seed 42 is left out because it is the search
  seed that produced the lean, so the pilot does not re-read the noise it was selected on.
- **Folds.** The five inner folds of train(D). Test partitions are never read.
- **Size.** 6 datasets × 3 seeds × 5 folds = 90 fits plus one check job, about 1 to 2 h of
  one GPU, rough.

## 4. Decision rule (predeclared)

Per dataset, the median over seeds of the paired difference J1 − J0 of the five-fold mean
best validation MCC. J1 **helps** if the difference is at least +0.01 on at least two of the
six datasets, below −0.01 on none, and no dataset gains collapsed folds (best validation MCC
below 0.05) over J0. A helping J1 supports only a successor G3 contract (a widened primary
kernel axis on all 36 datasets); this pilot adopts nothing.

## 5. Limits

- The datasets were chosen for their lean on the same inner folds (seed 42); the other seeds
  reduce, but do not remove, the regression-to-the-mean risk. A null is the expected outcome
  if the lean was noise.
- One value (5) only; kernel 3 and the interaction with the primary stride are not tested.
- The rule is on inner validation, which the G3 locks were selected on.

## 6. Code needed before a contract

- A pilot runner on the pattern of `capsprom.modeling_pilot_z` (prepare, run with the
  equivalence check, decide), reusing the v3 inner-fold jobs as the anchor.
- Check that the model contract accepts a primary kernel outside the frozen space when the
  pilot sets it explicitly, and that the primary-capsule output length stays positive at
  kernel 5 for each lock (stride 1 in all six).

## 7. Timing

The G3 refit v3 test evaluation is prepared (R-776). A J1 gain could only enter a successor
version; read this pilot before authorizing that release if a change before the test is
wanted.
