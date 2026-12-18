# G3 search with capsule-dimension axes (from decision D1; proposal)

## Status

Drafted 2026-12-16 at the owner's request ("Redija a proposta"), after decision D1 was answered
"Espere a busca" (R-996): the G3 refit v3 is not frozen as the best version of Tuned CapsProm
until a G3 search with capsule-dimension axes has run. R-838 points to this step and promotes
nothing. This is a proposal only. Nothing here is approved, versioned, or run; no gate,
contract, release, dataset, or split changes. No test partition is read at any stage below.

## 1. Question

Do the two capsule-dimension axes — the primary-capsule dimension below the frozen space's
lower bound of 8, and the class-capsule dimension, fixed at 16 since the pilot — change the
per-dataset G3 locks? The claim under test is **parsimony at equal MCC**, not accuracy: the
same inner-validation MCC at a fraction of the parameters. Rule B already selects the smallest
configuration within δ = 0.01 of the best, so the question is whether the space it chooses from
is too narrow on these two axes.

## 2. Evidence

| Finding | Source |
| --- | --- |
| Smaller capsules hold the validation MCC of the dense base in all three trio datasets | R-752 |
| Smaller capsules hold for the dense base T0; SparseCapsProm (T3) collapses when `d_in` outgrows `d_out` | R-626 |
| Every one of six datasets has a parsimony region under F1: cells within δ = 0.01 of the lock cell with fewer parameters, no higher collapse rate, and every region holds `d_in` 4 or 6; the smallest cells carry 28 % to 42 % of the lock's parameters | R-838 |
| `d_out` 4 falls more than δ below the lock cell in six cells at `d_in` 4 to 8; `d_out` 32 rises beyond δ only in *C. pneumoniae* i16-o32. H2 holds in part | R-838 |
| Degenerate fits appear only in the sub-grid without F1, mostly at the i16-o32 corner (20 % to 53 % per condition) | R-838 |
| On the G3 search ledgers the primary dimension's best trials lean **high**, against its own negative correlation | R-780 (lever X4) |
| The one widening X4 did point to, a smaller kernel, was tested and does not help | R-826 (pilot J) |

Two things in that table pull in opposite directions, and the proposal does not hide it: R-838
finds parsimony at `d_in` 4 to 6, X4 finds the best trials leaning high. They do not read the
same thing. X4 reads the search ledgers **inside** the frozen range 8 to 11, on a single seed
whose between-seed SD reaches 0.06 (F-193), and ranks by the criterion; R-838 reads a grid
**extended below** that range, over 3,285 fits and six datasets, and ranks by parsimony within
δ. A lean inside a four-value range is weak evidence about values outside it.

**What the screening history adds, and it is the heart of the case.** The current space was not
frozen in ignorance of small primary dimensions: the G3 screening sampled `primary_dim` over
**4 to 16** on 13 datasets (D6, R-151, R-152), and rule A narrowed it to 8 to 11 (R-274, F-219).
So the range this proposal wants back was screened and dropped. Two things have changed since:

1. **The training regime.** The screening and the frozen space (approved 2026-11-24, R-279)
   predate F1, the vote sum over √N (R-485), and SB2, the learned per-class bias (R-593). The
   parsimony regions of R-838 exist **under F1**, and that pilot's degenerate fits appear only
   in its sub-grid **without** F1. The axis was rejected under a regime the project no longer
   uses.
2. **The criterion.** Rule A kept the range of the set within δ of the best *score*. Parsimony
   at equal score is a different question, and it is the one rule B answers at lock time.

**The class-capsule dimension has never been screened at all.** It is not an axis of
`CapsPromSearchSpace`; it sits in `fixed_axes` at 16, inherited from the *E. coli* pilot. The
only evidence on it is R-752 and R-838, both outside the G3 study.

## 3. Design

Three stages, each under its own contract, each stopping if the one before it fails. The staging
follows the project's own pipeline (M-17: screening → frozen space → study), because adding an
axis cannot be an edit to the approved space.

- **S1, dimension screening (new screening version).** The two axes at the G3 locks under v3
  training (F1, SB2, twice the lock's rate), the five inner folds of train(D), seed 42 — the
  screening seed of D6, so the result sits beside the rule-A analysis it would revise. Grid
  rather than Sobol, because only two axes move: `primary_dim` in {4, 6, **the dataset's own
  lock**} and `output_dim` in {8, 16, 32}, 9 cells per dataset, every other axis at each
  dataset's own lock. The lock cell is the v3 inner fold and is not rerun, so the new work is 8
  cells × 5 folds × 13 datasets = **520 fits**. **Recommended: the 13, so the output can revise
  rule A on the same datasets rule A used.**

  *Amended 2026-12-16 when the S1 contract was drafted (R-1008), on two points this section had
  wrong.* The grid took the fixed values {4, 6, 8, 11}, but five of the 13 locks sit at primary
  dimension 10, so for those datasets the lock cell was not in the grid and the comparison was
  not paired; the third value is now each dataset's own lock. And the count of 156 fits came from
  reading one fold per cell, which contradicts section 4's own five-fold rule and could not carry
  a δ of 0.01 against a between-seed SD of 0.06 (F-193).
- **S2, frozen space v2 and the G3 study.** Only if S1 shows a cell within δ of the lock cell
  with fewer parameters on at least a third of the datasets. A new
  `configs/capsprom_g3_frozen_space_v2.yaml` adds `output_dim` as an axis and extends
  `primary_dims` downward, with the ranges S1 reports and owner approval, and a new G3 local
  study reruns the search on all 36 datasets at K = 50, S = 10, the same sampler seed, giving
  new rule-B locks. The space file states that it supersedes v1 for the new study only; v1 and
  its locks stay as the record of what E8 and E9 were run at.

  *Drafted 2026-12-18 after S1 passed at 13 of 13 datasets (R-1045).*
  `configs/capsprom_g3_frozen_space_v2.yaml` takes `primary_dims` [4, 11] and the new axis
  `output_dims` [8, 16, 32]; `configs/capsprom_g3_local_study_v2.yaml` pins it and changes
  nothing else about the study. *Both approved by the owner on 2026-12-18*, once the rider of
  E2 below was settled. The execution gates stay closed: what is left before the search can run
  is code, not a decision — `output_dim` as an axis of `CapsPromSearchSpace`, the positive
  output-length guard, the two tests, and an authorized bounded release naming the host.
- **S3, refit and test.** Only if S2's locks differ from the v1 locks on datasets that matter,
  and only as a separate thesis-scope decision: a refit under v3 training at the new locks and,
  if that is to become the best version, a new test evaluation. This stage is named here so the
  cost is visible from the start; it is not part of what S1 or S2 asks for.

## 4. Decision rule (predeclared)

- **S1 (parsimony, per dataset).** A cell **qualifies** if its five-fold mean best validation
  MCC is within δ = 0.01 of the lock cell's and its trainable-parameter count is below the lock
  cell's, with no collapsed fold (best validation MCC below 0.05) that the lock cell does not
  have. S1 **passes** if at least 5 of the 13 datasets hold a qualifying cell and no dataset
  loses more than δ at its own smallest qualifying cell. The report gives, per dataset, the
  qualifying cells, their parameter ratio, and the axis values; it adopts nothing.
- **S2 (the study's own rule).** Rule B as it stands, unchanged: the smallest configuration
  within δ = 0.01 of the best trial. The comparison that matters afterwards is descriptive —
  new lock against v1 lock, in MCC and in parameters, per dataset.
- Nothing in S1 or S2 may be read as performance, and neither stage promotes a configuration.

## 5. Limits

- **The cascade is the real cost.** New locks mean the configuration behind the thesis's
  routing ablation (E8, R-864) and token-representation ablation (E9, R-867, R-960) is no longer
  the selected one. Those readings do not transfer. Either they stay reported at the v1 locks,
  with the difference stated, or they are rerun at a cost nobody has budgeted.
- The search criterion is a single-seed estimate whose between-seed SD reaches 0.06 (F-193), and
  rule-B gains over the lock are below δ by construction (R-780). A null is a likely outcome.
- S1 holds every other axis at the lock, so it answers "do smaller capsules hold **at the
  lock**", not "does the optimum move" — interactions with the kernels and the routing
  iterations are not read. S2 is what reads those, and only if S1 passes.
- `d_out` 32 at `d_in` 16 is where R-838 saw degenerate fits without F1; if S2's space admits
  that corner, the collapse rate per cell must be reported with the locks.
- The screening datasets are 13 of the 36; a space frozen on them is applied to all 36, as v1
  already is.

## 6. Code needed before a contract

- **`output_dim` must become an axis of `CapsPromSearchSpace`.** It is in `fixed_axes` today,
  so promoting it changes `base_axes`, the axis count, and therefore the Sobol and TPE sampling
  of every point — which is why this is a new screening and a new frozen-space version, not an
  edit. The `d_out` axis written for the dense-base search (R-643) is the precedent to follow.
- A frozen-space v2 config with a test on the pattern of `tests/test_g3_frozen_space_v1.py`,
  checking v2 against the S1 report and its pins.
- An S1 runner on the pattern of `capsprom.modeling_pilot_z` (prepare, run with an equivalence
  check against the v3 plan, decide), reporting trainable parameters per cell.
- A guard that each cell is a valid model at every lock: the primary-capsule output length must
  stay positive, and `d_in` must not outgrow `d_out` where that collapsed the sparse head
  (R-626).

## 7. Timing

S1 is 520 fits, of the order of 3 to 5 h on one GPU, from the pilot K rate (300 fits in
2 h 24 min); most cells are smaller than the lock, so that is an upper bound. S2 is the
expensive stage: the local G3 search of 36 studies at K = 50 took **59 h 01 min** of wall clock
and 7,146 fits (R-304), and widening a space does not reduce that, though smaller configurations
train faster. S3 is a refit and a test evaluation, each its own release. D1 stays open until at
least S2 has run, so the freeze waits on roughly three days of GPU time plus the approvals
between the stages.

## 8. Owner decisions

- E1. Run S1 as designed, on the 13 screening datasets (recommended), or on the trio only.
  Decided 2026-12-16 ("Os 13 datasets"): the 13 screening datasets, so the S1 report can revise
  rule A on the same datasets rule A used (R-1003). The contract itself is not approved by this.
- E2. Whether S2 may regenerate the locks at all, given the cascade of section 5 — the answer
  decides whether D1 can ever be closed by a search, or should be closed another way.
  Decided 2026-12-16 ("Pode regenerar"): S2 may regenerate the locks, so the path to closing D1
  is open (R-1007). What becomes of E8 and E9 at the v1 locks was the rider of this decision,
  due before S2 is contracted. **Decided 2026-12-18 ("Manter nos locks v1"): they stay reported
  at the v1 locks, with the difference stated in the text; they are not rerun.** The obligation
  that follows is a sentence in Experiment 5 (routing ablation) and Experiment 6 (token
  representation) of the results chapter, writable only once S2's locks exist.
- E3. Which host. **Decided 2026-12-17 (R-1032): bioserver03.** The choice was not free, as this
  line first assumed. The anchor cells of S1 are the seed-42 inner folds of the G3 refit v3, which
  ran on the RTX 3060 of bioserver03, and the contract's equivalence check reproduces one of them
  to 1e-12, which does not hold across GPU architectures. Running S1 elsewhere would stop at the
  first job, and relaxing the check would compare cells against an anchor computed on other
  hardware, at a delta of 0.01. S2 regenerates its own locks and is free to choose a host.
