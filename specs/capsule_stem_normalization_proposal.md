# CapsProm stem normalization against fold collapse (proposal, R-443)

Status: decided; the pilot ran and its rule adopted F1. N0 is rejected. The owner decided the
open questions on 2026-12-01 (R-444) and 2026-12-02 (R-463), and approved and authorized
`configs/capsprom_stem_norm_pilot_v1.yaml` (R-464). Its 1,600 fold jobs completed on 2026-12-03.
- **Readout (R-485).** F1 (vote sum over the square root of the primary-capsule count) removed
  all 46 collapses of the lock at twice the rate and lost no MCC; it is adopted. N0 failed
  every check, and N0F1 failed the MCC check on C. pneumoniae.
- **Scale diagnostic (R-496).** F1 keeps the class capsules out of saturation in every fit. N0
  raises the stem scale about fourfold, because it rescales each filter to unit variance, so
  it does not bound the stem as this proposal assumed.
- **Since then.** F1 is carried by the later pilots and by the G3 refit at the locks under F1
  at twice the rate (`configs/capsprom_g3_local_final_v2.yaml`; R-538, R-539, R-541). The
  sections below keep the proposal as it was written.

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

Chosen (arm N0, owner decision R-444):

```
h0 = ReLU(BatchNorm(Conv(4 -> F, kernel k)))       # per-channel, no scale or shift, before the ReLU
```

- **Norm.** `BatchNorm` over the F stem channels, with statistics taken over the batch and
  the positions. It has no learnable scale or shift, and it uses running statistics at
  evaluation.
  - Each channel enters the ReLU with zero mean and unit variance. So the stem output
    cannot grow during training, and only the primary convolution weights can.
  - The convolution bias is cancelled by the mean subtraction. It is kept, so the parameter
    layout stays simple.
  - The running mean and variance record how large the convolution output becomes, so the
    growth that the normalization absorbs stays readable from each checkpoint.
- **Not chosen.**
  - N, the same `BatchNorm` with a learnable scale and shift. It lets the stem grow again,
    through F parameters.
  - LayerNorm over channels per position: it removes the per-position magnitude that marks
    a motif match, so it changes what the primary capsules see more than needed.
  - GroupNorm: no evidence that it is needed over `BatchNorm` at these batch sizes.
- **Scope of the change.** Only the first stem layer. Primary capsules, routing, decoder,
  loss, and training rule stay the same. If the residual axis (E16, R-416) goes on with
  normalization, its blocks would need their own normalized variant. That is a separate
  arm, not part of this proposal.

## 3. Implementation outline (after approval of the pilot contract only)

- A `stem_normalization` field on `CapsPromConfig`, with the values `none` (default) and
  `batch_fixed`.
  - Under `none` the model is the original one, bit for bit: the layer is built only when
    the field is set, as for `stem_residual_blocks`.
  - The efficient, variant, and RC models build their own stems, so each gets the same
    field before any arm uses it there.
- One test for each of these properties:
  - `none` keeps the state dict and the outputs of today's model;
  - `batch_fixed` adds exactly one normalization layer, with buffers and no parameters;
  - the evaluation output does not depend on the batch.
- `BatchNorm` makes training depend on the composition of each batch. The training seed
  already fixes the batch order, so a fit stays reproducible on the same host. Hypothesis 4
  of the collapse proposal (hardware order of sums) still applies.

## 4. Pilot (to be versioned as its own contract)

- **Arms (2 x 2).** R0, the lock as is; N0, the stem normalization; F1, the bounded vote sum
  of the collapse proposal; and N0 + F1. The factorial design shows whether the two fixes act
  on the same mechanism or add up.
- **Datasets.** Those with the most collapses:
  - iPro-MP 15 (P. putida), 3 of 50 G3 inner folds;
  - B. amyloliquefaciens, 2;
  - iPro-MP 23 (B. subtilis 168), 2;
  - C. pneumoniae, 20 in the learning-rate by batch sweep.
- **Configuration.** Each dataset's G3 lock, unchanged except for the arm. The learning rate
  is not retuned for N0, which favours R0.
- **Stress setting (accepted, R-444).** The G3 collapse rate is low (11 of 1,800 inner
  folds), so a pilot at the lock learning rate would see few events. A second setting at
  twice the lock learning rate raises it (hypothesis 3) and is the main source of power for
  the comparison. It is a stress test, not a candidate configuration.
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
  - For N0, the per-channel running variance of the stem convolution.
- **Data.** Validation folds of the training rows only. No test file is read.

## 5. Decision rule (proposed, for the owner to set before the run)

- **Adopt N0** if both hold:
  - it lowers the collapse rate against R0 in both settings;
  - the median MCC of non-collapsed folds does not fall by more than 0.01 on any dataset.
- **Prefer F1 or N0 + F1** if N0 alone leaves collapses that F1 removes.
- **Drop N0** if it does not lower the rate at twice the learning rate.
- **If an arm is adopted, it changes the G3 model.**
  - The locks were tuned without it. The owner decides between refitting at the locks
    under a new contract and running a new search.
  - Either way, the test step stays closed until those fits exist (R-442).

## 6. Owner decisions and open questions

1. Decided (R-444): N0, the fixed scale, not N.
2. Decided (R-444): the stress setting at twice the lock learning rate is accepted as the
   main source of power.
3. Decided (R-463): F2 and F3 stay out of the pilot as the fallback. The per-epoch validation
   MCC of every fit shows how many collapses were still at MCC 0 when patience stopped them.
4. Decided (R-463): the rule of section 5, made exact in
   `configs/capsprom_stem_norm_pilot_v1.yaml` (`decision_rule`): exact one-sided McNemar at
   twice the rate (p < 0.05), no more collapses at the lock rate, a median paired MCC drop of
   at most 0.01 per dataset, inconclusive below 10 R0 collapses at twice the rate. F1 is the
   vote sum over sqrt(N).
