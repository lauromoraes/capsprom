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
| `bioserver03` | 20 threads, 62 GB | RTX 3060 12 GB, driver 580.196.07 | gcc 11.4.0 | `/` 438 GB, 87%, 57 GB free; `/mnt` 7.3 TB, 41%, 4.1 TB free (14:25 UTC, after the cleanup) | 1.2; one GPU job |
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
  `bioserver02`. RegulonDB-derived data may be stored on every project server
  (owner, 2026-12-11), so the mount breaks no placement rule.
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

`bioserver03`, durable storage `/mnt/nupeb/dprom`: 373 GB at 14:25 UTC, after the
cleanup below (446 GB on 2026-12-01, 626 GB on 2026-12-06, 904 GB at 12:35 UTC,
about 50 GB a day over the five days before). At 20:07 UTC it holds 389 GB; the
table below is the 14:25 UTC state.

| Campaign folder | Size |
|---|---|
| `capsprom_dynamic_dimension_pilot_v1` | 75 GB |
| `capsprom_g3_local_final_v3` | 39 GB |
| `g1_local_v1` | 32 GB |
| `capsprom_stem_norm_pilot_v1` | 32 GB |
| `capsprom_g3_local_study_v1` | 25 GB |
| `capsprom_g2a_local_final_v1` | 20 GB |
| `capsprom_symmetry_pilot_v1` | 19 GB |
| `capsprom_f1_rate_pilot_v1` | 18 GB |
| `capsprom_worker` | 17 GB |
| other folders (each below 12 GB) | about 96 GB |

- Checkpoints are 353 GiB of the 373 GB: 26,433 `best.pt` files (best epoch,
  222.9 GiB) and 15,825 `best.latest.pt` files (resume state, 129.6 GiB). Each fit
  keeps these two files and rewrites them every epoch.
- Scratch on the root volume of `bioserver03`: `~/workspace` 37 GB
  (`capsprom_b3_v1` 15 GB, `capsprom` 13 GB), `~/.cache` 8.1 GB.

`bioserver04`, `/mnt/data/dprom`: 4.2 GB (environments 2.6 GB, `g0_local_grid_v2`
741 MB, `eda_eligible_scope_v1` 366 MB). `~/workspace` 924 MB.

CPU job on `bioserver04` at 17:50 UTC on 2026-12-15: the positional-feature pilot
for the classical baselines, stage 2 grid (PF, R-949), owned by the FeatureLab
session. Job `positional-classical-features-pilot-v2-grid`, pid 1287598, nice 10,
started 17:41:41 UTC, one fit at a time (XGBoost on 8 threads), window of 4 h with
a ceiling of 5 h. Run folder `/mnt/data/dprom/positional_classical_features_pilot_v2`,
265 MB; process at 0.6 GB resident, load 5.7 of 16 threads, 29 of 30 GB of RAM
available, `/mnt/data` 30% used with 4.6 TB free. The host has no other job.

The grid ended at 22:22:57 UTC on 2026-12-15 with exit 0, after 4 h 41 min of wall
time (inside the 5 h ceiling), with a peak of 1.3 GB resident; the run folder holds
345 MB. `bioserver04` is idle again at 22:25 UTC (load 0.2).

`bioserver03` at 22:25 UTC on 2026-12-15: E11 stage 1a was resumed by its owner at
20:45 UTC with eight processes (load 8.0 of 20 threads); the MONITOR session
projects 34 to 41 h more. The GPU is free; `/mnt` at 43%, `/` at 87%.

Fleet at 20:27 UTC on 2026-12-16: no project job runs on any host. E11 stage 1a
ended at 11:58:39 UTC with the eight shards at exit 0 (reported by the MONITOR
session); its run folder holds 116 MB. `bioserver03` is idle (load 0.00, GPU at
0%, `/mnt` at 43% with 4.0 TB free, `/` at 87% with 57 GB free); `bioserver04` and
`bioserver02` are idle. `homegpu01` does not answer ssh (`No route to host` to
10.0.0.60; timeouts at 20:25 UTC per the MONITOR session); no job was running
there.

E11 stage 1b (substitution sensitivity) started on `bioserver03` at 20:57:53 UTC on
2026-12-16, launched by the Experiments session with the owner's authorization:
eight single-thread CPU processes at nice 10, no GPU, run folder
`/mnt/nupeb/dprom/substitution_sensitivity_v2_stage_1b`, expected to end near
05:00 UTC on 2026-12-17 (7 to 10 h). The GPU stays free.

`homegpu01` answers again at 21:41 UTC on 2026-12-16, 2 minutes after a boot: load
0.1, GTX 1080 at 0% with 482 MiB in use, `/` at 11% with 856 GB free, no job. It
was also unreachable on the morning of 2026-12-15 (reported by the MONITOR
session); the cause of the outages was not investigated.

CPU job on `bioserver04` at 11:11 UTC on 2026-12-17: the positional-feature pilot
for the classical baselines, stage 3 grid (PF, R-1018), owned by the FeatureLab
session. Job `positional-classical-features-pilot-v3-grid`, pid 1372561, nice 10,
started 11:00:11 UTC, one fit at a time (XGBoost on 8 threads), 46,080 fits in
9,216 trials, window of 18 h with a ceiling of 20 h (07:00 UTC on 2026-12-18);
expected end no earlier than 01:00 UTC on 2026-12-18. Run folder
`/mnt/data/dprom/positional_classical_features_pilot_v3`, 269 MB, which includes a
102 MB copy of the training data of stage 2; process at 0.7 GB resident, load 5.2
of 16 threads, 29 of 30 GB of RAM available at 10:58 UTC, `/mnt/data` 30% used
with 4.6 TB free. The host has no other job; `make check-remote` runs of other
sessions share its threads.

Stage 3 grid at 14:02 UTC on 2026-12-17, after 3 h 02 min: 18,234 of 46,080 fits
in the ledger, about 4,900 fits per hour over the last 48 minutes (14,304 fits at
13:14 UTC, reported by the FeatureLab session). The process runs at 448% CPU with
0.8 GB resident; load 6.9 of 16 threads, 28 of 30 GB of RAM available. The run
folder holds 324 MB (ledger 9.2 MB, MLflow database 57 MB); `/mnt/data` stays at
30% with 4.6 TB free. At that rate the grid would end near 19:40 UTC, which is a
floor: the fits done so far were not split by model family, and the owner expects
the XGBoost part to be slower.

The stage 3 grid ended at 23:57:19 UTC on 2026-12-17 with exit 0, after 12 h 57 min
of wall time (inside the 18 h window), with a peak of 1.4 GB resident; the run
folder holds 415 MB, which its owner keeps for the readout. `bioserver04` has no
project job at 23:58 UTC; `/mnt/data` stays at 30% with 4.6 TB free.

Reservation on `bioserver03`: the G3 dimension screening, stage S1
(`configs/g3_dimension_screening_v1_release_v1.yaml`, authorized by the owner on
2026-12-17, R-1033). One GPU job at a time on the RTX 3060: one anchor equivalence
job and 520 inner-fold fits, order of magnitude 3 h of GPU time (the release stops
the run if its timing probe projects more than 6 h). The host is fixed by the
anchor, which was computed on this GPU (R-1032). Run folder
`/mnt/nupeb/dprom/g3_dimension_screening_v1`, not yet created at 18:58 UTC on
2026-12-17; checkpoints are estimated here at up to 8 GB (520 files of at most
15 MB, the size seen in the G3 final v3 folder). The run reads its inputs in place,
by symbolic links, from `/mnt/nupeb/dprom/capsprom_g3_local_final_v3` (39 GB),
which therefore must not be moved or deleted while S1 exists. Host at 18:58 UTC:
idle (load 0.08 of 20 threads), 61 of 62 GB of RAM available, GPU at 0% with
1 MiB in use, `/mnt` at 43% with 4.0 TB free, `/` at 87% with 57 GB free, up since
the boot of 2026-12-15 17:54 UTC.

S1 ran and ended: timing probe from 19:03:37 to 19:07:21 UTC on 2026-12-17 (exit
0), run from 00:28:59 to 03:39:02 UTC on 2026-12-18 (3 h 10 min, exit 0). The run
folder holds 6.1 GB at 21:18 UTC on 2026-12-18: 521 result files (the equivalence
job and 520 fold jobs), 1,042 checkpoints, `decide.json` and probe outputs written
later by its owner. `/mnt` stays at 43% with 4.0 TB free; the host has not
restarted. The reservation is over; the hold on `capsprom_g3_local_final_v3` lasts
while the S1 folder links to it. At 21:15:41 UTC on 2026-12-18 another GPU job
started on the host: a search probe of the G3 local study v2
(`/mnt/nupeb/dprom/capsprom_g3_local_study_v2`, 137 MB, at most 10 fits), still
running at 21:19 UTC.

`homegpu01`, home 96 GB: `~/dprom` 43 GB (`capsprom_g3_token_ablation_a1_v1` 25 GB,
`capsprom_g2a_local_final_v1_h2` 14 GB), `~/capsprom_runs` 37 GB
(`modeling_pilot_w_v1` 11 GB), `~/install` 6.9 GB of wheels.

`bioserver02`, `~/dprom`: 206 MB.

`bioserver02` at 18:28 UTC on 2026-12-15: idle. Load 0.00, 61 of 62 GB of RAM
available, no container and no project process; `/` at 78% with 585 GB free. The
registry listed `pgcaps-cosine-decay-bioserver02` as running (pid 21311), but
that run ended on 2026-12-11 at 23:00 UTC (`~/dprom/pgcaps_shift/pgdecay/exit_code`
reads `first 0 retry 0 (0)`; end time reported by the MONITOR session). The same
holds for `pgcaps-combined-position-bioserver02` (pid 27640), which ended on
2026-12-12 near 11:32 UTC with exit 0 (reported by the MONITOR session), so the
host has had no project job since then. The registry now marks both entries as
completed (R-980, R-981).

## Jobs at 12:30 UTC

The registry holds 117 jobs: 105 completed, 2 running, 6 stopped, 2 failed, 1 failed
by design, 1 interrupted.

| Host | Job | Evidence |
|---|---|---|
| `bioserver03` | `capsprom-g3-token-ablation-v1-bioserver03-queue` | `run_g3_local_study.py final`, epoch stage, behind `chain.sh` and `e9b_waiter.sh`, 1 h 04 min elapsed |
| `bioserver02` | `pgcaps-relative-binding-fix-bioserver02` | eight `rel2_pg.py` processes at 100% CPU, 15 min elapsed |

## CPU jobs on `bioserver03` at 21:33 UTC

Three CPU campaigns share the host with the GPU job above. Every CPU process runs
with one thread, nice 10, `CUDA_VISIBLE_DEVICES` empty, and the
`~/.conda/envs/capsprom-py313` environment; the GPU job runs at nice 0.

| Campaign | Run folder under `/mnt/nupeb/dprom` | Processes | Started (UTC) | Jobs done | Size |
|---|---|---|---|---|---|
| Substitution sensitivity, stage 1a (E11) | `substitution_sensitivity_v2` | 8 | 15:02 | 188 of 1,620 (23:01) | 55 MB, 15 MB of it output (23:01) |
| Capsule internals reading (XA1) | `explainability_xa1_v1` | 4; ended 21:12, every shard exit 0; readout running | 19:47 | 1,080 of 1,080 | 11.6 GB |
| Corrected attribution, calibration (XA2) | `corrected_attribution_xa2_v1` | 4 (shards 0 to 3 of 8) | 21:12 | 23 of 1,620 | 5 MB of output |

- Host at 21:33 UTC: load 14.1 of 20 threads, 50 GB of RAM available. Twelve CPU
  processes and the GPU job run, plus the XA1 readout; no further CPU work fits on
  `bioserver03` until these end, and `bioserver04` is idle.
- `bioserver03` has 10 physical cores (i9-10850K, two threads each). With more
  than 9 CPU processes beside the GPU job, the GPU job shares a physical core, and
  nice 10 does not prevent that.
- Measured effect on the token ablation job (E9) at 20:15 UTC: on the one dataset
  that spans the XA1 start (`ipro-mp-10`), the median time per epoch went from
  1.78 s (29 fits before 19:48 UTC) to 2.19 s (21 fits after), 23% slower. Its main
  thread uses 90 to 100% of one core and the GPU stays at 42 to 53% (60 s sample),
  so the job is bound by one CPU thread, not by the GPU. No slowdown showed while
  only the eight E11 processes ran. Limits: one dataset, different seeds before and
  after, and time per fit taken from consecutive `result.json` times. Only the wall
  time changes; the Experiments session was told.
- E11 stage 1a at 23:01 UTC: 188 jobs done in 8 h, all of the tuned CapsProm, none
  failed; 10 to 25 jobs an hour over the last six hours, 22 on average. The 352
  CapsProm jobs left take about 16 h at that pace. The 1,080 jobs of the two CNN
  models have not run; if they are faster in the proportion the XA2 release
  measured (43% and 25% of the CapsProm time), the stage ends during 2026-12-13.
  That proportion comes from another experiment, and the size of the remaining
  datasets was not measured.
- XA1 was launched by `explainability_xa1_v1/xa_chain.sh` (R-903), which no longer
  runs.
- Every write stays in the campaign's own output folder: shard plan states (the
  atomic write keeps its temporary file in the same folder), per-job `.npz` files
  under `jobs/` and `host_only/`, and one MLflow SQLite store per shard, with no
  artifact folder. Nothing goes to the root volume (`scripts/run_explainability.py`,
  `src/capsprom/xa_run.py`; the copies on the host match the repository by SHA-256).
- The XA run folders link to the data and outputs of G3 local final v3, G2a local
  final, and G1 local. The code only reads through the links; the links themselves
  are writable.
- XA1 ended with 11.6 GB, nearly all under `host_only/` (about 11 MB per job), in
  1 h 24 min. The XA2 output is small: after 23 jobs, all of the tuned CapsProm,
  the per-job `.npz` files have a median of 2.7 kB and `host_only/` is empty, so
  the 1,620 jobs project to under 50 MB, MLflow stores included. The other two
  models are not measured yet.
- XA2 runs in two waves of four shards (owner, 2026-12-11, R-903), to leave a
  physical core to the GPU job: `corrected_attribution_xa2_v1/xa_waves.sh` starts
  shards 4 to 7 when shards 0 to 3 exit. The Experiments session expects the end
  near 15:00 UTC on 2026-12-12.
- Update at 20:48 UTC on 2026-12-13: XA2 ended at 19:19 UTC with the eight shards
  at exit 0 and 1,620 of 1,620 jobs, and its readout ran (reported by the
  Experiments session); the run folder holds 87 MB and no XA process is left on the
  host. The eight E11 processes and the next token ablation job
  (`capsprom_g3_token_ablation_a2_v1`) still run; load 9.9 of 20 threads, `/mnt`
  at 42% (4.1 TB free).
- Occupancy outlook reported by the MONITOR session at 20:48 UTC on 2026-12-13,
  not measured here: the GPU stays with the token ablation A2 job for 2 to 5 more
  days of epochs (791 of 1,800 fits), with A3 after it; E11 stage 1a has 418 of
  1,620 jobs and keeps eight CPU processes until about 2026-12-17 (rough
  projection), which replaces the earlier estimate of an end during 2026-12-13.
- E11 stage 1a measured at 21:14 UTC on 2026-12-13, after 54 h 12 min: 420 of
  1,620 jobs done, all of the tuned CapsProm, none failed; 120 CapsProm jobs and
  the 1,080 jobs of the two CNN models are left. The pace fell to 46 jobs in the
  last 12 h (about 4 an hour, against 22 an hour on 2026-12-11), so the remaining
  CapsProm jobs take about 31 h. With the CNN models at 43% and 25% of the
  CapsProm time (a proportion from another experiment), the stage ends around
  2026-12-17. Eight processes at 99.8% of a core, 1.0 to 1.4 GB each; run folder
  66 MB; load 9.4 of 20 threads, 50 GB of RAM available.
- **Unplanned restart of `bioserver03` on 2026-12-15:** the journal of the previous
  boot stops at 17:50:16 UTC with no shutdown sequence and the host came back at
  17:54:24 UTC, so it was a hard stop (power, reset or crash), not an orderly
  reboot. No `Automatic-Reboot` is set for unattended upgrades and no other user
  was logged in. It booted kernel 5.15.0-208, installed on 2026-12-08 and waiting
  for the next boot, in place of 5.15.0-204. The login records show two earlier
  boots without a shutdown record (2026-11-23 and 2026-12-01). E11 stage 1a lost
  its eight processes at 953 of 1,620 jobs (reported by the MONITOR session); its
  state on disk survived and the run is resumable by its owner. Measured at 17:56
  UTC: `/mnt` mounted at 43%, the GPU answers, no project job running. Cause not
  established: no root access, and the hardware logs were not read.
- GPU change at 21:02 UTC on 2026-12-13 (owner decision, R-930): the token
  ablation A2 job was stopped and A3 (`capsprom_g3_token_ablation_a3_v1`) started,
  which supersedes the GPU outlook above. The Experiments session expects A3 to
  end on 2026-12-14 between 15:00 and 18:00 UTC; if the owner authorizes, a faster
  A2 v2 (18 to 22 h) and G2a v2 (about 3 h) follow.
- **Hold on the stopped A2 run:** keep
  `/mnt/nupeb/dprom/capsprom_g3_token_ablation_a2_v1` (14 GB at 21:09 UTC) as the
  record of the stopped execution; nothing in it will be resumed.
- `homegpu01` did not answer ssh at 21:04 UTC on 2026-12-13 (reported by the
  Experiments session; not rechecked here).
- XA1 output, hold released at 23:31 UTC on 2026-12-13: the Experiments session
  reports that no step, approved contract or backlog draft still reads
  `/mnt/nupeb/dprom/explainability_xa1_v1/outputs/explainability_xa1_v1/` (the
  readout was recomputed, R-937). Deleting it still needs the owner's approval.
  `host_only/` (12 GB) is a single copy, kept on the host by the contract, so the
  two-copy rule is not met; it is the only input that can redo the recomputation.
  The link `explainability_xa1_v1_recompute_v1/outputs/explainability_xa1_v1`
  points to this folder and breaks if it is moved or deleted.
- XA1 recomputation output:
  `/mnt/nupeb/dprom/explainability_xa1_v1_recompute_v1/outputs/explainability_xa1_v1_recompute_v1/`,
  260 MB at 23:31 UTC. Jobs, plan states and readout are also on the workstation,
  verified by hash (reported by the Experiments session); the MLflow stores exist
  only on the server.

## Backups

`bionas01` is the approved backup destination (owner, 2026-12-11), reached through
`bioserver01`. It has 3.2 TB free, against 904 GB of project data on `bioserver03`.

| Source | Destination on `bionas01` | Content | Size | Verified |
|---|---|---|---|---|
| `bioserver03:/mnt/nupeb/dprom` | `/share/Backups/capsprom/bioserver03/` | run records and `data/` folders of every campaign without a running or queued job | 162,440 files, 8.0 GB | 2026-12-11 13:40 UTC: every file matches `SHA256SUMS.bioserver03.20261211` |
| same | same | final `best.pt` of routing ablation v2, reference arm, G3 local final v1 and v3, G2a local final (three folders), and G1 local | 2,390 files, 22.9 GB | 2026-12-11 14:23 UTC: every file matches `SHA256SUMS.bioserver03.finals.20261211` |
| `bioserver04:/mnt/data/dprom/external_code` | `/share/Backups/capsprom/external_code/` | third-party code cited in the thesis, kept for literature checks: `calico__basenji@06ce5d3` (Apache-2.0) and `kundajelab__bpnet@f4593ee` (MIT) | 607 files, 165 MB | 2026-12-11 21:02 UTC: every file matches the `SHA256SUMS` of its folder, and the two `SHA256SUMS` files match the source |

- `external_code` (owner, 2026-12-11) holds one read-only folder per repository and
  commit, `<owner>__<repo>@<commit>`, with `SOURCE.txt` (URL, full commit, clone
  time, license) and `SHA256SUMS`; the `.git` folder is not kept. The session that
  runs the literature check writes the folder; other checks record only the URL,
  commit, and file line in `docs/literature_screening/`.
- Left out: checkpoints (`*.pt`), `envs/`, `install/`, and the folders with a running
  or queued job on 2026-12-11 (`capsprom_g3_token_ablation_a1_v1`, `_a2_v1`,
  `_a3_v1`, `substitution_sensitivity_v2_probe`, `e9b_files`).
- The script, its log, and the manifest are in
  `bioserver03:/mnt/nupeb/dprom/_backup/20261211/`. The copy ran from `bioserver03`
  with `rsync` through the `bioserver01` jump, using a forwarded SSH agent; no
  private key was placed on a server.
- No other host has a backup, and fold checkpoints have a single copy.
- RegulonDB-derived data may be stored on every project server (owner, 2026-12-11),
  so the `data/` folders are included.

Owner rule (2026-12-11): before space is freed for an experiment, data worth keeping
must exist on more than one server; when space does not allow it, the owner is asked
for permission to go without redundancy.

## Cleanup of 2026-12-11

The owner approved three blocks of checkpoint removal on `bioserver03`; the
Experiments session confirmed that no approved contract or backlog draft reads the
files. Only `best.pt` and `best.latest.pt` under `outputs/` were removed, between
14:04 and 14:25 UTC; plans, logs, ledgers, locks, and MLflow stores stay.

| Block | Removed | Files | Size |
|---|---|---|---|
| 1 | every checkpoint of the G3 local study search, the global recon screening, G3 screening v1 to v3, routing ablation v1, and G3 local final v2 | 35,510 | 393.4 GiB |
| 2 | routing ablation v2 and reference arm: resume state and fold checkpoints; the final `best.pt` stay | 7,920 | 73.4 GiB |
| 3 | G1 local and G2a local final: resume state only; every `best.pt` stays | 4,123 | 34.9 GiB |
| 3 | G3 local final v1, epoch-floor sensitivity, and epoch-rule comparison (inside the G3 local study and G1 folders): resume state only | 3,964 | 34.5 GiB |

- Total: 51,517 files, 536 GiB. Free space on `/mnt` went from 3,659 GB to 4,194 GB.
- Kept on purpose: `logs/*_mtb_corrupted_checkpoint` of G3 screening v1 and the
  `equivalence` folder of routing ablation v1.
- A campaign without its `best.latest.pt` cannot be resumed: training fails when the
  state file exists and the resume checkpoint does not (`neural_training.py`).
- The lists of removed files and the log are in
  `bioserver03:/mnt/nupeb/dprom/_cleanup/20261211/`.

## What may be cleaned (each needs owner approval)

Nothing here was touched.

| Item | Host | Size | Condition |
|---|---|---|---|
| Checkpoints of pilots owned by other sessions (dynamic dimension, symmetry, stem normalization, F1 rate, pilots Y, K, Z, efficient dimension study, `capsprom_worker`) | `bioserver03` | about 188 GiB | the owning session or the owner confirms that nothing reads them |
| `~/workspace` scratch trees | `bioserver03`, root volume | 37 GB | no job runs from them |
| `~/.cache` | `bioserver03`, root volume | 8.1 GB | none |
| `~/install/wheels` | `homegpu01` | 6.7 GB | environment rebuild not planned |
| Untagged Docker image | `bioserver02` | 2.56 GB | none |
