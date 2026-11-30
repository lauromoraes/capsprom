# Distributed Execution Protocol

## Status and scope

Draft (log R-337). The owner fixed the design decisions on 2026-11-30. No coordinator or
worker code exists yet, and no campaign uses this protocol. Nothing here changes a frozen
contract, a gate, or a running campaign.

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
  stored in `<campaign>/blocks.json`.
- Only that host may lease the other units of the block.
- A block whose host has completed no fold of it may be released back to the pool after
  the host has held no live lease on it for the contract's `block_release_hours`.
- A block with at least one completed fold stays with its host. Moving it means rerunning
  the whole block on another host. That needs an owner decision recorded in the log, and
  the superseded results are kept, not deleted.

Every fold result records `host`, `environment_id`, GPU name, and driver. The analysis can
then show the host of each block.

## Lease protocol

All coordinator state changes take an exclusive `flock` on `<campaign>/coordinator.lock`
and use atomic replacement.

1. **Claim.** The worker calls the coordinator over SSH. The coordinator picks the first
   pending unit in plan order that (a) has no live lease, and (b) belongs to a block that is
   unassigned or assigned to this host. It then writes
   `<campaign>/leases/<unit_key>.json` with the lease id, host, `environment_id`, contract
   and release hashes, `issued_at`, and `expires_at`, and returns the unit key and the list
   of completed folds.
2. **Heartbeat.** The worker renews `expires_at` every 5 minutes. The default time to live
   is 30 minutes.
3. **Fold return.** After each fold, the worker sends the fold's job folder and a SHA-256
   manifest to `<campaign>/inbox/<lease_id>/`. Under the lock, the coordinator checks the
   contract hash, the release hash, the unit key, and the manifest. It then copies the job
   folder into the campaign tree and marks the fold `completed` in `plan_state.json`, with
   `host`, `environment_id`, `lease_id`, `mlflow_store`, and `mlflow_run_id`.
4. **Close.** After the last fold, the worker returns the batch's MLflow store, which the
   coordinator keeps as `<campaign>/mlflow/<host>/<lease_id>.db`, and the lease is closed.
5. **Expiry.** A lease past `expires_at` is dead. Its completed and returned folds stay
   completed. The unit becomes claimable again, by the same host only (affinity), and
   resumes at the first fold not completed. A fold that finished on the worker but was not
   returned is rerun. The worker discards it when it sees that its lease is dead.

An unreachable worker therefore never blocks the coordinator. The coordinator never waits
on a worker, and the worker never holds the only copy of a completed fold for longer than
one return.

## Worker access

Each worker has its own SSH key to the coordinator (on `homegpu01`:
`~/.ssh/capsprom_bioserver03_worker`, alias `bioserver03`). On the coordinator, the key is
installed with `restrict` and a forced command:

```
restrict,command="/mnt/nupeb/dprom/coordinator/bin/coordinator_ssh_gate.sh <worker>" ssh-ed25519 ...
```

So the key gets no shell, no terminal, no port forwarding, and no `scp` or `sftp`. It can run
only the commands that `scripts/coordinator_ssh_gate.sh` lists, and every request, allowed or
refused, is logged to `/mnt/nupeb/dprom/coordinator/gate.log`. The deployed gate must match
the repository file by SHA-256. A new worker host gets its own key and an entry naming it.

## Worker execution

- The worker keeps a campaign snapshot: the code at the commit named by the contract, the
  contract and release, and the materialized inputs, verified against the plan's hashes
  before the first lease.
- For each lease, it builds a local output folder holding a read-only copy of the unit's
  plan entry. It calls the campaign runner's `run_unit` for that key with
  `device: cuda`, its own MLflow store, and the release. The runner's own gate and
  per-fold atomic state apply unchanged.
- The worker loop stops when no claimable unit is left, on a `drain` file, or when the host
  shuts down. It never polls a campaign whose release is not open.

## Runner interface

The pilot P, pilot Q, learning-rate sweep, and final-fit pilot runners already expose
`run_unit(..., key)` over a `plan_state.json` with per-fold status. That is more than three
workflows, so one adapter is justified. A runner joins the protocol by giving:

- `unit_keys(plan)`: units in plan order, with their pending folds;
- `block_of(unit)`: the paired-block key (dataset, seed);
- `run_unit(key, output_dir, device, tracking_uri, release)`;
- `fold_job_dir(unit, fold)`: the folder returned per fold.

## Rules carried over

- Gates, releases, and test-partition rules are unchanged. A worker can take only what the
  release opens.
- Remote jobs still follow `docs/remote_job_operations.md`: a `setsid nohup` launch, a
  declared log, an exit-code file, and a registry entry per worker loop.
- No result counts until it is in the coordinator's tree with a verified manifest.

## Open items

- Add each coordinator command to `scripts/coordinator_ssh_gate.sh` as it is implemented.
- Implement the coordinator commands (claim, heartbeat, return, close) and the worker loop,
  with fixture tests for claim races, expiry, affinity, and duplicate returns.
