# CapsProm stem normalization against fold collapse (proposal, R-443)

Status: proposal. Nothing here is approved, versioned, implemented, or run. It adds a fifth
candidate fix (F5) to `specs/capsule_collapse_investigation_proposal.md` and changes no
approved contract. Any arm built from it needs an owner decision and a new versioned
contract. The test step stays closed until a collapse fix is chosen (R-442).

## 1. Evidence (R-441)

R-441 read the 360 G3 final checkpoints and the 55 inner-fold checkpoints of the 11
dataset-seed pairs that hold a collapsed fold. It used training rows only and trained
nothing.

- The stem ReLU does not kill filters: the median is 0%, and the worst checkpoint has 1.1%
  dead filters. So swapping the activation (LeakyReLU, GELU) targets a failure that is
  absent.
- In every collapsed fold, compared with its 4 sibling folds (same lock and seed):
  - the stem output is larger, 3.5 against 1.37 (mean per-position norm, medians; higher in
    11 of 11);
  - the primary pre-squash norm is about 10 times larger (6.7 against 0.60);
  - the class pre-squash norm is 12 or more, against at most 2.9, so the class capsules are
    saturated.
- No final model is saturated, and routing is inactive in all of them (coupling deviation
  from 1/2 is 0.004).

The collapse is a scale blow-up that enters through an unnormalized stem and ends in the
unbounded vote sum (hypotheses 1 and 3 of the collapse proposal). R-441 read only the
best-epoch checkpoints, so it does not show whether the large stem comes first. The pilot in
section 4 tests that.

## 2. Change

Today (`src/capsprom/models/capsprom.py`, `CapsProm.forward`):

```
h0 = ReLU(Conv(4 -> F, kernel k))
```

Proposed (arm N):

```
h0 = ReLU(BatchNorm(Conv(4 -> F, kernel k)))       # per-channel, before the ReLU
```

- **Norm.** `BatchNorm` over the F stem channels, with statistics taken over the batch and
  the positions, a learnable scale and shift, and running statistics at evaluation.
  - It is the usual choice for a convolutional stem, and capsule networks with deeper stems
    use it.
  - It bounds the scale of the stem output to the learned per-channel scale, so growth has
    to go through F explicit parameters that can be read from each checkpoint.
  - The convolution bias becomes redundant. It is kept, so the parameter layout stays
    simple.
- **Alternative (arm N0, if the owner prefers a fixed scale).** The same `BatchNorm` without
  the learnable scale and shift. Then the stem cannot grow at all, and only the primary
  convolution weights can.
- **Not chosen.**
  - LayerNorm over channels per position: it removes the per-position magnitude that marks
    a motif match, so it changes what the primary capsules see more than needed.
  - GroupNorm: no evidence that it is needed over `BatchNorm` at these batch sizes.
- **Scope of the change.** Only the first stem layer. Primary capsules, routing, decoder,
  loss, and training rule stay the same. If the residual axis (E16, R-416) goes on with
  normalization, its blocks would need their own normalized variant. That is a separate
  arm, not part of this proposal.

## 3. Implementation outline (after approval only)

- A `stem_normalization` field on `CapsPromConfig`, with the values `none` (default),
  `batch`, and `batch_fixed`.
  - Under `none` the model is the original one, bit for bit: the layer is built only when
    the field is set, as for `stem_residual_blocks`.
  - The efficient, variant, and RC models build their own stems, so each gets the same
    field before any arm uses it there.
- One test for each of these properties:
  - `none` keeps the state dict and the outputs of today's model;
  - `batch` adds exactly one normalization layer;
  - the evaluation output does not depend on the batch.
- `BatchNorm` makes training depend on the composition of each batch. The training seed
  already fixes the batch order, so a fit stays reproducible on the same host. Hypothesis 4
  of the collapse proposal (hardware order of sums) still applies.

## 4. Pilot (to be versioned as its own contract)

- **Arms (2 x 2).** R0, the lock as is; N, the stem normalization; F1, the bounded vote sum
  of the collapse proposal; and N + F1. The factorial design shows whether the two fixes act
  on the same mechanism or add up.
- **Datasets.** Those with the most collapses:
  - iPro-MP 15 (P. putida), 3 of 50 G3 inner folds;
  - B. amyloliquefaciens, 2;
  - iPro-MP 23 (B. subtilis 168), 2;
  - C. pneumoniae, 20 in the learning-rate by batch sweep.
- **Configuration.** Each dataset's G3 lock, unchanged except for the arm. The learning rate
  is not retuned for N, which favours R0.
- **Stress setting.** The G3 collapse rate is low (11 of 1,800 inner folds), so a pilot at
  the lock learning rate would see few events. A second setting at twice the lock learning
  rate raises it (hypothesis 3) and gives the comparison power. It is a stress test, not a
  candidate configuration.
- **Seeds and folds.** 10 seeds x 5 inner folds of the training rows. That makes 4 arms x 4
  datasets x 2 learning rates x 50 = 1,600 fits. The fit count and the time are estimates,
  to be fixed in the contract.
- **Primary measure.** The collapse rate: best validation MCC below 0.05, the threshold of
  the R-436 inventory.
- **Secondary measures.**
  - MCC among the folds that did not collapse.
  - The R-441 measures at epoch 1 and at the best epoch: stem norm, primary pre-squash norm,
    class pre-squash norm, and coupling deviation. Reading them at epoch 1 settles the
    direction left open by R-441.
  - For N, the per-channel `BatchNorm` scale.
- **Data.** Validation folds of the training rows only. No test file is read.

## 5. Decision rule (proposed, for the owner to set before the run)

- **Adopt N** if both hold:
  - it lowers the collapse rate against R0 in both settings;
  - the median MCC of non-collapsed folds does not fall by more than 0.01 on any dataset.
- **Prefer F1 or N + F1** if N alone leaves collapses that F1 removes.
- **Drop N** if it does not lower the rate at twice the learning rate.
- **If an arm is adopted, it changes the G3 model.**
  - The locks were tuned without it. The owner decides between refitting at the locks
    under a new contract and running a new search.
  - Either way, the test step stays closed until those fits exist (R-442).

## 6. Open questions for the owner

1. N (learnable scale) or N0 (fixed scale) as the arm.
2. Whether the stress setting at twice the learning rate is acceptable as the main power
   source.
3. Whether the pilot should also carry F2 (restart) or F3 (patience from the first nonzero
   MCC). These fix the training rule, not the scale, and could share the R0 fits.
