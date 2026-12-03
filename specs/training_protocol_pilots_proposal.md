# Training Protocol Pilots: Weight Decay and One-Cycle Schedule (proposal)

## Status

Drafted 2026-12-02 (log R-477) at the owner's request: two separate pilots, one for
decoupled weight decay (AdamW) and one for the one-cycle learning-rate schedule with all 50
epochs. It is a draft; both questions of section 6 are decided (R-478, R-479). No code, contract, release, or run exists for either pilot. Both are
exploratory (the runs so far are not binding): they inform the shared training protocol
before the definitive runs and select nothing on test data.

## 1. Why

- Every model trains with Adam and no weight decay (`src/capsprom/neural_training.py`), and
  `learning_rate_schedule` admits `fixed`, `exponential`, and `linear_warmup` only.
- The residual stem feasibility pilot (R-462) lost on C. pneumoniae (642 training rows) in
  every residual arm, which fits overfitting on small datasets. Weight decay is the cheapest
  regularizer that is not yet tried.
- The same pilot had one collapse at twice the learning rate (s20-res2-lr2). A one-cycle
  schedule warms up and then anneals the rate, which targets that early instability.
- Either change would apply to every model, CNNProm and the controls included, so that the
  CapsProm comparison stays matched. That is why each is a protocol pilot and not a model arm.

## 2. Shared design

- **Datasets.** The recon pilot trio of R-449: C. pneumoniae (642 rows), S. typhimurium
  (1,570), and P. putida (10,972). The trio spans the training sizes and its training rows are
  already on homegpu01, so nothing new is transferred.
- **Models.** s20 and s47 at B = 0 (no residual blocks), so that the protocol effect is not
  mixed with the residual axis.
- **Folds and seeds.** Train on inner folds 1 to 4, score inner fold 0; seeds 42, 43, and 44.
  No test file is sent or opened.
- **Stem.** The stem choice of the stem normalization pilot readout (R-463, R-464) in every
  arm. Both pilots run after that readout, because weight decay acts differently ahead of a
  normalization layer.
- **Host.** homegpu01 (GTX 1080), after the stem normalization pilot; one pilot at a time.
- **Noise floor.** For each base and dataset, the standard deviation over seeds of the control
  arm; the floor is its median over the six cells.
- **Collapse.** Best validation MCC below 0.05 (R-436).

## 3. Weight decay pilot (AdamW)

- **Arms.** Adam with no decay (control, the current protocol) and AdamW with weight decay
  1e-4, 1e-3, and 1e-2. 4 arms.
- **Epoch rule.** The current one: at most 50 epochs, patience 15, score the best fold-0
  validation MCC.
- **Fits.** 4 x 2 x 3 x 3 = 72, about 40 min at the 34 s per fit of v1, rough.
- **Decision rule, fixed before any score.** An AdamW value is eligible if none of its fits
  collapses. The eligible value with the highest median over the six cells of the seed-mean
  paired difference against the control is proposed for the protocol only if that median
  exceeds the noise floor. Otherwise Adam stays. The result is reported per dataset as well,
  so the owner sees whether the gain depends on training size.

## 4. One-cycle pilot (OneCycle, 50 epochs)

- **Arms.** All with Adam and no decay:
  1. `fixed-50`: fixed rate, all 50 epochs, no early stop (control of the schedule);
  2. `onecycle-50`: one-cycle schedule over all 50 epochs, peak at the configuration's base
     rate, 30% of the steps rising, no early stop;
  3. `fixed-es`: the current protocol (fixed rate, patience 15), as the reference that links
     the pilot to the runs so far.
- **Score.** The best fold-0 validation MCC over the epochs run, with its epoch recorded.
- **Fits.** 3 x 2 x 3 x 3 = 54, about 50 min, rough, since the 50-epoch arms never stop
  early.
- **Decision rule, fixed before any score.** The schedule effect is `onecycle-50` minus
  `fixed-50`, paired by seed; the epoch-rule effect is `fixed-50` minus `fixed-es` and is
  descriptive only. One-cycle is proposed for the protocol only if it has no collapse and the
  median over the six cells of its seed-mean difference against `fixed-50` exceeds the noise
  floor.
- **Relation to the epoch-rule comparison (R-472, R-475).** That comparison owns the choice
  of epoch rule. This pilot does not choose one. If one-cycle passes and needs all 50 epochs,
  the owner decides with both readouts in hand.

## 5. What changes after

- **Code.** `weight_decay` (default 0.0, the Adam path) and a `onecycle` value of
  `learning_rate_schedule`, both dropped from the payload at their defaults, so every existing
  contract and state hash stays valid (the R-417 pattern). Tests cover the defaults and
  bit-identity of the current path.
- **Contracts.** One contract and release per pilot. If a pilot passes, the change enters a
  new protocol version for every model; if both pass, both enter without a combination pilot (R-479).

## 6. Questions for the owner

1. **Order.** Decided 2026-12-02 (R-478): the weight decay pilot runs first, then the
   one-cycle pilot.
2. **Combination.** Decided 2026-12-02 (R-479): no combination pilot. If both pass, each
   change is adopted on its own result.
