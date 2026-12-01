# Environment

## Local

- Working copy used by the current sessions: `D:\workspace\capsprom` on Windows, with Git for Windows (`core.autocrlf=true`). Trust Windows `git status`; WSL git on `/mnt/d` reports CRLF-only changes on hundreds of files.
- `make` is not installed on Windows; run checks in WSL: `wsl -e bash -lc "cd /mnt/d/workspace/capsprom && make check"` (about 14 minutes on `/mnt/d`). The Makefile uses `~/.venvs/capsprom/bin/python` in WSL when present, else `.venv/bin/python`.
- A WSL copy at `~/workspace/capsprom` also exists (faster `make check`); verify which copy is current before working.
- Python 3.13; `requirements/lock-py313.txt` is the lock. Generated databases, models, datasets, predictions, and reports are ignored and never committed.

## Remote hosts

Reach them with WSL ssh (`wsl -e bash -lc 'ssh -o BatchMode=yes <host> ...'`); the names do not resolve from Git Bash or Windows OpenSSH. Send code with `git -c core.autocrlf=false archive` of a pinned commit, or every pinned hash fails remotely.

- `bioserver03`: RTX 3060 12 GB; persistent storage `/mnt/nupeb/dprom` (`~/workspace` is scratch); coordinator of the distributed campaigns; environments `/home/lauro/.conda/envs/capsprom-py313` and `/mnt/nupeb/dprom/envs/capsprom-py313-torch2130-cu126` (R-344). Deterministic CUDA sets `CUBLAS_WORKSPACE_CONFIG=:4096:8`.
- `bioserver04`: CPU only, 16 threads, 30 GB; persistent storage `/mnt/data/dprom`; environment `/mnt/data/dprom/envs/capsprom-py313` (R-354); runs G0 and remote checks of the RegulonDB-derived files (R-415). It never opens a bioserver03 MLflow store.
- `homegpu01`: the owner's home desktop, intermittent; GTX 1080 8 GB; WSL2; environment `/home/lauro/.conda/envs/capsprom-py313` (PyTorch 2.13.0+cu126); distributed worker for short resumable units (R-336, R-337).

Policy: `configs/capsprom_remote_usage_policy_v4.yaml`; operations: `docs/remote_job_operations.md`. Credentials are external and undocumented. Do not contact, launch, stop, or restart remote work without authorization.

## Launcher pitfall

When a launcher is nested inside `ssh "..."`, escape `$?` for the remote shell or put the launcher in a remote script; R-385 recorded an exit-code file that read 0 regardless because `$?` expanded locally.
