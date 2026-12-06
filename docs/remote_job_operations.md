# Persistent Remote Job Operations

Long or expensive remote commands must run through a persistent asynchronous
launcher that survives SSH disconnection. This rule does not grant remote
access and does not open any scientific execution gate. The active contract is
`configs/capsprom_remote_usage_policy_v4.yaml`.

## Before launch

Inspect `manifests/remote_jobs.json`, then query the authorized host for the
registered process, scheduler identifier, result path, state, and checkpoint.
Compare the command, working directory, versioned configuration hash, and
result identity with the proposed job. If an equivalent process or completed
result exists, do not launch another copy.

## Durable launch record

Before starting the process, assign a stable project job identifier and record
the server, launcher, exact command, working directory, configuration, log,
result paths, checkpoint paths, exit-code path, and start time. Use `nohup` plus
`setsid`, or the host scheduler when available. The remote wrapper must persist
the command exit code to a dedicated file using atomic replacement;
`scripts/run_with_exit_code.sh <exit-code file> -- <command>` does this on the host.
Never write `$?` inside a locally double-quoted SSH command: the local shell expands it
first, and the file then reads 0 whatever the exit (R-385). A PID file
alone is insufficient because process identifiers may be reused and do not
show whether the command succeeded.

Immediately after launch, verify both the persistent process identity and the
declared log path. Update the registry atomically, report the identifier and
paths, and return without waiting for completion.

## Later checks and completion

There is no automatic monitoring between conversations. During a later
interaction with authorized host access, inspect every registered `pending` or
`running` job before starting equivalent work. Record the check time and report
progress from durable state or logs.

Mark a job `completed` only after the process has stopped, the persisted exit
code is zero, and every expected result, state, checkpoint, and integrity check
is present. On failure, preserve logs and resumable state, diagnose the cause,
and reuse the same scientifically equivalent job identity and checkpoints when
the runner supports recovery. Never erase failure evidence or duplicate work
merely because the SSH connection ended.

## Storage on bioserver03 (from 2026-11-18, log R-245)

Durable project storage on bioserver03 is `/mnt/nupeb/dprom`, on the data
partition (`/dev/mapper/vg0-Users`, ext4, 4.4 TB free on 2026-11-18). Every
output that must persist (plans, per-job states, kept checkpoints, MLflow stores,
logs, and transferred training copies) lives there, one folder per run, named as
in `manifests/remote_jobs.json`.

`~/workspace` is on the root filesystem, which reached 94% use. It may be used as
fast scratch while a job runs; the job's results are then moved to
`/mnt/nupeb/dprom/<run folder>` and the registry and log record the persistent
path. Run folders created under `~/workspace` before this date stay there until
the owner decides to move or remove them.

## Intermittent GPU host homegpu01 (from 2026-11-30, log R-336)

`homegpu01` is the owner's home desktop (WSL2 on Windows, GTX 1080 8 GB). It may
be off, asleep, or have its WSL instance stopped at any time, and every remote
process ends when that happens. Use it to add GPU throughput, never as the only
place a campaign can run.

- **What runs there.** Units of `bioserver03` campaigns registered for sharing, reserved
  through the lease protocol of `specs/distributed_execution.md`.
- **Access to the coordinator.** `ssh bioserver03` from `homegpu01` uses the worker key
  `~/.ssh/capsprom_bioserver03_worker`, which can only run the commands of
  `scripts/coordinator_ssh_gate.sh` (the seven worker commands of
  `specs/distributed_execution.md`). A worker loop is started with
  `python -m capsprom.distributed.worker --coordinator ssh:bioserver03 ...` as a persistent job.
- **Launch.** As on the other hosts: `setsid nohup`, a declared log, an exit-code
  file written by atomic replacement, and a registry entry with
  `"server": "homegpu01"`. The working directory is
  `/home/lauro/workspace/capsprom` and outputs go to
  `/home/lauro/workspace/capsprom/outputs/<run folder>` on the WSL disk.
- **Host unreachable.** An unreachable host or a missing process without an
  exit-code file is an interruption, not a failure: record the check time, keep
  the job `running` until the host returns, then relaunch the same job identity
  from its state. Diagnose only a non-zero exit code or a broken state.
- **Results.** Each completed fold returns to the coordinator with a hash manifest
  before the next fold counts; the WSL disk is never the only copy of a result.
- **Mixing hosts.** Paired-block affinity keeps every arm of one (dataset, seed) on one
  host, and a shared campaign pins one environment, `capsprom-py313-torch2130-cu126`
  (`configs/compute_pool_v1.yaml`).
- **Memory.** WSL sees 7.6 GB of the 16 GB RAM. Before memory-heavy work, raise
  the limit in the owner's `.wslconfig` (`[wsl2]`, `memory=12GB`) and restart WSL;
  this is a change on the owner's machine and is the owner's to make.
