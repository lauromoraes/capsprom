"""Worker loop of the lease protocol in specs/distributed_execution.md.

    python -m capsprom.distributed.worker --campaign <id> --name homegpu01 \\
        --environment capsprom-py313-torch2130-cu126 --coordinator ssh:bioserver03 \\
        --workdir ~/capsprom_worker

The worker fetches the campaign snapshot once, then claims units until none is left for
it. Each job runs in its own process (`capsprom.distributed.unit`); while it runs the worker
renews the lease, and when it ends the worker returns the files of the job's folders, the job's plan entry,
and a copy of the lease's MLflow store. Touching `<workdir>/DRAIN` stops the loop between
jobs and hands the unit back.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shlex
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from typing import Any

from ..state import write_json_atomic

EXCLUDED = ("plan_state.json", "mlflow.db", "mlflow.db-journal", "mlflow.db-wal", "mlflow.db-shm")


class LeaseLost(Exception):
    """The coordinator no longer holds the lease for this worker."""


class Coordinator:
    """`ssh:<alias>` goes through the SSH gate; `local:<root>` runs on the coordinator itself."""

    def __init__(self, address: str, worker: str) -> None:
        kind, _, target = address.partition(":")
        if kind == "ssh":
            self.prefix = ["ssh", "-o", "BatchMode=yes", target]
            self.ssh = True
        elif kind == "local":
            self.prefix = [sys.executable, "-m", "capsprom.distributed.coordinator", "--root", target,
                           "--worker", worker]
            self.ssh = False
        else:
            raise ValueError(f"unknown coordinator address {address!r}")

    def command(self, *args: str) -> list[str]:
        return [*self.prefix, " ".join(args)] if self.ssh else [*self.prefix, *args]

    def call(self, *args: str, stdin: bytes | None = None) -> dict[str, Any]:
        result = subprocess.run(self.command(*args), input=stdin, capture_output=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"coordinator {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
        return json.loads(result.stdout)

    def stream(self, *args: str) -> subprocess.Popen[bytes]:
        return subprocess.Popen(self.command(*args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_snapshot(coordinator: Coordinator, campaign: str, root: Path) -> dict[str, Any]:
    marker = root / ".snapshot.json"
    if marker.exists():
        return json.loads(marker.read_text(encoding="utf-8"))
    staging = Path(tempfile.mkdtemp(prefix=".snapshot.", dir=root.parent))
    process = coordinator.stream("snapshot", campaign)
    assert process.stdout is not None
    with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
        archive.extractall(staging, filter="data")
    if process.wait() != 0:
        raise RuntimeError(f"snapshot failed: {process.stderr.read().decode(errors='replace') if process.stderr else ''}")
    manifest = json.loads((staging / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["files"].items():
        if _sha256(staging / "files" / name) != digest:
            raise RuntimeError(f"snapshot hash mismatch for {name}")
    root.parent.mkdir(parents=True, exist_ok=True)
    os.replace(staging / "files", root)
    write_json_atomic(marker, manifest)
    return manifest


def scan(out: Path, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """Map every returnable file to (size, mtime_ns, sha256); unchanged files are not rehashed."""

    previous = previous or {}
    state: dict[str, Any] = {}
    for path in out.rglob("*"):
        if not path.is_file():
            continue
        name = path.relative_to(out).as_posix()
        if name in EXCLUDED or path.name.startswith(".plan_state.json"):
            continue
        stat = path.stat()
        old = previous.get(name)
        same = old and old[0] == stat.st_size and old[1] == stat.st_mtime_ns
        state[name] = old if same else [stat.st_size, stat.st_mtime_ns, _sha256(path)]
    return state


def masked_plan(header: dict[str, Any], unit: dict[str, Any], target: str) -> dict[str, Any]:
    jobs: dict[str, Any] = {}
    seen = False
    for name, job in unit["jobs"].items():
        if name == target:
            jobs[name] = {k: v for k, v in job.items() if k != "status"} | {"status": "pending"}
            seen = True
        else:
            jobs[name] = dict(job) if not seen else {"status": "completed", "masked_by_worker": True}
    return {**header, "units": [{**unit, "jobs": jobs}]}


def environment_record(python: str) -> dict[str, Any]:
    probe = ("import json,platform,sys\ntry:\n import torch\n gpu=torch.cuda.get_device_name(0) "
             "if torch.cuda.is_available() else None\n t=torch.__version__\nexcept Exception:\n t=gpu=None\n"
             "print(json.dumps({'python':platform.python_version(),'torch':t,'gpu':gpu,'host':platform.node()}))")
    result = subprocess.run([python, "-c", probe], capture_output=True, text=True, check=False)
    return json.loads(result.stdout) if result.returncode == 0 else {}


def returned_files(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Files the job changed, plus every other file in the folders it wrote to.

    A rerun of an interrupted job resumes from the earlier attempt's files and may leave some
    of them unchanged (a best checkpoint not improved on); they belong to the job too (R-391).
    """

    changed = {n for n, v in after.items() if before.get(n) is None or before[n][2] != v[2]}
    folders = {Path(n).parent for n in changed}
    return sorted(n for n in after if n in changed or Path(n).parent in folders)


def build_return(path: Path, manifest: dict[str, Any], out: Path, files: list[str], store: Path | None) -> None:
    with tarfile.open(path, "w") as archive:
        if store is not None:
            archive.add(store, arcname="mlflow/store.db")
        for name in files:
            archive.add(out / name, arcname=f"files/{name}", recursive=False)
        payload = json.dumps(manifest, sort_keys=True).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))


def backup_store(source: Path, destination: Path) -> Path | None:
    if not source.exists():
        return None
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        src.backup(dst)
    return destination


class Worker:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.coordinator = Coordinator(args.coordinator, args.name)
        self.base = args.workdir / args.campaign
        self.root = self.base / "root"
        self.out = self.base / "out"
        self.python = args.python or sys.executable
        self.environment: dict[str, Any] = {}
        self.lease_expires_at = 0.0  # coordinator wall clock, renewed by each heartbeat reply
        self.scanned: dict[str, Any] = {}  # last scan of self.out, so unchanged files are not rehashed

    def log(self, message: str) -> None:
        print(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {message}", flush=True)

    def draining(self) -> bool:
        return (self.args.workdir / "DRAIN").exists()

    def run(self) -> int:
        self.coordinator.call("ping")
        self.base.mkdir(parents=True, exist_ok=True)
        fetch_snapshot(self.coordinator, self.args.campaign, self.root)
        self.out.mkdir(exist_ok=True)
        self.environment = environment_record(self.python)
        while not self.draining():
            grant = self.coordinator.call("claim", self.args.campaign, self.args.environment)
            if grant.get("lease") is None:
                self.log(f"no unit to claim: {grant.get('reason')}")
                return 0
            try:
                self.run_lease(grant)
            except LeaseLost as error:
                self.log(f"lease lost: {error}")
        self.log("drain requested; stopped")
        return 0

    def start_store(self, lease_id: str) -> None:
        """One MLflow store per lease: an earlier lease's store moves aside before the next one starts."""

        state_path = self.base / "worker_state.json"
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        store = self.out / "mlflow.db"
        if state.get("lease_id") != lease_id and store.exists():
            archive = self.base / "mlflow_archive" / f"{state.get('lease_id', 'unknown')}.db"
            archive.parent.mkdir(exist_ok=True)
            os.replace(store, archive)
        write_json_atomic(state_path, {"lease_id": lease_id})

    def run_lease(self, grant: dict[str, Any]) -> None:
        lease, unit, header, run = grant["lease"], grant["unit"], grant["plan_header"], grant["run"]
        lease_id = lease["lease_id"]
        self.lease_expires_at = float(lease["expires_at"])
        self.start_store(lease_id)
        self.log(f"lease {lease_id} unit {unit['key']}")
        for name in list(unit["jobs"]):
            if unit["jobs"][name].get("status") == "completed":
                continue
            if self.draining():
                self.coordinator.call("release", self.args.campaign, lease_id)
                return
            entry = self.run_job(lease_id, header, unit, name, run)
            unit["jobs"][name] = entry
        self.coordinator.call("close", self.args.campaign, lease_id)
        self.log(f"lease {lease_id} closed")

    def run_job(self, lease_id: str, header: dict[str, Any], unit: dict[str, Any], name: str,
                run: dict[str, Any]) -> dict[str, Any]:
        plan_path = self.out / "plan_state.json"
        write_json_atomic(plan_path, masked_plan(header, unit, name))
        before = scan(self.out, self.scanned)
        command = [self.python, "-m", "capsprom.distributed.unit", "--runner", run["runner"],
                   "--config", str(self.root / run["config"]), "--root", str(self.root),
                   "--output-dir", str(self.out), "--key", unit["key"]]
        if run.get("release"):
            command += ["--release", str(self.root / run["release"])]
        if run.get("device"):
            command += ["--device", run["device"]]
        env = dict(os.environ)
        if (self.root / "src").is_dir():
            env["PYTHONPATH"] = str(self.root / "src")
        log_path = self.base / "logs" / f"{lease_id}-{name}.log"
        log_path.parent.mkdir(exist_ok=True)
        self.log(f"job {unit['key']} {name}: {shlex.join(command)}")
        with log_path.open("ab") as log:
            process = subprocess.Popen(command, cwd=self.out, env=env, stdout=log, stderr=subprocess.STDOUT)
            last_beat = time.monotonic()
            while process.poll() is None:
                time.sleep(self.args.poll_seconds)
                if time.monotonic() - last_beat >= self.args.heartbeat_seconds:
                    try:
                        reply = self.coordinator.call("heartbeat", self.args.campaign, lease_id)
                    except RuntimeError as error:
                        # A transient failure (an ssh blip) is retried at each poll while the lease
                        # keeps a heartbeat interval of margin; past that the lease is given up.
                        if time.time() < self.lease_expires_at - self.args.heartbeat_seconds:
                            self.log(f"heartbeat failed, retrying: {error}")
                            continue
                        process.terminate()
                        process.wait()
                        raise LeaseLost(str(error)) from error
                    self.lease_expires_at = float(reply.get("expires_at", self.lease_expires_at))
                    last_beat = time.monotonic()
        if process.returncode != 0:
            raise SystemExit(f"job {unit['key']} {name} failed with exit code {process.returncode}; see {log_path}")
        entry = json.loads(plan_path.read_text(encoding="utf-8"))["units"][0]["jobs"][name]
        after = self.scanned = scan(self.out, before)
        changed = returned_files(before, after)
        with tempfile.TemporaryDirectory(dir=self.base) as temporary:
            store = backup_store(self.out / "mlflow.db", Path(temporary) / "store.db")
            manifest = {
                "lease_id": lease_id, "unit_key": unit["key"], "job": name, "job_entry": entry,
                "config_sha256": header.get("config_sha256"), "files": {n: after[n][2] for n in changed},
                "mlflow_sha256": _sha256(store) if store else None, "environment": self.environment,
            }
            bundle = Path(temporary) / "return.tar"
            build_return(bundle, manifest, self.out, changed, store)
            try:
                reply = self.coordinator.call("return", self.args.campaign, lease_id, name, stdin=bundle.read_bytes())
            except RuntimeError as error:
                raise LeaseLost(str(error)) from error
        self.log(f"job {unit['key']} {name}: {reply['status']} ({len(changed)} files)")
        return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--name", required=True, help="worker name, as in the campaign pool")
    parser.add_argument("--environment", required=True)
    parser.add_argument("--coordinator", required=True, help="ssh:<alias> or local:<coordinator root>")
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--python", help="interpreter for the jobs (default: this one)")
    parser.add_argument("--heartbeat-seconds", type=float, default=300.0)
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    return Worker(parser.parse_args(argv)).run()


if __name__ == "__main__":
    raise SystemExit(main())
