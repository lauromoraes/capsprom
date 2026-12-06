# Experiment Infrastructure Audit (2026-11-15)

Scope: the training and evaluation infrastructure (engine, orchestration, drivers,
tracking, hardware). Dataset preparation was out of scope and no dataset, partition,
contract, state file, or gate was changed. No real training job ran; every measurement
uses seeded synthetic data from `scripts/benchmark_neural_training.py`, on the local
CPU and, after authorization, on the `bioserver03` GPU. How to add components is in
`docs/extension_guide.md`. Sections 1 to 7 are the record of 2026-11-15; section 8 gives
the state on 2026-12-01 and marks what has changed since.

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

On 2026-11-15 no learned transformation existed in the pipelines: every feature encoder
was a fixed function of one sequence, and the neural input was one-hot. Since R-227 the
branch models of pilot P fit a vector standardization, per fold and on training rows
only, through `ModelAdapter.encode` (section 8).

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
  On 2026-11-15 no real tranche had run with `--in-process`; see section 8.
- GPU utilization during small-dataset folds was not sampled; the 222 MB reserved of
  12 GB only shows that memory is not the limit for M5.

## 5. Execution plan: shared and per-job stages

| Stage | Runs once per | Reused by | Identified by |
|---|---|---|---|
| Model-ready file, fold manifest | dataset version | every model, seed, fold | file SHA-256 in the plan |
| Plan (`plan_state.json`) | contract | every job | contract SHA-256 |
| Fixed encodings (one-hot, k-mer, physicochemical, future frozen embeddings) | dataset version and encoder config | every seed and fold | dataset SHA-256 plus encoder config hash; one-hot is now cheap enough to recompute |
| Learned transforms (since R-227: the branch-input standardization of pilot P) | fold | that fold only | dataset, config, and fold |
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

Status on 2026-12-01 in brackets; details in section 8, later state in section 9.

- R1. Measure on GPU. [Done 2026-11-15, section 4.]
- R2. Use `--in-process` in the next authorized release and record the wall time
  against a comparable earlier tranche. [In use since R-288; no paired timing exists.]
- R3. If R1 shows idle GPU capacity on small datasets, propose M5. [Superseded by the
  distributed execution of R-337.]
- R4. Apply the existing retention rule to `latest` checkpoints of completed, backed-up
  folds on `bioserver03`; deletion needs explicit authorization. [Storage moved by
  R-245; the root volume is still at 86%.]
- R5. Add the adapter `encode` hook and a fixed-encoding cache when the first model with
  a non-one-hot input is approved. [Hook done in R-227; cache not built.]
- R6. Replace the thread dispatch of F10 with process dispatch, or remove it, when
  multi-worker execution is designed. [Done 2026-12-01: function removed, concurrency test kept.]
- R7. Give `bioserver01`, `bioserver02`, and `bionas01` a project key if they are meant
  to be used; they were not reachable. [Open; not rechecked.]

## 8. State on 2026-12-01

Sources: the repository at commit `0377afa`, `docs/provenance/research_log.md`, and a
read-only query of `bioserver03` and `bioserver04` on 2026-12-01 at 13:56 UTC (`df`,
`du`, `nvidia-smi`, `uptime`). Nothing was run or written on a remote host for that
query, and no benchmark was repeated. The later `make check-remote` work, described
below, is the exception: it writes its scratch copy to `bioserver04`.

Infrastructure:

| Host | Change since 2026-11-15 | State on 2026-12-01 |
|---|---|---|
| `bioserver03` | Durable storage is `/mnt/nupeb/dprom` (R-245); `~/workspace` is scratch. A second environment with PyTorch `2.13.0+cu126` was validated (R-344). The host coordinates distributed campaigns (R-337) | Root volume 86% used (60 GB free); `/mnt` 42% used (4.1 TB free); `/mnt/nupeb/dprom` 446 GB; `~/workspace` 37 GB; GPU at 0% with 861 MiB in use; load average 2.8 |
| `bioserver04` | Durable storage is `/mnt/data/dprom`, with the CPU environment there; G0 runs on this host | Root 44% used; `/mnt/data` 30% used (4.6 TB free); `/mnt/data/dprom` 3.0 GB; idle |
| `homegpu01` | New intermittent GPU worker, GTX 1080 (R-336, usage policy v4) | Not queried; the log records its pilot S v2 worker as stopped (R-408) |
| `bioserver01`, `bioserver02`, `bionas01` | none | Not rechecked |

Findings and items that changed:

- F1, R2. `--in-process` is the driver mode of the G1 local releases (R-288). Releases 1
  and 2 ran 100 inner fits in 16 min 21 s and 10 min 52 s (R-289), and release 3 ran
  1,800 in 10 h 29 min (R-297). No process-per-fold run of the same releases exists, so
  the gain on real data is still the extrapolation of section 4. The driver now also
  accepts a `dataset_ids` list in one release.
- F8, R5. The registry is the entry point of every model added since: the token and
  branch variants of pilot P, the Efficient-CapsNet arms, and the reverse-complement
  CapsProm. `ModelAdapter.encode` exists (R-227) and is supported only by
  `run_training_with_validation`. Fixed encodings are still not cached.
- New engine option: `selection_metric` selects the epoch by validation MCC (default)
  or by validation accuracy (CNNProm orig-pub replay, R-348). It is a contract field
  and does not change earlier contracts.
- F10, R6, M5. Multi-worker execution is now a lease protocol between processes on
  different hosts (`src/capsprom/distributed/`, `specs/distributed_execution.md`,
  R-337). The thread dispatch `run_canonical_inner_fold_jobs` was removed on
  2026-12-01; no script, CLI command, or config called it. Its fixture test stays as
  `test_concurrent_fold_jobs_use_one_parent_and_distinct_mlflow_children`, which starts
  the two fold jobs on threads itself: it is the only test that runs two canonical jobs
  at once on one plan and one MLflow store, and the distributed tests do not cover that
  (one worker at a time, no MLflow).
- F11, R4. The pressure on the root volume of `bioserver03` was confirmed in practice:
  it reached 94% and 32 GB of checkpoints were deleted, with authorization, before the
  G3 screening v2; R-245 then moved durable storage. The per-epoch checkpoint writes
  are unchanged, and M2 is not decided.
- F13. Cross-host check (R-344): the same code and seeds on the RTX 3060 and the GTX
  1080 give different history hashes, the same best epoch, and a CNNProm validation MCC
  of 0.778502 against 0.781446. Bit equality holds within one host and build, not
  across GPU architectures; the paired-block rule of R-337 keeps both arms of a
  comparison on one host.
- F15. `canonical_neural` is now imported by 13 modules, against four runners on
  2026-11-15. Its private helpers are a shared interface in practice; moving them to a
  public module is no longer premature under the three-workflow rule.
- Benchmark reuse: `scripts/benchmark_neural_training.py` validated the cu126
  environments. With 8,000 rows and 3 epochs, `homegpu01` took 1.98 s per epoch for
  CapsProm and 0.54 s for CNNProm (R-336); the `bioserver03` figures of R-344 were taken
  with the GPU shared and are not a clean measure.

Validation offload (`make check-remote`, added 2026-12-01, commits `abffe61` and
`fe3404c`). The complete `make check` is required before every commit and was a
recurring load on the workstation, which finding F14 already described as slow.

- `scripts/check_remote.sh` sends the working tree to `bioserver04` with `rsync` and
  runs the same ruff and pytest commands there; the workstation runs only `rsync` and
  `ssh`. Usage and variables are in `docs/development_environment.md`.
- What is sent: tracked files, untracked files that git does not ignore (outside
  `outputs/` and `data/`), `.git`, and four local data folders that tests read (about
  360 MB, incremental after the first run; the remote copy is 406 MB and private to the
  user). The six RegulonDB-derived local files go to `bioserver04` only, by owner
  decision R-415; no other host receives them.
- When the host is unreachable, refuses the copy, or drops the connection, the script
  runs `make check` on the workstation with 4 workers at low priority. Only the
  unreachable case was exercised.
- The default of `PYTEST_WORKERS` changed from `auto` to 4 for local runs.

| Command (one run each, 2026-12-01) | Wall time | Workstation CPU time | Result |
|---|---|---|---|
| `make check`, 12 workers (`auto`) | 175 s | 393 s | 1001 passed, 1 skipped |
| `make check`, 4 workers (now the default) | 122 s | 196 s | 1001 passed, 1 skipped |
| `make check-remote` | 98 s (191 s on the first run) | about 1 s | 989 passed, 13 skipped |

- Limit: the suite is not self-contained. Twelve tests skip on the remote host because
  they read returned plans and builds that exist only on the workstation, so a change
  that touches those still needs the local `make check`. The software versions were
  equal on both hosts (PyTorch `2.13.0+cpu`, pytest 9.1.1, xdist 3.8.0, MLflow 3.14.0,
  ruff 0.15.22).
- The CI workflow (`.github/workflows/ci.yml`) also runs ruff and the suite on each
  push, without the local data. Every run failed at the install step until 2026-12-01:
  the runner had no setuptools, and `requirements/dev.txt` resolved ruff 0.17.6 (323
  errors that the pinned 0.15.22 does not report) and no torch. It now installs
  `requirements/lock-py313.txt`, and twelve tests skip when their local data is
  absent; the first passing run had 1006 passed and 29 skipped.

Still open, in order of expected value:

1. Decide M2 (checkpoint every N epochs) with a measurement on `/mnt/nupeb/dprom`
   against the root SSD. Checkpoint I/O is the largest unaddressed cost found here.
2. Move the shared helpers of `canonical_neural` to a public module (F15).
3. Build the fixed-encoding cache only when a frozen-embedding model is approved (R5).
4. M1, M3, and M4 are undecided and no contract uses them.

## 9. State on 2026-12-06

Sources: the repository at commit `818ac38`, the research log up to R-687,
`manifests/remote_jobs.json`, the GitHub run list, and a read-only query of
`bioserver03`, `bioserver04`, `homegpu01`, and `bioserver02` on 2026-12-06 at about
01:00 UTC (`df`, `du`, `nvidia-smi`, `uptime`). Nothing was run or written on a remote
host and no benchmark was repeated. Job states are those of the registry and the log.

Infrastructure:

| Host | Change since 2026-12-01 | State on 2026-12-06 |
|---|---|---|
| `bioserver03` | Rebooted on 2026-12-01 and killed two registered jobs (R-447); a boot-time routine now restarts authorized jobs that have no exit code (R-448). Jobs are queued on the host by chain scripts that wait for the previous exit code (R-671, R-687) | Root volume 87% used (59 GB free); `/mnt` 44% used (3.9 TB free); `/mnt/nupeb/dprom` 626 GB, against 446 GB; GPU at 91% with 10.1 GB in use; load average 1.0 |
| `bioserver04` | Target of `make check-remote` and, by owner decision of 2026-12-05, of CPU diagnostics and exploratory scripts | Root 44% used; `/mnt/data` 30% used (4.6 TB free); `/mnt/data/dprom` 3.0 GB; load average 21 on 16 threads |
| `homegpu01` | 29 GB of old campaign copies deleted with authorization (R-519). SSH may need a manual WSL restart after a reboot (R-458). The host has no C compiler (R-681) | WSL disk 5% used (910 GB free); GPU at 74% with 5.6 GB in use |
| `bioserver02` | Opened by the owner on 2026-12-05: 8 cores, no GPU, glibc 2.27. The lock file runs there only inside a Docker image, through the wrapper `~/dprom/bin/python` | Root 78% used (585 GB free); idle |
| `bioserver01`, `bionas01` | none | Not rechecked |

The registry holds 81 jobs: 69 completed, 2 running, 3 queued, 4 stopped, 1
interrupted, and 2 failed (one of them blocked by design).

Findings and items that changed:

- F16 (new). Several agent sessions work at once in one checkout, with one git index
  and one workstation. Two costs appeared:
  - A commit built on the shared index took another session's staged files
    (`c35e0a2`, 2026-12-03). Sessions now commit through a private index.
  - Concurrent CPU tests and `make check` runs saturated the workstation. Since
    2026-12-05 `AGENTS.md` requires `make check-remote` after code changes and sends
    CPU diagnostics to `bioserver04`; local `make check` is kept for the tests that
    skip remotely. `bioserver02` is the alternative host.
- Validation. The suite grew from about 1,000 to about 1,380 tests. Tests added after
  2026-12-01 read `outputs/remote_snapshots/`, which git ignores, and did not skip
  without it: 11 failures and 8 errors on the remote host and on CI, where every run
  from 2026-12-03 to 2026-12-05 failed. Commit `666b8ab` makes them skip; the 15 CI
  runs since then passed. The class of defect is the one fixed on 2026-12-01: a test
  that needs local data must skip when it is absent, and nothing enforces that.
- F11, R4, M2. The data volume of the project on `bioserver03` grew 180 GB in five
  days, and the root volume is still at 87%. Checkpoints are still written every
  epoch; M2 is not decided and was not measured.
- F13. A second environment difference changed behaviour, not only numerics: on
  `homegpu01`, PyTorch 2.13 sent a one-row batch to a native kernel that needs a C
  compiler, and the run stopped (R-681). `TORCH_DISABLE_NATIVE_JIT=1` in the launcher
  restores the earlier path (R-682). The setting lives in one launch script, not in
  the environment or the engine, so a later launcher can miss it.
- F15. `canonical_neural` is imported by 29 files under `src/` and `scripts/`,
  against 13 modules on 2026-12-01; at least 22 import private names. The helpers were
  not moved.
- F8. The engine configuration gained contract fields with neutral defaults: weight
  decay, a negative-class weight, label
  smoothing, loss trimming, and an intergenic-negative weight. No mixed precision,
  `cudnn.benchmark` stays off, and fixed encodings are still not cached.
- F1, R2. No paired timing of `--in-process` against process-per-fold was taken.
- Resilience. The boot-time routine and the chain scripts cover `bioserver03` only.
  `homegpu01` has no boot-time resume, and a chain stops at the first non-zero exit
  code and waits for the owner.
- R7. `bioserver02` now has a project key and a working environment. `bioserver01`
  and `bionas01` are unchanged.

Still open, in order of expected value:

1. Make missing local data a skip by construction: one shared fixture or helper for
   tests that read `outputs/remote_snapshots/` and other git-ignored inputs, so a new
   test cannot break CI and `make check-remote` again.
2. Decide M2 with a measurement on `/mnt/nupeb/dprom` against the root SSD, and apply
   the retention rule of R4; the data volume grows about 36 GB a day.
3. Set `TORCH_DISABLE_NATIVE_JIT=1` in the `homegpu01` environment, or install a C
   compiler there, instead of in each launcher.
4. Move the shared helpers of `canonical_neural` to a public module (F15).
5. Build the fixed-encoding cache only when a frozen-embedding model is approved (R5).
6. M1, M3, and M4 are undecided and no contract uses them.
