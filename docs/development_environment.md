# Development Environment

This project uses a local virtual environment at the repository root:

```bash
.venv/
```

## Create or Recreate the Environment

The current environment was created with Python 3.13.11 from the WSL Python
installation (base interpreter `~/miniconda3/bin/python3.13`):

```bash
/home/lauro/miniconda3/bin/python3.13 -m venv --clear .venv
.venv/bin/python -m pip install --upgrade pip
```


## Native-Filesystem Environment for Validation

The checkout lives on a Windows drive mounted in WSL (`/mnt/d`), where Python
imports are several times slower than on the Linux filesystem (for example,
`import torch` takes about 17 s from `.venv/` and about 3 s from ext4). The
Makefile therefore prefers `~/.venvs/capsprom/bin/python` when it exists and
falls back to `.venv/bin/python`. Create it from the lock file:

```bash
/home/lauro/miniconda3/bin/python3.13 -m venv ~/.venvs/capsprom
~/.venvs/capsprom/bin/pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple -r requirements/lock-py313.txt
~/.venvs/capsprom/bin/pip install --no-deps --no-build-isolation -e .
```

Override the interpreter with `make check PYTHON=...` when needed.

## Test Commands

- `make check` runs ruff and the complete suite in parallel through
  `pytest-xdist` (`PYTEST_WORKERS=4` by default: on the 12-thread workstation, 4 workers took 122 s
  against 175 s with `auto`, at half the CPU time; the parallel flag is omitted
  when `pytest-xdist` is not installed).
- `make check-fast` skips tests marked `slow` (end-to-end training and tracking
  fixtures) for quick iteration. The complete `make check` is still required
  before committing.
- `make check-remote` runs the same ruff and pytest commands on a remote host
  (`scripts/check_remote.sh`, default `bioserver04`), so the workstation only runs
  `rsync` and `ssh`. It sends the working tree as it is: tracked files, untracked files
  that git does not ignore (outside `outputs/` and `data/`), `.git`, and the local data
  folders listed in the script (about 360 MB, incremental after the first run).
  Other git-ignored files are not sent. The six RegulonDB-derived files kept local go
  to project servers only (bioserver01 to bioserver04, bionas01, homegpu01; R-884), never
  to another host. The remote
  copy is the scratch folder `~/workspace/capsprom-check`, and files deleted locally
  are deleted there. Override with `CHECK_REMOTE_HOST`, `CHECK_REMOTE_DIR`,
  `CHECK_REMOTE_PYTHON`, `CHECK_REMOTE_DATA`, and `PYTEST_WORKERS`.
  `bioserver02` (8 cores, no GPU) is a second CPU host, added 2026-12-05. Its glibc 2.27
  cannot load the torch, xgboost, and pyarrow wheels of the lock, so Python runs in the
  Docker image `capsprom-py313:lock` (built from `requirements/lock-py313.txt`, freeze
  equal to the lock) through the wrapper `/home/lauro/dprom/bin/python`:
  `CHECK_REMOTE_HOST=bioserver02 CHECK_REMOTE_PYTHON=/home/lauro/dprom/bin/python make check-remote`.
  The same wrapper runs CPU scripts there; keep work under `~/dprom`.
  When the host does not answer within 10 s, refuses the copy, or drops the
  connection, the script says so and runs `make check` on the workstation at low
  priority with `CHECK_LOCAL_WORKERS` workers (default 4), so the command never fails
  because of the network.
  Measured on 2026-12-01: 175 s and 393 CPU-seconds on the workstation for
  `make check`; 98 s and about 1 CPU-second on the workstation for `make check-remote`
  (191 s on the first run, which copies the data); 122 s and 196 CPU-seconds for the
  local fallback with 4 workers, one run each. The remote run skips 12 more tests
  than the local one, because they need returned plans and builds that exist only on
  the workstation; run `make check` locally when a change touches those.
- GitHub CI (`.github/workflows/ci.yml`) runs the same ruff and pytest commands on
  each push and pull request. It installs `requirements/lock-py313.txt` with the
  PyTorch CPU index, as in the native environment above, so it uses the versions that
  `make check` uses; installing from `requirements/dev.txt` resolved a newer ruff
  that reported errors the pinned one does not, and brought no torch. The runner has no
  local data, so tests that need it skip: 1006 passed and 29 skipped on 2026-12-01,
  against 1038 passed and 1 skipped on the workstation. A green CI run therefore does
  not replace the local `make check`. Update the lock file to change a CI version.
- `tests/conftest.py` migrates one MLflow SQLite schema per test session and
  copies it into each new test tracking database instead of rerunning every
  Alembic migration. It affects tests only.

## Install Project Dependencies

Install the core stack for EDA, feature engineering, plotting, classical
machine-learning utilities, and MLflow tracking with:

```bash
source .venv/bin/activate
python -m pip install -r requirements/base.txt
```

For development and validation tools, install:

```bash
python -m pip install -r requirements/dev.txt
python -m pip install --no-deps --no-build-isolation -e .
```

XGBoost is kept in a separate optional file because its Linux wheel may download
large binary dependencies:

```bash
python -m pip install -r requirements/models-classical.txt
```

DNA-BERT feature extraction can be prepared with the CPU-oriented dependency group:

```bash
python -m pip install -r requirements/dna-bert-cpu.txt
```

The current validated setup loads `zhihan1996/DNA_bert_6` with PyTorch CPU and
produces 768-dimensional embeddings. When loading the model through
`transformers.AutoModel`, warnings about unused `cls.predictions` weights are
expected because the masked-language-modeling head is not used for feature
encoding.

Deep-learning dependencies for broader neural-network experiments are kept in a
separate optional file because PyTorch, transformers, CUDA, and Python
compatibility should be checked when those experiments begin:

```bash
python -m pip install -r requirements/deep-learning.txt
```

## Activate the Environment

From the repository root:

```bash
source .venv/bin/activate
```

## Verify the Environment

```bash
python --version
python -m pip --version
capsprom status
make check
```

Expected current versions:

```text
Python 3.13.11
pip 26.1.2
```

## Dependency Snapshot

The current Python 3.13 environment snapshot is recorded in:

```text
requirements/lock-py313.txt
```

Use the lock file for auditing the installed environment. Use the smaller
`requirements/*.txt` files to decide which dependency groups should be installed
in a fresh environment.

## Notes

The `.venv/` directory is ignored by Git. Project dependencies should be added
through a versioned dependency file before installing large machine learning or
bioinformatics packages.

## Committing while other sessions share the checkout

Several agent sessions work in this checkout at once and share one git index, so
a plain `git commit` takes whatever another session has staged. One such commit
swept in another session's files and could not be undone (`c35e0a2`,
2026-12-03).

Commit through `scripts/commit_isolated.sh` instead:

```sh
sh scripts/commit_isolated.sh -m "subject line" path/one.md path/two.yaml
sh scripts/commit_isolated.sh -F message.txt path/one.md
```

It builds the commit in a private index, reads every blob from one pinned parent
commit, and guards the branch update with that parent, so a session committing
in between makes the call fail instead of reverting that session's work. It then
refreshes the shared index for the committed paths only, and leaves a path alone,
with a warning, when the shared index holds a blob that is neither the parent's
nor the one just committed, because that blob is another session's staged work.

Without the refresh step the shared index keeps the pre-commit blobs of those
paths and stages them as a revert of the commit, which the next plain
`git commit` from any session would publish.

Reading a stale index: when the shared index stages the deletion of files that
a recent commit added, or the pre-commit blob of files it changed, that is this
residue and not another session's work. The two cannot be told apart by
comparing the staged blob with `HEAD`, because the residue is exactly the parent
commit's blob. Clear it with `git reset -q HEAD -- <the committed paths>`, which
leaves the worktree untouched. Three commits made by hand on 2026-12-06 left
such residue (`1f4ed39`, `7e5a0ab`, `9a24018`).

Never `git add -A`, never a bare `git commit`, and never stash, reset or switch
branches in this checkout.

## Remote GPU environment

Synthetic accelerator feasibility is available on `bioserver03` through a
project-specific SSH key. Credentials are never stored in repository files.
The remote checkout is `/home/lauro/workspace/capsprom` and the isolated Conda
environment is `/home/lauro/.conda/envs/capsprom-py313`.

The validated remote stack uses Python 3.13.16, PyTorch 2.11.0+cu128, NVIDIA
driver 580.178.04, and an RTX 3060 with 12 GB VRAM. Deterministic CUDA fixture
runs set `CUBLAS_WORKSPACE_CONFIG=:4096:8`. Runner contract version 7 is required
for `device: cuda` or `device: auto`; earlier contracts remain CPU-only so an
existing run cannot change device without changing its versioned contract.

Only code, configurations, tests, and specifications are synchronized by
default. Raw/processed datasets, MLflow databases, checkpoints, predictions,
and generated reports require an explicit transfer decision. Remote environment
freezes and feasibility reports are retrieved into ignored output directories.

The reserved training-only plan root for the blocked GPU contract is
`/home/lauro/workspace/capsprom/outputs/capsprom_basic_canonical_gpu_v1`.
Its `plan_state.json` was created only after the contract audit and remote
dataset-hash verification. All jobs remain pending or blocked and the executor
enforces the false canonical-job gate. Plan presence does not authorize fold
execution, final fits, or external-test access.

For campaigns shared under `specs/distributed_execution.md`, `bioserver03` has a
second environment, `capsprom-py313-torch2130-cu126` (R-344), at
`/mnt/nupeb/dprom/envs/capsprom-py313-torch2130-cu126`, on the data disk because
the root volume is at 86%. Its package list is the frozen list of `homegpu01`
(`/mnt/nupeb/dprom/install/cu126/freeze_cu126.txt`), installed from downloaded
wheels and checked identical after installation. The original environment above
is unchanged and stays with the campaigns that use it.

`bioserver04` is accessible through the project-specific
`~/.ssh/capsprom_bioserver04` key. The recorded host has 16 logical CPUs,
32.95 GB RAM, Python 3.12.3, and no detected NVIDIA GPU. It is an auxiliary CPU
host only under the current policy; it does not open the `bioserver03` SQLite
tracking database and has no canonical training worker allocation.

`homegpu01` (added 2026-11-30, R-336) is the owner's home desktop, reached as
`ssh homegpu01` (address `10.0.0.60`, user `lauro`, project-specific
`~/.ssh/capsprom_gpuhost` key). It is WSL2 Ubuntu 26.04.1 on Windows, with an
i7-6700K (4 cores / 8 threads), 16 GB RAM of which WSL sees 7.6 GB, a GTX 1080
with 8 GB VRAM (Pascal, compute capability 6.1, driver 582.66), and 955 GB free
on the WSL disk. It is **not available around the clock**: when the desktop
sleeps or shuts down, or the WSL instance stops, every remote process ends.

- Conda environment: `/home/lauro/.conda/envs/capsprom-py313` (Miniforge in
  `~/miniforge3`), Python 3.13.18, `requirements/lock-py313.txt` with
  `torch==2.13.0+cu126` instead of the CPU build and `nvidia-nccl-cu12==2.29.3`
  (pinned by that torch build). The CUDA 12.8 and 13 builds do not ship Pascal
  kernels; the cu126 build runs the card through its `sm_60` kernels. The wheels
  are kept in `~/install/wheels` and `~/install/freeze.txt` is the frozen list.
- Remote checkout: `/home/lauro/workspace/capsprom`, a `git archive` snapshot of
  the commit named in the research log, installed with `pip install -e .`.
- Validation (synthetic data only): `tests/test_neural_training.py` passed (9),
  `scripts/validate_gpu_resume_equivalence.py --device cuda` passed, and
  `scripts/benchmark_neural_training.py --rows 8000 --epochs 3 --in-process`
  measured 1.98 s per epoch for CapsProm and 0.54 s for CNNProm, about 3 and 2
  times slower than the RTX 3060 of `bioserver03`.
- SSH: Windows forwards `10.0.0.60:22` to `127.0.0.1:2222` (`netsh interface
  portproxy`), where the WSL `ssh.socket` listens. `ssh.socket` is enabled, so it
  listens whenever WSL runs (R-458); the Windows user task `CapsProm WSL SSH` (at
  logon, R-433) starts WSL and keeps it alive with `sleep infinity`. After a restart
  the Windows user must log on. On 2026-12-02 the task started WSL and `sshd`, but
  outside connections timed out for 24 minutes until the owner restarted WSL by hand
  (R-458); if the host stays unreachable after logon, open Ubuntu or restart WSL.
- Install pitfalls: `/tmp` is a 3.9 GB tmpfs, so set `TMPDIR` to a disk path for
  large wheels; `pip` buffers multi-GB wheels in RAM, and a direct install of
  the torch wheels made the 7.6 GB WSL instance restart twice. Download wheels
  first (`pip download -d`) and install from them with `--no-index`.

## Remote usage policy

Development is local-first. Code editing, configuration drafting,
documentation, focused and fixture tests, code review, and status snapshots do
not require access to either remote host. Do not synchronize routine incremental
changes to the servers.

Use `bioserver03` only for an explicitly authorized workload with many repeated
fits, a material GPU requirement, excessive projected local runtime or memory,
or a remote-specific accelerator check. Use `bioserver04` only for explicitly
authorized heavy CPU work or backup and restore verification belonging to an
authorized remote campaign. `homegpu01` is a worker that takes units of
`bioserver03` campaigns under `specs/distributed_execution.md`. A practical planning signal is at least 20 fits,
more than two projected local hours, or less than 25 percent local memory
headroom; these are guidance thresholds rather than automatic authorization.

Synchronize only at a campaign boundary and transfer the minimum immutable
snapshot needed to reproduce that campaign. A small remote pilot is acceptable
only when explicitly authorized as a gate for a larger heavy campaign. During
ordinary development, remote hosts should not be contacted for status polling,
routine tests, documentation checks, or repository mirroring. The active
versioned contract is `configs/capsprom_remote_usage_policy_v4.yaml`, which adds
`homegpu01` and changes nothing else; versions 2 and 3 are retained as
historical policy provenance.
