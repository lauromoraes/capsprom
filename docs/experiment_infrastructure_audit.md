# Experiment Infrastructure Audit (2026-11-15)

Scope: the training and evaluation infrastructure (engine, orchestration, drivers,
tracking, hardware). Dataset preparation was out of scope and no dataset, partition,
contract, state file, or gate was changed. No real training job ran; every measurement
uses seeded synthetic data from `scripts/benchmark_neural_training.py`, on the local
CPU and, after authorization, on the `bioserver03` GPU. How to add components is in `docs/extension_guide.md`.

## 1. Infrastructure confirmed

Queried read-only on 2026-11-15; no remote job was launched and no remote file was
written. The registry `manifests/remote_jobs.json` has no pending job.

| Host | CPU | RAM | GPU | Storage | State |
|---|---|---|---|---|---|
| Local notebook (Windows 11 + WSL2 Ubuntu 24.04) | i7-8750H, 6 cores / 12 threads | 15.8 GB (WSL sees 7.6 GB) | GTX 1060 Max-Q, 6 GB, visible in WSL; local PyTorch is `2.13.0+cpu` | Checkout on `D:`, a 5400 rpm HDD at 89%; WSL home on ext4 | Confirmed |
| `bioserver03` | i9-10850K, 10 cores / 20 threads | 62 GB | RTX 3060, 12 GB, idle; PyTorch `2.11.0+cu128` | SATA SSD 447 GB, root volume 89% used (50 GB free); two 3.6 TB HDDs present; project `outputs/` 13 GB | Confirmed, idle |
| `bioserver04` | Xeon Silver 4309Y, 8 cores / 16 threads | 30 GB | none | root 246 GB, 133 GB free; 7.3 TB HDD present | Confirmed, idle |
| `bioserver01`, `bioserver02` | not confirmed | | | | Key refused (`Permission denied`); access not provisioned |
| `bionas01` | not confirmed | | | | No response within the connection timeout |

Slurm client binaries exist on `bioserver03`, but no controller is configured
(`sinfo` fails), so `nohup` plus `setsid` remains the launcher.

## 2. Findings

Priority: P1 acted on now, P2 planned, P3 recorded.

| # | Finding | Evidence | Impact | Priority |
|---|---|---|---|---|
| F1 | Tranche drivers start one Python process per fold or final fit | `scripts/run_bounded_canonical_tranche.py`, `run_bounded_final_fit_tranche.py`; local profile: imports 4.3 s (torch 1.5, mlflow 1.5, capsprom 1.2) plus tracking-store set-up 1.1 s per process | Fixed cost per job, about half of the wall time on small datasets. On `bioserver03` the Chlamydophila seed-29 tranche took 54 s for 5 folds | P1, implemented |
| F2 | Training batches were built row by row | `DataLoader(TensorDataset, shuffle=True)` reads each row, stacks, then copies to the device, every step | Python and host-to-device overhead per step; matters on GPU with small models | P1, implemented |
| F3 | Validation ran two forward passes per epoch | `_validate` called the loss and then the model again | Doubles validation compute and, on GPU, its peak memory window | P1, implemented |
| F4 | One-hot encoding looped over sequences in Python | `encode_one_hot`: 2.67 s for 37,438 x 251 nt | Repeated in every fold and final fit | P1, implemented |
| F5 | The loss was read from the device every step | `float(loss.detach())` inside the batch loop | Forces a GPU synchronization per step | P1, implemented |
| F6 | Environment probes ran once per job | `tracking.log_run_environment` calls `nvidia-smi` and `git` | About 0.15 s per job; only matters in one process | P1, implemented (cached per process) |
| F7 | Window length 81 was hard-coded six times in the orchestrator | `canonical_neural.py` built `DataConfig(sequence_length=81)` in five places; `g3_screening.py` once | A 251-nt eukaryotic contract would fail at read time; duplicated code | P1, fixed in `canonical_neural` (the length now comes from `model.input.sequence_length`); `g3_screening` is prokaryotic by design and unchanged |
| F8 | Adding a model required edits in five places of the engine | name set, `build_neural_model`, `_loss`, `_validate`, config mapping | Every new model touched core training logic | P1, reduced to one registration plus the config mapping |
| F9 | CPU runs of unchanged code are not bit-identical between processes | Two runs of the HEAD code: fold histories differ by up to `1.8e-7` in loss and capsule-norm metrics; best epoch and MCC equal | Bit equality cannot be the acceptance criterion for CPU fold jobs; the documented `1e-7` GPU tolerance should be read the same way | P2, tolerance made explicit (`1e-6` on history, exact on selection) |
| F10 | `run_canonical_inner_fold_jobs` dispatches folds on threads | `ThreadPoolExecutor`; `_seed_everything` and model initialization use the process-global PyTorch generator | With more than one worker, initial weights depend on thread interleaving. Used only by a fixture test | P2, do not use for real jobs; multi-worker runs must be separate processes |
| F11 | Every epoch writes a full resumable checkpoint, and improved epochs write two | `_save_checkpoint_atomic` for `latest` and `best`; about 20 MB per fold on `bioserver03` | I/O per epoch; 13 GB of outputs on a volume with 50 GB free | P2, proposal M2 and retention item R4 |
| F12 | Validation scores the whole validation fold in one batch | `_validate` | Sets peak GPU memory (3.91 GB reserved on the 37,438-row fixture) | P3, proposal M3 |
| F13 | Local and remote PyTorch builds differ | `2.13.0+cpu` local, `2.11.0+cu128` remote | Local runs cannot validate CUDA paths | P2; CUDA paths checked on `bioserver03` (section 4) |
| F14 | The checkout is on a slow, nearly full HDD | `D:` 5400 rpm, 89% used; repository globs time out at 20 s; `import torch` from `.venv` on the mount takes about 17 s | Slow local checks and tooling | P3, the native venv already mitigates imports |
| F15 | Private helpers of `canonical_neural` are imported by four runners | `_exclusive_file_lock`, `_get_or_create_mlflow_run`, `_canonical_training_config`, `_read_fold_assignments` | Renames break the pilot and screening runners | P3, keep names stable; move to a public module only with the next runner |
| F16 | No dependency was found to cause a concrete failure | `make check` passes on the locked stack | none | P3 |

No learned transformation exists in the current pipelines: every feature encoder is a
fixed function of one sequence, and the neural input is one-hot. Fold leakage through
a fitted transform is therefore not possible today; the rule for future ones is in
`docs/extension_guide.md`.

## 3. Implemented changes

All changes keep contracts, state hashes, partitions, seeds, batch size, precision,
and stopping rules as they were.

1. `neural_training.encode_one_hot` is vectorized (F4).
2. `neural_training._shuffled_batches` places the tensors on the device once and reads
   each batch with one index operation, using the sampler and generator draws of the
   default loader (F2). `_train_epoch` reads the losses after the epoch (F5).
3. `_validate` uses one forward pass (F3).
4. `ModelAdapter` and `register_model` replace the type checks in the engine (F8).
5. `--in-process` on both tranche drivers runs every released job in one process, in
   the same order and with the same fail-stop rule and exit codes (F1). The default is
   still one process per job.
6. `tracking._first_line` is cached per process (F6).
7. `canonical_neural._data_config` replaces five copies and reads the window length
   from the contract (F7).
8. `scripts/benchmark_neural_training.py` is the reference benchmark and equivalence
   probe.

## 4. Measured results

Conditions: local notebook, CPU, 6 PyTorch threads, PyTorch `2.13.0+cpu`, synthetic
1,000 rows of 81 nt (800 training rows per fold), batch 64, 5 epochs, frozen CapsProm
architecture of contract v4 and CNNProm *E. coli*. "Before" is commit `7c94721`.

| Measure | Before | After | Note |
|---|---|---|---|
| One-hot encoding, 1,000 x 81 nt | 0.041 to 0.101 s | 0.001 to 0.003 s | exact same tensor |
| One-hot encoding, 37,438 x 251 nt | 2.67 s | 0.39 s | exact same tensor |
| CapsProm seconds per epoch (CPU) | 2.15 to 2.25 | 1.81 to 2.38 | within run-to-run noise |
| CNNProm seconds per epoch (CPU) | 0.84 to 1.03 | 0.83 to 1.21 | within run-to-run noise |
| Five-fold tranche, one process per fold | 104 to 124 s | 100 to 122 s | within noise |
| Five-fold tranche, `--in-process` | not available | 64 s | 1.6 to 1.9 times faster |
| Peak RSS, engine process | 651 MB | 648 to 656 MB | unchanged |

Equivalence under the same conditions:

- Engine, both models: epoch history and best-checkpoint tensors are bit-identical to
  the code before the change (SHA-256 equal).
- Loader: `tests/test_neural_training.py` checks that the batches and the generator
  state equal those of the default loader over three epochs.
- Fold jobs, one process per fold and `--in-process`: best epochs and best validation
  MCC are exactly equal; the largest history difference is `1.19e-7`, inside the
  `1.8e-7` spread of the unchanged code (F9). One run of the new code reproduced a
  run of the old code bit for bit.
- `make check` on the changed tree: ruff clean, 495 passed, 1 skipped (local CPU; the
  CUDA-only test is the skip).

GPU measurement (2026-11-15, authorized synthetic benchmark on `bioserver03`): RTX
3060, PyTorch `2.11.0+cu128`, `CUBLAS_WORKSPACE_CONFIG=:4096:8`, same script and seeds,
"before" package and driver copied from `HEAD`, three runs each, work directory on
`tmpfs` so that disk stalls do not enter the timing. No project data, contract, state,
or MLflow store was used; the scratch directory was removed afterwards.

| Measure | Before | After | Note |
|---|---|---|---|
| CapsProm seconds per epoch, 6,400 training rows | 0.733 to 0.749 | 0.639 to 0.641 | 1.15 times faster |
| CNNProm seconds per epoch, 6,400 training rows | 0.364 to 0.374 | 0.282 to 0.285 | 1.3 times faster |
| CapsProm seconds per epoch, 800 training rows | 0.275 to 0.285 | 0.262 to 0.266 | 1.05 times faster |
| CNNProm seconds per epoch, 800 training rows | 0.067 to 0.068 | 0.056 | 1.2 times faster |
| Five-fold tranche, one process per fold | 24.8 to 24.9 s | 24.6 to 24.7 s | unchanged |
| Five-fold tranche, `--in-process` | not available | 6.9 to 7.0 s | 3.6 times faster |
| Peak GPU memory reserved, 800 training rows | 222 MB | 222 to 224 MB | unchanged |

GPU equivalence: every engine history, best-checkpoint tensor, and fold-job history is
bit-identical between the old and new code and between drivers (SHA-256 equal, maximum
history difference 0). `scripts/validate_gpu_resume_equivalence.py --device cuda` on
the new code passed with all differences equal to 0, and `tests/test_neural_training.py`
passed there (9 tests).

Disk effect on `bioserver03` (supports F11): with the work directory on the root SSD,
identical code varied from 0.68 to 2.29 s per epoch (CapsProm, 6,400 rows), the
process-per-fold tranche from 26.7 to 55.8 s, and the in-process tranche from 8.8 to
40.1 s, on an otherwise idle server; `/proc/pressure/io` reported 28% over the
following minute. Per-epoch checkpoint writes on that volume can cost more than the
training itself for small datasets.

Estimated, not measured:

- For the completed v4 campaign (900 inner folds, 5 h 15 min; 180 final fits, 58 min),
  the measured 4.4 s per avoided process on `bioserver03` extrapolates to about 1.3 h.
  No real tranche has run with `--in-process` yet (R2).
- GPU utilization during small-dataset folds was not sampled; the 222 MB reserved of
  12 GB only shows that memory is not the limit for M5.

## 5. Execution plan: shared and per-job stages

| Stage | Runs once per | Reused by | Identified by |
|---|---|---|---|
| Model-ready file, fold manifest | dataset version | every model, seed, fold | file SHA-256 in the plan |
| Plan (`plan_state.json`) | contract | every job | contract SHA-256 |
| Fixed encodings (one-hot, k-mer, physicochemical, future frozen embeddings) | dataset version and encoder config | every seed and fold | dataset SHA-256 plus encoder config hash; one-hot is now cheap enough to recompute |
| Learned transforms (none today) | fold | that fold only | dataset, config, and fold |
| Inner fold | dataset, model config, seed, fold | readiness | job key; one MLflow child |
| Epoch selection (readiness) | dataset, model config, seed | final fit | plan entry |
| Final fit | dataset, model config, seed | inference | job key; checkpoint SHA-256 |
| Inference per panel | final fit and panel | statistics | evaluation SHA-256 |

Resume and tracking were left as they are and are covered by the existing tests: a
completed job returns without training, an interrupted job resumes from its `latest`
checkpoint into the same MLflow child (one run per `capsprom.job_key`), and a second
worker on the same job is refused by the job lock. `--in-process` calls the same job
function, so these properties hold for it; a rerun of an interrupted tranche skips
completed folds.

For long authorized jobs the procedure of `docs/remote_job_operations.md` is unchanged:
register the job in `manifests/remote_jobs.json` before launch, start it with `nohup`
and `setsid`, persist the exit code, and check the registry before any equivalent
launch. With `--in-process`, one registered job covers a whole release.

## 6. Proposals that may affect results (not implemented)

Each needs its own decision and a new versioned contract.

- M1. Mixed precision or `cudnn.benchmark`: faster, changes numerics.
- M2. Write the resumable checkpoint every N epochs or N seconds instead of every
  epoch: same results for an uninterrupted run, coarser resume point.
- M3. Chunked validation: lower peak GPU memory; the validation loss becomes a mean of
  chunk means and can differ in the last digits, which matters because the loss breaks
  MCC ties in epoch selection.
- M4. Larger batch size or a different patience: changes the optimization.
- M5. More than one CUDA worker on `bioserver03`: results do not depend on it, but the
  remote usage policy fixes one worker, so it needs a policy successor and a measured
  stress test.

## 7. Remaining plan

- R1. Done on 2026-11-15 (section 4, GPU measurement). Still open: time one real
  release, which R2 covers.
- R2. Use `--in-process` in the next authorized release and record the wall time
  against a comparable earlier tranche.
- R3. If R1 shows idle GPU capacity on small datasets, propose M5.
- R4. Apply the existing retention rule to `latest` checkpoints of completed, backed-up
  folds on `bioserver03` (root volume at 89%); deletion needs explicit authorization.
- R5. Add the adapter `encode` hook and a fixed-encoding cache when the first model with
  a non-one-hot input is approved.
- R6. Replace the thread dispatch of F10 with process dispatch, or remove it, when
  multi-worker execution is designed.
- R7. Give `bioserver01`, `bioserver02`, and `bionas01` a project key if they are meant
  to be used; they were not reachable.
