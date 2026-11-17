# Extension Guide

Where to add a model, a representation, a multi-branch architecture, or a training or
evaluation strategy, and how to check the addition with a minimal example. The model
roster, the comparisons, and the open methodological decisions are defined in
`specs/modeling_methodology.md` and `specs/model_group_selection_protocol.md`; this
guide covers only the code.

Rules that apply to every extension:

- A new component gets a new versioned config and new state and output paths. An
  executed contract is never edited.
- A transformation that learns from data is fitted on the training rows of its own
  fold. No current encoder learns from data (see Representations).
- Add the abstraction only when the component needs it. This guide marks what exists
  and what is deliberately not built yet.

## Neural models

The training engine (`src/capsprom/neural_training.py`) reaches a model only through a
`ModelAdapter` registered under its `model_name`:

| Field | Signature | Role |
|---|---|---|
| `build` | `(config) -> nn.Module` | Construct the model from `NeuralTrainingConfig` |
| `loss` | `(model, features, labels, config) -> (loss, output)` | One forward pass; `output` is whatever the model returns |
| `decide` | `(output) -> Tensor` | Class decision per row (0 or 1) |
| `validation_extras` | `(output, labels, predictions) -> dict` | Optional extra per-epoch metrics |

`features` is the one-hot tensor `[batch, length, 4]` in A, C, G, T order; `labels` is
a `long` tensor. The engine owns seeding, shuffling, the optimizer, the schedule,
validation metrics, epoch selection, checkpoints, state, and resume. None of that
changes for a new model.

Steps:

1. Write the module in `src/capsprom/models/<name>.py`, with its own frozen config
   dataclass when it has architecture hyperparameters.
2. Register it once, next to the existing registrations in `neural_training.py`:
   `register_model("<name>", ModelAdapter(build=..., loss=..., decide=...))`.
3. If the model has its own architecture block, add it to `NeuralTrainingConfig` as an
   optional field that defaults to `None`, and drop it from `_serializable_contract`
   when it is `None`, as `cnnprom` and `cnnprom_layered` do. This keeps the state
   hashes of earlier contracts valid. A model that reuses `CapsPromConfig` fields, as
   `cnn_control` does, needs no new field.
4. Map the YAML `model` block to that field in
   `canonical_neural._canonical_training_config`. This is the only orchestration edit,
   and every runner (`canonical_neural`, `g3_screening`, `final_fit_pilot`,
   `pilot_inference`) then accepts the model.
5. If the model needs row-level scores at inference, add a `predict_<name>_checkpoint`
   function beside `predict_cnnprom_checkpoint`.
6. Write the spec in `specs/` and a versioned config with every execution gate closed.

Minimal example: `tests/test_neural_training.py::test_registered_model_trains_without_engine_changes`
registers a mean-pool classifier, trains it through `run_training_with_validation`,
and checks the persisted state. Copy it as the first test of a new model, then add a
resume test modelled on `test_fixed_epoch_training_resume_is_exact`.

Steps 3 and 4 are still edits to shared code. A generic `architecture` mapping would
remove them, but it would change how contracts are hashed, so it waits for a model that
cannot use the current fields.

## Classical models

`src/capsprom/models/classical.py::build_model` returns the estimator, its
hyperparameters, and its pip requirements for `model.name`. Add a branch there; the
runners (`runner.py`, `baseline_batch.py`, `pilot_classical.py`) need no change.
Validate with a small config through `tests/test_mvp_pipeline.py`.

## Representations

Classical inputs: `src/capsprom/features/builder.py` is the registry. A block declares
`name`, `encoding`, `k`, and encoder options in the `features.blocks` list of a config
(`FeatureBlockSpec`); `combination_mode` is `concatenate` or `multi_head`. To add an
encoding, write the encoder in `features/`, add its branch to the builder, document the
mapping in `specs/feature_architecture.md`, and test it in
`tests/test_feature_engineering.py`.

Every current encoder is a fixed function of one sequence, so its output depends only
on the dataset file and the block options. It can be computed once per dataset and
sliced by fold, as `pilot_classical` does. An encoder that learns from data (a scaler,
a learned vocabulary, a fitted projection) must instead be fitted inside each fold on
the training rows, and its artifact is identified by dataset hash, config hash, and
fold.

Neural inputs: the engine builds one tensor, the one-hot encoding
(`neural_training.encode_one_hot`). A model that derives its input from the one-hot
tensor inside `forward` (a trainable k-mer embedding indexed from it, a
reverse-complement branch) needs no engine change. An input that cannot be derived
from it (precomputed DNA-BERT embeddings, physicochemical tracks) needs an input hook
on the adapter. `ModelAdapter.encode` (R-227) is that hook: it maps the training and
validation one-hot tensors of one fold to the tensors the model reads, so a fitted step
(the vector standardization of the pilot P branch models) sees training rows only. Only
`run_training_with_validation` supports it; `run_training_only` and
`run_fixed_epoch_training` refuse such models until a runner needs them. Fixed encodings
are not cached yet.

## Multi-branch architectures

A multi-branch model is one `nn.Module` whose `forward` computes its branches and
merges them; it registers as one model. Branches that read the one-hot tensor work
today. Branches that need a second precomputed input wait for the `encode` hook above,
which would then return a dict of named tensors, matching the `multi_head` mode of the
classical feature registry.

## Training and evaluation strategies

A strategy is a runner module that composes the engine primitives:

- `run_training_with_validation`: one manifest-defined fold with epoch selection.
- `run_fixed_epoch_training`: all training rows for an already selected epoch count.
- `predict_*_checkpoint`: frozen scoring.

Existing runners to copy from: `canonical_neural.py` (five folds, then full refit),
`g3_screening.py` (one held-out fold per sampled configuration), `final_fit_pilot.py`,
`pilot_classical.py`, and `pilot_inference.py`. A new strategy adds one module, one
versioned config with closed gates, and a release schema if it runs under bounded
releases. It reuses `state.write_json_atomic` for the plan,
`canonical_neural._exclusive_file_lock` for job and plan locks,
`canonical_neural._get_or_create_mlflow_run` for one run per job identity, and
`tracking.log_run_environment`. It does not change the engine.

Checks for a new runner, each with a fixture test: a completed job is not rerun; an
interruption after training and before tracking resumes into the same MLflow run; a
changed config or data hash is refused; test files are never opened before their gate.

## Benchmark and equivalence

`scripts/benchmark_neural_training.py` runs on seeded synthetic data only. Use it
before and after a change to the engine or a driver:

```bash
python scripts/benchmark_neural_training.py --rows 1000 --epochs 5 --output before.json
python scripts/benchmark_neural_training.py --rows 1000 --epochs 5 --output after.json
python scripts/benchmark_neural_training.py --compare before.json after.json
```

The comparison requires equal best epochs and best validation MCC, and epoch-history
differences of at most `1e-6`. Unchanged code already differs by about `2e-7` between
CPU runs, so exact equality is not the criterion for the fold jobs.
