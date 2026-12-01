# Distributed Execution Protocol

## Status and scope

Draft (logs R-337, R-347, R-351). The owner fixed the design decisions on 2026-11-30. The
coordinator and the worker are implemented and were checked with a synthetic campaign
between `bioserver03` and `homegpu01`; no research campaign uses them yet. Nothing here
changes a frozen contract, a gate, or a running campaign.

This protocol lets several hosts share the work of one campaign. `bioserver03` defines and
keeps every campaign. Worker hosts reserve batches of its pending work, run them, and return
the results, so the campaign finishes sooner. The first worker is the intermittent home
desktop `homegpu01`. Other hosts can join later without code changes.

## Owner decisions (2026-11-30)

| Point | Decision | Quote |
| --- | --- | --- |
| Roles | `bioserver03` keeps each campaign; workers pull batches from it; the mechanism admits more hosts later | "homegpu01 busca lotes para acelerar a finalização destes" |
| Cross-host comparability | Paired block: every arm of one (dataset, seed) runs on one host | "Bloco pareado" |
| Batch | One unit (dataset, arm, seed) with its five folds | "Unidade, 5 folds" |
| MLflow | One local store per batch, returned with the batch and referenced by each job | "Store local por lote" |
| Software | New campaigns use one PyTorch build on every host: `2.13.0+cu126` | "Alinhar em cu126" |

## Roles

- **Coordinator: `bioserver03`.** Holds the campaign root under `/mnt/nupeb/dprom/<run>`:
  contract, release, `plan_state.json`, materialized inputs, leases, returned results, and
  MLflow stores. `plan_state.json` stays the single source of truth, and only the
  coordinator writes it.
- **Workers.** Every host that runs units, including `bioserver03` itself. While a campaign
  is shared, `bioserver03` also takes units through leases, never by `run_queue` on the
  central plan.

## Execution environment

A campaign contract names one execution environment. Only hosts on which that environment
is validated may take its units. The first environment is:

| Field | Value |
| --- | --- |
| `environment_id` | `capsprom-py313-torch2130-cu126` |
| Python | 3.13 |
| PyTorch | `2.13.0+cu126` |
| Other packages | `requirements/lock-py313.txt`, with `nvidia-nccl-cu12==2.29.3` |
| Validated on | `homegpu01` (R-336); `bioserver03` (R-344), in a separate Conda environment |

The existing `bioserver03` environment (`2.11.0+cu128`) stays unchanged for campaigns that
already use it. The cu126 build has no kernels for GPUs newer than the cu126 toolkit (for
example Blackwell). Such a host joins only a campaign whose contract names a different
environment.

**Validating an environment on a host:**
1. `tests/test_neural_training.py` passes on CUDA.
2. `scripts/validate_gpu_resume_equivalence.py --device cuda` passes: continuous and resumed
   runs agree within the host.
3. `scripts/benchmark_neural_training.py` is recorded, with its history hashes.
4. The research log records GPU, driver, and frozen package list.

Results of the same fixture on two hosts are reported, not required to be equal. GPU
architecture changes cuDNN algorithm choices, so cross-host bit equality is not expected.

## Compute pool

`configs/compute_pool_v1.yaml` lists every host that may act as a worker: SSH alias, GPU,
VRAM, availability (`continuous` or `intermittent`), the validated `environment_id`s with
their interpreter paths, and the maximum number of concurrent leases. Adding a host adds an
entry and a research-log record of its validation; it needs no code change.

The campaign contract adds an `execution` block:

```yaml
execution:
  coordinator: bioserver03
  environment_id: capsprom-py313-torch2130-cu126
  pool: [bioserver03, homegpu01]
  affinity: paired_block        # key: (dataset_id, seed)
  lease_unit: unit              # (dataset_id, arm, seed), all folds
```

## Paired-block affinity

The analysis compares arms paired by (dataset, seed). So every unit of a block
(dataset, seed) runs on the same host, and every paired difference is computed within one
host and one environment.

- The first lease of any unit of a block assigns the block to that host. The assignment is
  stored in `blocks.json`.
- Only that host may lease the other units of the block.
- A block with no completed job may be released back to the pool after its host has held
  no live lease on it for the campaign's `block_release_hours`.
- A block with at least one completed job stays with its host. Moving it means rerunning
  the whole block on another host. That needs an owner decision recorded in the log, and
  the superseded results are kept, not deleted.

Every job result records `host`, `environment_id`, and the worker's Python, PyTorch, and
GPU. The analysis can then show the host of each block.

## Lease protocol

Code: `src/capsprom/distributed/coordinator.py`. The coordinator root is
`/mnt/nupeb/dprom/coordinator`. Every state change takes an exclusive `flock` on
`campaigns/<id>/coordinator.lock` and writes by atomic replacement.

0. **Register (owner, on the coordinator).** `register <id> --spec <json>` names:
   - the plan and the output folder;
   - the files a worker needs (`files_root`, `worker_files`);
   - the pool and the `environment_id`;
   - the runner (`run`: runner, config, release, device);
   - the lease time to live (default 30 min) and the block release window (default 12 h).

   A block that already has completed jobs is assigned to the job's `host`, or to the
   coordinator for jobs run before sharing. `set-status <id> paused|open` stops or resumes
   claims. `status <id>` reports completion by host, live leases, and blocks.
1. **Claim.** If the worker already holds a live lease, the coordinator returns it.
   Otherwise it picks the first unit in plan order that:
   - has a pending job;
   - has no live lease;
   - belongs to a block that is unassigned, assigned to this worker, or releasable.

   It writes `leases/<lease_id>.json` and returns the unit entry, the plan header, and the
   `run` block. A worker outside the pool, or with another `environment_id`, is refused.
2. **Heartbeat.** The worker renews `expires_at` every 5 minutes while a job runs. A refused
   heartbeat means the lease is dead, and the worker stops the job.
3. **Return.** After each job, the worker sends a tar on standard input. It holds:
   - a manifest: lease, unit, job, contract hash, the job's plan entry, and the SHA-256 of
     every file;
   - the files the job created or changed, and every other file in the folders it wrote to
     (a rerun resumes from an interrupted attempt's files and may leave some unchanged,
     R-391);
   - a copy of the lease's MLflow store.

   Under the lock, the coordinator checks that:
   - the lease is alive and belongs to this worker;
   - the unit, the job, and the contract hash match;
   - every hash matches.

   It refuses absolute or `..` paths (the tar is unpacked with the `data` filter), and it
   refuses to overwrite a file that another unit returned. It then:
   - copies the files into the output folder;
   - stores the MLflow copy as `mlflow/<worker>/<lease_id>.db`;
   - marks the job completed in `plan_state.json`, with `host`, `environment_id`,
     `lease_id`, `mlflow_store`, `files_sha256`, the worker's Python, PyTorch, and GPU, and
     `returned_at`.

   A repeated identical return is a no-op.
4. **Close or release.** `close` ends a lease whose unit has no pending job. `release`
   hands an unfinished unit back (used by `DRAIN`). The block keeps its host in both cases.
5. **Expiry.** A lease past `expires_at` is dead. Returned jobs stay completed. A job that
   finished on the worker but was not returned is rerun when the unit is claimed again.

An unreachable worker therefore never blocks the coordinator. The coordinator never waits
on a worker, and the worker never holds the only copy of a completed job for longer than
one return.

## Worker access

Each worker has its own SSH key to the coordinator (on `homegpu01`:
`~/.ssh/capsprom_bioserver03_worker`, alias `bioserver03`). On the coordinator, the key is
installed with `restrict` and a forced command:

```
restrict,command="/mnt/nupeb/dprom/coordinator/bin/coordinator_ssh_gate.sh <worker>" ssh-ed25519 ...
```

So the key gets no shell, no terminal, no port forwarding, and no `scp` or `sftp`.

- **Accepted commands:** `ping`, `snapshot`, `claim`, `heartbeat`, `release`, `close`, and
  `return`, each with its exact number of words.
- **Word format:** every word must match `[A-Za-z0-9][A-Za-z0-9._-]*`.
- **Execution:** the gate runs the coordinator with a fixed interpreter, code folder
  (`/mnt/nupeb/dprom/coordinator/code/src`), root, and worker name. Owner commands are
  never reachable through it.
- **Log:** every request, allowed or refused, goes to
  `/mnt/nupeb/dprom/coordinator/gate.log`.

The deployed gate must match the repository file by SHA-256. A new worker host gets its own
key and an entry naming it.

## Worker execution

Code: `src/capsprom/distributed/worker.py` and `unit.py`.

```
python -m capsprom.distributed.worker --campaign <id> --name <worker> \
    --environment capsprom-py313-torch2130-cu126 --coordinator ssh:bioserver03 \
    --workdir ~/capsprom_worker
```

On the coordinator itself, `--coordinator local:/mnt/nupeb/dprom/coordinator` calls the
same commands without SSH.

- **Snapshot.** Before the first claim, the worker fetches `worker_files` as a tar with a
  hash manifest, verifies every file, and keeps it as `<workdir>/<id>/root`. When the
  snapshot has `src/`, jobs run with that code (`PYTHONPATH`). The code is then the one the
  campaign pins, not the worker's own checkout.
- **One job per process.** For each pending job, the worker writes a local
  `plan_state.json`:
  - earlier jobs carry their accepted entries;
  - the target job is pending;
  - later jobs are masked as completed.

  It then runs `python -m capsprom.distributed.unit`, which calls the runner's `run_unit`.
  The runner therefore runs exactly that job, with its own gate, release check, and atomic
  state.
- **Output folder.** `<workdir>/<id>/out` persists across leases, so a resumed unit finds
  its earlier files. Jobs run with this folder as working directory. Before a new lease, an
  earlier lease's `mlflow.db` moves to `mlflow_archive/`, so each lease has its own store.
- **Stop.**
  - The loop ends when nothing is claimable for this worker.
  - It also ends between jobs when `<workdir>/DRAIN` exists; the unit is then released.
  - A failed job stops the worker, with its log in `<workdir>/<id>/logs/`, and the lease is
    left to expire: a failure is diagnosed before any retry.

## Runners

`src/capsprom/distributed/unit.py` maps a runner name to its `run_unit`:
- `modeling_pilot_q` (pilot Q, with `device`);
- `modeling_pilot` (pilot P);
- `final_fit_pilot`.

These runners share the plan shape the coordinator relies on: `units`, each with `key`,
`dataset_id`, `seed`, and `jobs` whose entries carry `status`. A new runner joins by adding
one entry. `synthetic` writes one small file per job, without data or training; it exists
to check the protocol between hosts.

## Rules carried over

- Gates, releases, and test-partition rules are unchanged. A worker can take only what the
  release opens.
- Each worker loop is a long remote command, so it follows `docs/remote_job_operations.md`:
  a `setsid nohup` launch, a declared log, an exit-code file, and a registry entry.
- No result counts until it is in the coordinator's tree with a verified manifest.

## Open items

- Shared campaigns are new contracts: each names the `environment_id`, the pool, and the
  runner. None exists yet.
- The coordinator code on `bioserver03` is a copy of `src/capsprom/distributed`, plus the
  two modules it imports, at the commit named in the log. It is redeployed only by owner
  decision.
