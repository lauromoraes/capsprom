# Running Tasks and Remote Operations

## Registry state

**Verified from `manifests/remote_jobs.json` on 2026-12-01** (56 entries). Not completed:

| Job | Host | State | Log |
| --- | --- | --- | --- |
| `modeling-pilot-r-v1` | bioserver03 | running since 2026-12-01T08:50Z | R-378, R-381 |
| `capsprom-g3-routing-ablation-v1` (E8) | bioserver03 | running since 11:05Z | R-396 |
| `cnn-global-recon-study-v2-screening` (E16) | bioserver03 | running since 13:16Z | R-407 |
| `efficient-capsprom-local-study-v1-search` | homegpu01 | running since 16:02Z | R-425 |
| `modeling-pilot-s-v1/v2/v3-worker-homegpu01-1` | homegpu01 | stopped; campaigns paused and decided | R-401, R-408, R-418 |
| `modeling-pilot-q-v2-worker-homegpu01-1` | homegpu01 | interrupted (host down), replaced by worker 2, campaign complete | R-384, R-388 |
| `eukaryotic-builds-v4-recon-v1`, `-v5-recon-v2` | bioserver03 | failed (historical) | — |

The registry records what sessions registered; it is not a live process query. Several sessions launch and record jobs in parallel, so read the latest log entries before assuming a host is free.

## Safe status procedure

Only with explicit authorization for that host:

1. Read `configs/capsprom_remote_usage_policy_v4.yaml` and `docs/remote_job_operations.md`.
2. Inspect the registry entry and its log entry first.
3. On the host, check the process, the exit-code file, the log tail, the plan or ledger state, disk space, and SQLite integrity without modifying them.
4. Compare the remote contract, release, data, and ledger hashes with the local copies.
5. Mark completion only when the process is gone, the exit status is zero, every released job is done, the state is consistent, and the returned files match their checksums.

## Recovery rule

Resume through the runner's own state (ledgers and plans are rewritten atomically after each fit); never relaunch a completed command, delete state, edit a used contract, or create a second output root to bypass a lock. If integrity is uncertain, stop and preserve logs and state.
