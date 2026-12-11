import io
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("fcntl")

from capsprom.distributed import coordinator as c  # noqa: E402
from capsprom.state import write_json_atomic  # noqa: E402
from capsprom.distributed.worker import build_return, main as worker_main, masked_plan, returned_files  # noqa: E402

ENV = "capsprom-py313-torch2130-cu126"
T0 = 1_000_000.0


def _plan(path: Path) -> None:
    units = [
        {"key": f"{d}--{arm}--s1", "dataset_id": d, "arm": arm, "seed": 1,
         "jobs": {"fold0": {"status": "pending"}, "fold1": {"status": "pending"}}}
        for d in ("d1", "d2") for arm in ("A", "B")
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"config_sha256": "cfg", "datasets": [], "units": units}))


@pytest.fixture
def camp(tmp_path: Path) -> dict[str, Path]:
    output = tmp_path / "campaign_out"
    _plan(output / "plan_state.json")
    files = tmp_path / "files"
    (files / "configs").mkdir(parents=True)
    (files / "configs/synthetic.json").write_text("{}\n")
    root = tmp_path / "coord"
    c.register(root, "camp", plan_path=output / "plan_state.json", output_dir=output, files_root=files,
               worker_files=["configs"], pool=["w1", "w2"], environment_id=ENV, coordinator_host="w1",
               run={"runner": "synthetic", "config": "configs/synthetic.json"}, lease_ttl_seconds=600,
               block_release_hours=1.0, now=T0)
    return {"root": root, "output": output, "tmp": tmp_path}


def _return(root: Path, lease: str, unit: str, job: str, files: dict[str, bytes], tmp: Path, *,
            worker: str = "w1", now: float = T0 + 10, config: str = "cfg", manifest_files: dict | None = None) -> dict:
    out = tmp / f"wk-{lease}-{job}"
    for name, data in files.items():
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(data)
    digests = {n: c.sha256_path(out / n) for n in files}
    manifest = {"lease_id": lease, "unit_key": unit, "job": job, "config_sha256": config,
                "job_entry": {"status": "completed", "best_epoch": 3}, "files": manifest_files or digests,
                "mlflow_sha256": None}
    bundle = tmp / f"{lease}-{job}.tar"
    build_return(bundle, manifest, out, list(files), None)
    return c.accept_return(root, "camp", worker, lease, job, io.BytesIO(bundle.read_bytes()), now=now)


def test_claims_follow_plan_order_and_keep_each_block_on_one_worker(camp: dict[str, Path]) -> None:
    root = camp["root"]
    first = c.claim(root, "camp", "w1", ENV, now=T0)
    again = c.claim(root, "camp", "w1", ENV, now=T0 + 1)
    second = c.claim(root, "camp", "w2", ENV, now=T0 + 2)

    assert first["lease"]["unit_key"] == "d1--A--s1"
    assert again["lease"]["lease_id"] == first["lease"]["lease_id"]
    assert second["lease"]["unit_key"] == "d2--A--s1"  # d1--B--s1 belongs to w1's block
    assert first["run"]["runner"] == "synthetic" and "units" not in first["plan_header"]


def test_a_worker_finishes_its_blocks_before_taking_a_new_one(tmp_path: Path) -> None:
    output = tmp_path / "out"
    units = [  # plan order puts every seed of arm A first, as pilot plans do
        {"key": f"d1--{arm}--s{seed}", "dataset_id": "d1", "arm": arm, "seed": seed,
         "jobs": {"fold0": {"status": "pending"}}}
        for arm in ("A", "B") for seed in (1, 2)
    ]
    output.mkdir()
    (output / "plan_state.json").write_text(json.dumps({"config_sha256": "cfg", "datasets": [], "units": units}))
    root = tmp_path / "coord"
    c.register(root, "camp", plan_path=output / "plan_state.json", output_dir=output, files_root=tmp_path,
               worker_files=[], pool=["w1", "w2"], environment_id=ENV, coordinator_host="w1",
               run={"runner": "synthetic", "config": "x"}, now=T0)
    first = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]
    _return(root, first["lease_id"], "d1--A--s1", "fold0", {"a.json": b"1"}, tmp_path)
    c.end_lease(root, "camp", "w1", first["lease_id"], "closed", now=T0 + 20)

    second = c.claim(root, "camp", "w1", ENV, now=T0 + 30)["lease"]

    assert second["unit_key"] == "d1--B--s1"  # not d1--A--s2, which would take a second block
    assert c.claim(root, "camp", "w2", ENV, now=T0 + 40)["lease"]["unit_key"] == "d1--A--s2"


def test_pool_environment_and_pause_are_enforced(camp: dict[str, Path]) -> None:
    root = camp["root"]
    with pytest.raises(c.ProtocolError, match="pool"):
        c.claim(root, "camp", "w9", ENV, now=T0)
    with pytest.raises(c.ProtocolError, match="pins"):
        c.claim(root, "camp", "w1", "other-env", now=T0)
    c.set_status(root, "camp", "paused")
    assert c.claim(root, "camp", "w1", ENV, now=T0)["lease"] is None


def test_an_idle_block_without_results_moves_and_one_with_results_never_does(camp: dict[str, Path]) -> None:
    root, tmp = camp["root"], camp["tmp"]
    lease = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]["lease_id"]
    _return(root, lease, "d1--A--s1", "fold0", {"units/d1--A--s1/fold0/r.json": b"1"}, tmp)
    # w1 vanishes; long after its lease died, w2 finishes its own block and then gets nothing.
    now = T0 + 100 * 3600
    for unit in ("d2--A--s1", "d2--B--s1"):
        grant = c.claim(root, "camp", "w2", ENV, now=now)["lease"]
        assert grant["unit_key"] == unit
        for job in ("fold0", "fold1"):
            now += 10
            _return(root, grant["lease_id"], unit, job, {f"units/{unit}/{job}/r.json": b"1"}, tmp,
                    worker="w2", now=now)
        c.end_lease(root, "camp", "w2", grant["lease_id"], "closed", now=now)

    assert c.claim(root, "camp", "w2", ENV, now=now + 1)["lease"] is None
    assert c.status(root, "camp", now=now)["blocks"]["d1|s1"]["worker"] == "w1"
    assert c.claim(root, "camp", "w1", ENV, now=now + 2)["lease"]["unit_key"] == "d1--A--s1"


def test_an_idle_unstarted_block_is_reassigned_after_the_release_window(camp: dict[str, Path]) -> None:
    root = camp["root"]
    c.claim(root, "camp", "w1", ENV, now=T0)  # d1 block, never returned, lease expires at T0+600

    # Lease dead but the block idle for less than the window: w2 must leave d1 alone.
    early = c.claim(root, "camp", "w2", ENV, now=T0 + 700)["lease"]
    assert early["unit_key"] == "d2--A--s1"
    c.end_lease(root, "camp", "w2", early["lease_id"], "released", now=T0 + 710)
    assert c.status(root, "camp", now=T0 + 710)["blocks"]["d1|s1"]["worker"] == "w1"

    # After the window, a worker that holds no other started block takes d1 over.
    c.set_status(root, "camp", "open")
    late = T0 + 2 * 3600
    grant = c.claim(root, "camp", "w2", ENV, now=late)["lease"]
    assert grant["unit_key"] == "d2--A--s1"  # its own block first
    c.end_lease(root, "camp", "w2", grant["lease_id"], "released", now=late + 1)
    blocks = c.status(root, "camp", now=late)["blocks"]
    blocks["d2|s1"]["worker"] = "w9"  # hand d2 away so w2 holds no block
    write_json_atomic(root / "campaigns/camp/blocks.json", blocks)
    grant = c.claim(root, "camp", "w2", ENV, now=late + 2)["lease"]
    assert grant["unit_key"] == "d1--A--s1"
    assert c.status(root, "camp", now=late + 2)["blocks"]["d1|s1"]["worker"] == "w2"


def test_return_merges_files_and_records_host_and_lease(camp: dict[str, Path]) -> None:
    root, tmp, output = camp["root"], camp["tmp"], camp["output"]
    lease = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]["lease_id"]
    reply = _return(root, lease, "d1--A--s1", "fold0", {"units/d1--A--s1/fold0/r.json": b"x"}, tmp)
    again = _return(root, lease, "d1--A--s1", "fold0", {"units/d1--A--s1/fold0/r.json": b"x"}, tmp)

    job = json.loads((output / "plan_state.json").read_text())["units"][0]["jobs"]["fold0"]
    assert reply["status"] == "accepted" and again["status"] == "already_accepted"
    assert (output / "units/d1--A--s1/fold0/r.json").read_bytes() == b"x"
    assert job["host"] == "w1" and job["lease_id"] == lease and job["environment_id"] == ENV
    assert job["best_epoch"] == 3


@pytest.mark.parametrize("case", ["hash", "traversal", "contract", "dead", "other_worker"])
def test_bad_returns_are_refused_without_changing_the_plan(camp: dict[str, Path], case: str) -> None:
    root, tmp, output = camp["root"], camp["tmp"], camp["output"]
    lease = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]["lease_id"]
    before = (output / "plan_state.json").read_text()
    kwargs: dict = {}
    files = {"units/d1--A--s1/fold0/r.json": b"x"}
    if case == "hash":
        kwargs["manifest_files"] = {"units/d1--A--s1/fold0/r.json": "0" * 64}
    elif case == "traversal":
        kwargs["manifest_files"] = {"../escape.json": "0" * 64}
    elif case == "contract":
        kwargs["config"] = "another"
    elif case == "dead":
        kwargs["now"] = T0 + 10_000
    else:
        kwargs["worker"] = "w2"
    with pytest.raises((c.ProtocolError, FileNotFoundError)):
        _return(root, lease, "d1--A--s1", "fold0", files, tmp, **kwargs)
    assert (output / "plan_state.json").read_text() == before
    assert not (tmp / "escape.json").exists()


def test_a_unit_cannot_overwrite_another_units_file(camp: dict[str, Path]) -> None:
    root, tmp = camp["root"], camp["tmp"]
    lease = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]["lease_id"]
    _return(root, lease, "d1--A--s1", "fold0", {"shared.json": b"a"}, tmp)
    _return(root, lease, "d1--A--s1", "fold1", {"shared.json": b"b"}, tmp, now=T0 + 20)  # same unit: allowed
    c.end_lease(root, "camp", "w1", lease, "closed", now=T0 + 30)
    other = c.claim(root, "camp", "w1", ENV, now=T0 + 40)["lease"]
    assert other["unit_key"] == "d1--B--s1"
    with pytest.raises(c.ProtocolError, match="another unit"):
        _return(root, other["lease_id"], "d1--B--s1", "fold0", {"shared.json": b"c"}, tmp, now=T0 + 50)


def test_close_needs_every_job_and_release_hands_the_unit_back(camp: dict[str, Path]) -> None:
    root = camp["root"]
    lease = c.claim(root, "camp", "w1", ENV, now=T0)["lease"]["lease_id"]
    with pytest.raises(c.ProtocolError, match="pending"):
        c.end_lease(root, "camp", "w1", lease, "closed", now=T0 + 1)
    c.end_lease(root, "camp", "w1", lease, "released", now=T0 + 2)
    assert c.claim(root, "camp", "w1", ENV, now=T0 + 3)["lease"]["unit_key"] == "d1--A--s1"


def test_register_gives_blocks_with_earlier_results_to_the_coordinator(tmp_path: Path) -> None:
    plan_path = tmp_path / "out/plan_state.json"
    _plan(plan_path)
    plan = json.loads(plan_path.read_text())
    plan["units"][2]["jobs"]["fold0"] = {"status": "completed"}  # d2--A--s1, run before sharing
    plan_path.write_text(json.dumps(plan))
    c.register(tmp_path / "coord", "camp", plan_path=plan_path, output_dir=plan_path.parent, files_root=tmp_path,
               worker_files=[], pool=["bioserver03", "w2"], environment_id=ENV, coordinator_host="bioserver03",
               run={"runner": "synthetic", "config": "x"}, now=T0)

    assert c.status(tmp_path / "coord", "camp", now=T0)["blocks"] == {
        "d2|s1": {"worker": "bioserver03", "assigned_at": "1970-01-12T13:46:40Z", "last_activity": T0}
    }


def test_a_rerun_returns_the_unchanged_files_left_in_its_job_folder() -> None:
    # The interrupted attempt wrote best.pt; the resumed rerun did not improve on it (R-391).
    before = {"u/fold-4/best.pt": [1, 1, "a"], "u/fold-4/state.json": [1, 1, "b"], "u/fold-3/best.pt": [1, 1, "c"]}
    after = {**before, "u/fold-4/state.json": [2, 2, "d"], "u/fold-4/result.json": [1, 2, "e"]}

    assert returned_files(before, after) == ["u/fold-4/best.pt", "u/fold-4/result.json", "u/fold-4/state.json"]
def test_masked_plan_leaves_only_the_target_job_pending() -> None:
    unit = {"key": "u", "jobs": {"fold0": {"status": "completed", "best_epoch": 2},
                                 "fold1": {"status": "failed"}, "fold2": {"status": "pending"}}}
    plan = masked_plan({"config_sha256": "cfg"}, unit, "fold1")

    jobs = plan["units"][0]["jobs"]
    assert jobs["fold0"] == {"status": "completed", "best_epoch": 2}
    assert jobs["fold1"]["status"] == "pending"
    assert jobs["fold2"] == {"status": "completed", "masked_by_worker": True}
    assert plan["config_sha256"] == "cfg"


def test_worker_runs_a_whole_campaign_through_the_protocol(camp: dict[str, Path]) -> None:
    root, output, tmp = camp["root"], camp["output"], camp["tmp"]
    args = ["--campaign", "camp", "--environment", ENV, "--coordinator", f"local:{root}",
            "--python", sys.executable, "--poll-seconds", "0.05"]

    assert worker_main([*args, "--name", "w1", "--workdir", str(tmp / "w1")]) == 0

    plan = json.loads((output / "plan_state.json").read_text())
    jobs = [job for unit in plan["units"] for job in unit["jobs"].values()]
    assert all(job["status"] == "completed" and job["host"] == "w1" for job in jobs)
    assert all(not job.get("masked_by_worker") for job in jobs)
    assert (output / "units/d2--B--s1/fold1/result.json").exists()
    assert (tmp / "w1/camp/root/configs/synthetic.json").exists()
    assert c.status(root, "camp")["live_leases"] == []


class _FlakyCoordinator:
    """Fails the first heartbeat, as an ssh blip would, then answers."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def call(self, *args: str, stdin: bytes | None = None) -> dict:
        self.calls.append(args[0])
        if args[0] == "heartbeat" and self.calls.count("heartbeat") == 1:
            raise RuntimeError("coordinator heartbeat failed: connection reset")
        return {"expires_at": 9e12} if args[0] == "heartbeat" else {"status": "accepted"}


def _flaky_worker(tmp_path: Path, expires_at: float):
    import argparse
    import time

    from capsprom.distributed.worker import Worker

    job = tmp_path / "job.sh"  # stands in for `python -m capsprom.distributed.unit ...`
    job.write_text("#!/bin/sh\nmkdir -p units/u && echo done > units/u/result.json && sleep 0.6\n")
    job.chmod(0o755)
    args = argparse.Namespace(coordinator="local:unused", name="w1", workdir=tmp_path, campaign="camp",
                              python=str(job), heartbeat_seconds=0.1, poll_seconds=0.05)  # fmt: skip
    worker = Worker(args)
    worker.coordinator = _FlakyCoordinator()
    worker.out.mkdir(parents=True)
    worker.lease_expires_at = time.time() + expires_at
    return worker


def test_a_failed_heartbeat_is_retried_while_the_lease_has_margin(tmp_path: Path) -> None:
    worker = _flaky_worker(tmp_path, expires_at=3600)
    unit = {"key": "u", "jobs": {"fold0": {"status": "pending"}}}

    entry = worker.run_job("L1", {"config_sha256": "cfg"}, unit, "fold0", {"runner": "synthetic", "config": "c"})

    assert entry == {"status": "pending"} and worker.coordinator.calls.count("heartbeat") >= 2
    assert worker.coordinator.calls[-1] == "return"
    assert "units/u/result.json" in worker.scanned  # the next job's scan starts from this one


def test_a_failed_heartbeat_near_expiry_gives_the_lease_up(tmp_path: Path) -> None:
    from capsprom.distributed.worker import LeaseLost

    worker = _flaky_worker(tmp_path, expires_at=0.05)
    unit = {"key": "u", "jobs": {"fold0": {"status": "pending"}}}

    with pytest.raises(LeaseLost, match="connection reset"):
        worker.run_job("L1", {"config_sha256": "cfg"}, unit, "fold0", {"runner": "synthetic", "config": "c"})
    assert "return" not in worker.coordinator.calls
