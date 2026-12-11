# Resources Inventory

Current state of the hosts, environments, and disk use of the project. Each number
carries the UTC time of its measurement. Earlier states are in
`docs/experiment_infrastructure_audit.md` (sections 8 and 9), which is now history.

Measured on 2026-12-11 between 12:29 and 12:40 UTC by read-only queries (`df`, `du`,
`free`, `nvidia-smi`, `ps`, `find`); nothing was written on a remote host. Repository
at commit `4c63cc9`. Job states come from `manifests/remote_jobs.json` and `ps`.
`bioserver01` and `bionas01` were measured at 13:00 UTC, after the owner installed a
project key on both.

## Hosts

| Host | CPU, RAM | GPU | Compiler | Disk (used, free) | Load at 12:30 UTC |
|---|---|---|---|---|---|
| `bioserver03` | 20 threads, 62 GB | RTX 3060 12 GB, driver 580.196.07 | gcc 11.4.0 | `/` 438 GB, 87%, 57 GB free; `/mnt` 7.3 TB, 48%, 3.6 TB free | 1.2; one GPU job |
| `bioserver04` | 16 threads, 30 GB | none | none | `/` 246 GB, 45%, 131 GB free; `/mnt/data` 6.9 TB, 30%, 4.6 TB free | 0.0; idle |
| `bioserver02` | 8 threads, 62 GB | none | gcc 7.5.0 | `/` 2.7 TB, 78%, 585 GB free | 8.1; eight CPU processes |
| `homegpu01` | 8 threads, 7 GB (WSL) | GTX 1080 8 GB, driver 582.66 | none | `/` 1007 GB, 11%, 859 GB free | 0.1; idle, up 1 h 24 min |
| `bioserver01` | 8 threads, 23 GB | none | gcc 4.6.3 | `/` 184 GB, 48%, 92 GB free | 0.0; idle. Gateway only |
| `bionas01` | QNAP NAS (Linux 5.10.60-qnap) | none | n/a | `/share/CACHEDEV1_DATA` 12.8 TB, 75%, 3.2 TB free | backup destination |
| workstation | not measured here | none used | n/a | not measured here | shared by all sessions |

Notes:

- `homegpu01` does not run continuously and receives no long jobs. It is reachable
  only after the Windows user logs on (R-433).
- `bioserver02` mounts `bioserver04:/mnt/data` read-write at `/mnt/bio04` (sshfs).
  Files under `/mnt/data/dprom` are therefore readable and writable from
  `bioserver02`. Whether this fits the RegulonDB placement rules is an open question
  for the owner.
- `bioserver01` runs Ubuntu 12.04 with OpenSSH 5.9, which accepts no ed25519 key. The
  workstation (WSL) reaches it and `bionas01` with the RSA key
  `~/.ssh/capsprom_bioserver01` and `PubkeyAcceptedAlgorithms +ssh-rsa`; `bionas01`
  is reached only through `bioserver01` (`ProxyJump`).
- `bionas01` has one 16 TB disk (`sda`); its RAID 1 arrays have a single member, so
  the data volume has no redundancy. A copy there is a second copy, not an archive.
- Shares on `bionas01`: `Backups` (holds `DriveBkp`, owned by the project account),
  `Public`, and `homes`. The account is in the administrators group, can write to
  the three, and has no disk quota.
- Of the 9.5 TB used on `bionas01`, 9.6 TB (as `du` counts it) is one folder,
  `Backups/DriveBkp/sto4data-7`; `Public` and `homes` are empty.
- Route: `bionas01` (192.168.0.150) is on the internal network of `bioserver01`.
  `bioserver03` and `bioserver04` reach `bioserver01` on port 4444 but not the NAS
  directly, so a copy to the NAS goes through `bioserver01` as an SSH jump. The NAS
  has rsync 3.0.7 and `sha256sum`, and no `timeout` command.
- `bionas01` takes a snapshot of the data volume daily at 01:00, with smart
  retention (24 hourly, 7 daily, 4 weekly, 12 monthly); 14 snapshots exist. A file
  deleted there can keep using space for up to twelve months.
- `/mnt` on `bioserver03` is an LVM volume (`vg0-Users`) shared with other users of
  the host; no software RAID is visible (`/proc/mdstat` is empty). Hardware
  redundancy was not checked.

## Environments

| Host | Environment | PyTorch, CUDA | Size |
|---|---|---|---|
| `bioserver03` | `~/.conda/envs/capsprom-py313` | 2.11.0+cu128, CUDA 12.8 | 7.7 GB (`~/.conda`) |
| `bioserver03` | `/mnt/nupeb/dprom/envs/capsprom-py313-torch2130-cu126` | 2.13.0+cu126, CUDA 12.6 | 7.4 GB |
| `bioserver04` | `/mnt/data/dprom/envs/capsprom-py313` | 2.13.0+cpu | 2.6 GB |
| `homegpu01` | `~/.conda/envs/capsprom-py313` | 2.13.0+cu126, CUDA 12.6 | 8.3 GB |
| `bioserver02` | Docker image `capsprom-py313:lock`, wrapper `~/dprom/bin/python` | lock file (CPU) | 2.65 GB |

- `bioserver03` has two PyTorch versions. The job running at 12:30 UTC uses the
  2.11.0+cu128 environment. Paired arms must stay on one GPU and one PyTorch version.
- `TORCH_DISABLE_NATIVE_JIT` is not set in `~/.bashrc` or `~/.profile` on `homegpu01`,
  which has no C compiler (R-681, R-682); it still depends on each launcher.
- `bioserver02` holds one untagged Docker image of 2.56 GB from the lock build.

## Run folders and disk use

`bioserver03`, durable storage `/mnt/nupeb/dprom`: 904 GB (446 GB on 2026-12-01,
626 GB on 2026-12-06), about 50 GB a day over the last five days.

| Campaign folder | Size |
|---|---|
| `capsprom_g3_local_study_v1` | 262 GB |
| `capsprom_dynamic_dimension_pilot_v1` | 75 GB |
| `g1_local_v1` | 63 GB |
| `capsprom_global_recon_v1` | 56 GB |
| `capsprom_g3_reference_arm_v1` | 43 GB |
| `capsprom_g3_routing_ablation_v1`, `_v2` | 39 GB each |
| `capsprom_g3_local_final_v3` | 39 GB |
| `capsprom_stem_norm_pilot_v1` | 32 GB |
| `capsprom_g3_local_final_v2` | 32 GB |
| `capsprom_g3_screening_v2` | 31 GB |
| `capsprom_g2a_local_final_v1` | 31 GB |
| other folders (each below 20 GB) | about 160 GB |

- In `capsprom_g3_local_study_v1`, 19,718 checkpoint files (`*.pt`, `*.pth`, `*.ckpt`)
  hold 279.7 GB (decimal), which is the whole folder.
- Scratch on the root volume of `bioserver03`: `~/workspace` 37 GB
  (`capsprom_b3_v1` 15 GB, `capsprom` 13 GB), `~/.cache` 8.1 GB.

`bioserver04`, `/mnt/data/dprom`: 4.2 GB (environments 2.6 GB, `g0_local_grid_v2`
741 MB, `eda_eligible_scope_v1` 366 MB). `~/workspace` 924 MB.

`homegpu01`, home 96 GB: `~/dprom` 43 GB (`capsprom_g3_token_ablation_a1_v1` 25 GB,
`capsprom_g2a_local_final_v1_h2` 14 GB), `~/capsprom_runs` 37 GB
(`modeling_pilot_w_v1` 11 GB), `~/install` 6.9 GB of wheels.

`bioserver02`, `~/dprom`: 206 MB.

## Jobs at 12:30 UTC

The registry holds 117 jobs: 105 completed, 2 running, 6 stopped, 2 failed, 1 failed
by design, 1 interrupted.

| Host | Job | Evidence |
|---|---|---|
| `bioserver03` | `capsprom-g3-token-ablation-v1-bioserver03-queue` | `run_g3_local_study.py final`, epoch stage, behind `chain.sh` and `e9b_waiter.sh`, 1 h 04 min elapsed |
| `bioserver02` | `pgcaps-relative-binding-fix-bioserver02` | eight `rel2_pg.py` processes at 100% CPU, 15 min elapsed |

## Backups

`bionas01` is the approved backup destination (owner, 2026-12-11), reached through
`bioserver01`. It has 3.2 TB free, against 904 GB of project data on `bioserver03`.

| Source | Destination on `bionas01` | Content | Size | Verified |
|---|---|---|---|---|
| `bioserver03:/mnt/nupeb/dprom` | `/share/Backups/capsprom/bioserver03/` | run records and `data/` folders of every campaign without a running or queued job | 162,440 files, 8.0 GB | 2026-12-11 13:40 UTC: every file matches `SHA256SUMS.bioserver03.20261211` |

- Left out: checkpoints (`*.pt`), `envs/`, `install/`, and the folders with a running
  or queued job on 2026-12-11 (`capsprom_g3_token_ablation_a1_v1`, `_a2_v1`,
  `_a3_v1`, `substitution_sensitivity_v2_probe`, `e9b_files`).
- The script, its log, and the manifest are in
  `bioserver03:/mnt/nupeb/dprom/_backup/20261211/`. The copy ran from `bioserver03`
  with `rsync` through the `bioserver01` jump, using a forwarded SSH agent; no
  private key was placed on a server.
- No final checkpoint is backed up yet, and no other host has a backup.
- RegulonDB-derived data may be stored on every project server (owner, 2026-12-11),
  so the `data/` folders are included.

Owner rule (2026-12-11): before space is freed for an experiment, data worth keeping
must exist on more than one server; when space does not allow it, the owner is asked
for permission to go without redundancy.

## What may be cleaned (each needs owner approval)

Nothing here was touched. Sizes are upper bounds until the Experiments session
confirms which checkpoints no approved contract or backlog draft reads.

| Item | Host | Size | Condition |
|---|---|---|---|
| Checkpoints of finished campaigns | `bioserver03` | up to several hundred GB | Experiments confirms that no contract reads them |
| `~/workspace` scratch trees | `bioserver03`, root volume | 37 GB | no job runs from them |
| `~/.cache` | `bioserver03`, root volume | 8.1 GB | none |
| `~/install/wheels` | `homegpu01` | 6.7 GB | environment rebuild not planned |
| Untagged Docker image | `bioserver02` | 2.56 GB | none |
