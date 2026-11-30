"""Coordinator side of the lease protocol in specs/distributed_execution.md.

The coordinator keeps one folder per campaign under its root:

    campaigns/<campaign_id>/campaign.json    registration (owner command `register`)
    campaigns/<campaign_id>/coordinator.lock flock taken by every state change
    campaigns/<campaign_id>/blocks.json      paired block -> worker
    campaigns/<campaign_id>/leases/<id>.json one file per lease
    campaigns/<campaign_id>/file_owners.json returned file -> unit key
    campaigns/<campaign_id>/mlflow/<worker>/<lease_id>.db
    campaigns/<campaign_id>/events.jsonl

The campaign's `plan_state.json` stays where its runner keeps it, and only this module
writes it while the campaign is shared. Workers reach the worker commands through
`scripts/coordinator_ssh_gate.sh`; owner commands run on the coordinator itself.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterator

from ..state import write_json_atomic

WORKER_COMMANDS = ("ping", "claim", "heartbeat", "return", "release", "close", "snapshot")


class ProtocolError(Exception):
    """A request that the coordinator refuses; nothing was changed."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def block_of(unit: dict[str, Any]) -> str:
    """The paired block of a unit: every arm of one (dataset, seed) runs on one host."""

    return f"{unit['dataset_id']}|s{unit['seed']}"


def unit_pending(unit: dict[str, Any]) -> bool:
    return any(job.get("status") != "completed" for job in unit["jobs"].values())


def _read(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


class Campaign:
    def __init__(self, root: Path, campaign_id: str) -> None:
        if not campaign_id.replace("-", "").replace("_", "").replace(".", "").isalnum():
            raise ProtocolError(f"invalid campaign id {campaign_id!r}")
        self.dir = root / "campaigns" / campaign_id
        self.id = campaign_id
        if not (self.dir / "campaign.json").exists():
            raise ProtocolError(f"unknown campaign {campaign_id}")
        self.config = _read(self.dir / "campaign.json")
        self.plan_path = Path(self.config["plan_path"])
        self.output_dir = Path(self.config["output_dir"])

    @contextlib.contextmanager
    def locked(self) -> Iterator[None]:
        with (self.dir / "coordinator.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def plan(self) -> dict[str, Any]:
        return _read(self.plan_path)

    def leases(self) -> list[dict[str, Any]]:
        return [_read(p) for p in sorted((self.dir / "leases").glob("*.json"))]

    def lease(self, lease_id: str) -> dict[str, Any]:
        path = self.dir / "leases" / f"{lease_id}.json"
        if not lease_id.isalnum() or not path.exists():
            raise ProtocolError(f"unknown lease {lease_id}")
        return _read(path)

    def save_lease(self, lease: dict[str, Any]) -> None:
        write_json_atomic(self.dir / "leases" / f"{lease['lease_id']}.json", lease)

    def event(self, kind: str, now: float, **fields: Any) -> None:
        record = {"at": _iso(now), "event": kind, **fields}
        with (self.dir / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")


def _iso(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


def _alive(lease: dict[str, Any], now: float) -> bool:
    return lease["status"] == "active" and lease["expires_at"] > now


def register(root: Path, campaign_id: str, *, plan_path: Path, output_dir: Path, files_root: Path,
             worker_files: list[str], pool: list[str], environment_id: str, coordinator_host: str,
             run: dict[str, Any], lease_ttl_seconds: int = 1800, block_release_hours: float = 12.0,
             now: float | None = None) -> dict[str, Any]:
    """Owner command: share a prepared campaign. Blocks with completed work stay with its host."""

    now = time.time() if now is None else now
    directory = root / "campaigns" / campaign_id
    if (directory / "campaign.json").exists():
        raise ProtocolError(f"campaign {campaign_id} is already registered")
    plan = _read(plan_path)
    if plan is None or "units" not in plan:
        raise ProtocolError(f"{plan_path} is not a unit plan")
    for name in worker_files:
        if not (files_root / name).exists():
            raise ProtocolError(f"worker file {name} is missing under {files_root}")
    blocks: dict[str, Any] = {}
    for unit in plan["units"]:
        for job in unit["jobs"].values():
            if job.get("status") == "completed":
                owner = job.get("host", coordinator_host)
                blocks.setdefault(block_of(unit), {"worker": owner, "assigned_at": _iso(now),
                                                   "last_activity": now})
    config = {
        "campaign_id": campaign_id, "plan_path": str(plan_path), "output_dir": str(output_dir),
        "files_root": str(files_root), "worker_files": list(worker_files), "pool": list(pool),
        "environment_id": environment_id, "coordinator_host": coordinator_host, "run": dict(run),
        "lease_ttl_seconds": int(lease_ttl_seconds), "block_release_hours": float(block_release_hours),
        "status": "open", "registered_at": _iso(now), "plan_sha256_at_registration": sha256_path(plan_path),
    }
    (directory / "leases").mkdir(parents=True)
    write_json_atomic(directory / "blocks.json", blocks)
    write_json_atomic(directory / "file_owners.json", {})
    write_json_atomic(directory / "campaign.json", config)
    return config


def set_status(root: Path, campaign_id: str, status: str) -> dict[str, Any]:
    """Owner command: `open` lets workers claim; `paused` stops new claims."""

    if status not in ("open", "paused"):
        raise ProtocolError("status must be open or paused")
    campaign = Campaign(root, campaign_id)
    with campaign.locked():
        config = {**campaign.config, "status": status}
        write_json_atomic(campaign.dir / "campaign.json", config)
    return config


def claim(root: Path, campaign_id: str, worker: str, environment_id: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    campaign = Campaign(root, campaign_id)
    config = campaign.config
    if worker not in config["pool"]:
        raise ProtocolError(f"{worker} is not in the pool of {campaign_id}")
    if environment_id != config["environment_id"]:
        raise ProtocolError(f"{campaign_id} pins {config['environment_id']}, not {environment_id}")
    with campaign.locked():
        leases = campaign.leases()
        plan = campaign.plan()
        header = {k: v for k, v in plan.items() if k != "units"}
        units = {u["key"]: u for u in plan["units"]}
        for lease in leases:
            if lease["worker"] == worker and _alive(lease, now):
                return _grant(config, lease, units[lease["unit_key"]], header)
        if config["status"] != "open":
            return {"lease": None, "reason": f"campaign is {config['status']}"}
        live = {lease["unit_key"] for lease in leases if _alive(lease, now)}
        blocks = _read(campaign.dir / "blocks.json", {})
        # A worker finishes the blocks it holds before it takes a new one, so blocks are not
        # all taken by whichever worker starts first.
        mine = [u for u in plan["units"] if blocks.get(block_of(u), {}).get("worker") == worker]
        for unit in mine + [u for u in plan["units"] if u not in mine]:
            if not unit_pending(unit) or unit["key"] in live:
                continue
            block = block_of(unit)
            owner = blocks.get(block)
            if owner and owner["worker"] != worker and not _releasable(config, plan, leases, block, owner, now):
                continue
            if not owner or owner["worker"] != worker:
                blocks[block] = {"worker": worker, "assigned_at": _iso(now), "last_activity": now}
                if owner:
                    campaign.event("block_reassigned", now, block=block, previous=owner["worker"], worker=worker)
            blocks[block]["last_activity"] = now
            lease = {
                "lease_id": uuid.uuid4().hex, "campaign_id": campaign_id, "unit_key": unit["key"], "block": block,
                "worker": worker, "environment_id": environment_id, "status": "active", "issued_at": now,
                "expires_at": now + config["lease_ttl_seconds"], "returned": [],
            }
            campaign.save_lease(lease)
            write_json_atomic(campaign.dir / "blocks.json", blocks)
            campaign.event("claim", now, lease_id=lease["lease_id"], unit_key=unit["key"], worker=worker)
            return _grant(config, lease, unit, header)
    return {"lease": None, "reason": "no claimable unit"}


def _releasable(config: dict[str, Any], plan: dict[str, Any], leases: list[dict[str, Any]], block: str,
                owner: dict[str, Any], now: float) -> bool:
    """A block moves only if its host completed none of it and has been idle on it long enough."""

    for unit in plan["units"]:
        if block_of(unit) == block and any(job.get("status") == "completed" for job in unit["jobs"].values()):
            return False
    if any(lease["block"] == block and _alive(lease, now) for lease in leases):
        return False
    return now - owner["last_activity"] >= config["block_release_hours"] * 3600


def _grant(config: dict[str, Any], lease: dict[str, Any], unit: dict[str, Any], header: dict[str, Any]) -> dict[str, Any]:
    return {"lease": {k: lease[k] for k in ("lease_id", "unit_key", "block", "expires_at")},
            "unit": unit, "plan_header": header, "run": config["run"]}


def _active_lease(campaign: Campaign, worker: str, lease_id: str, now: float) -> dict[str, Any]:
    lease = campaign.lease(lease_id)
    if lease["worker"] != worker:
        raise ProtocolError("the lease belongs to another worker")
    if not _alive(lease, now):
        raise ProtocolError("the lease is no longer alive")
    return lease


def heartbeat(root: Path, campaign_id: str, worker: str, lease_id: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    campaign = Campaign(root, campaign_id)
    with campaign.locked():
        lease = _active_lease(campaign, worker, lease_id, now)
        lease["expires_at"] = now + campaign.config["lease_ttl_seconds"]
        campaign.save_lease(lease)
        _touch_block(campaign, lease["block"], now)
    return {"lease_id": lease_id, "expires_at": lease["expires_at"]}


def _touch_block(campaign: Campaign, block: str, now: float) -> None:
    blocks = _read(campaign.dir / "blocks.json", {})
    blocks[block]["last_activity"] = now
    write_json_atomic(campaign.dir / "blocks.json", blocks)


def end_lease(root: Path, campaign_id: str, worker: str, lease_id: str, status: str,
              now: float | None = None) -> dict[str, Any]:
    """`close` after the last job, or `release` to hand the unit back; the block keeps its host."""

    now = time.time() if now is None else now
    campaign = Campaign(root, campaign_id)
    with campaign.locked():
        lease = _active_lease(campaign, worker, lease_id, now)
        unit = next(u for u in campaign.plan()["units"] if u["key"] == lease["unit_key"])
        if status == "closed" and unit_pending(unit):
            raise ProtocolError("the unit still has pending jobs; release the lease instead")
        lease.update({"status": status, "ended_at": now})
        campaign.save_lease(lease)
        campaign.event(status, now, lease_id=lease_id, worker=worker)
    return {"lease_id": lease_id, "status": status}


def _safe_relative(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ProtocolError(f"unsafe path {name!r}")
    return path


def accept_return(root: Path, campaign_id: str, worker: str, lease_id: str, job: str, stream: BinaryIO,
                  now: float | None = None) -> dict[str, Any]:
    """Verify one completed job sent as a tar stream, then merge it into the campaign."""

    now = time.time() if now is None else now
    campaign = Campaign(root, campaign_id)
    inbox = campaign.dir / "inbox" / lease_id
    inbox.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{job}.", dir=inbox))
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            archive.extractall(staging, filter="data")
        manifest = _read(staging / "manifest.json")
        if manifest is None:
            raise ProtocolError("the return has no manifest")
        files = {str(_safe_relative(name)): digest for name, digest in manifest["files"].items()}
        for name, digest in files.items():
            if sha256_path(staging / "files" / name) != digest:
                raise ProtocolError(f"hash mismatch for {name}")
        store = staging / "mlflow" / "store.db"
        if manifest.get("mlflow_sha256") and sha256_path(store) != manifest["mlflow_sha256"]:
            raise ProtocolError("hash mismatch for the MLflow store")
        entry = manifest["job_entry"]
        if manifest["lease_id"] != lease_id or manifest["job"] != job or entry.get("status") != "completed":
            raise ProtocolError("the manifest does not describe a completed job of this lease")
        with campaign.locked():
            lease = _active_lease(campaign, worker, lease_id, now)
            if manifest["unit_key"] != lease["unit_key"]:
                raise ProtocolError("the manifest names another unit")
            plan = campaign.plan()
            unit = next(u for u in plan["units"] if u["key"] == lease["unit_key"])
            if job not in unit["jobs"]:
                raise ProtocolError(f"unknown job {job}")
            if plan.get("config_sha256") != manifest["config_sha256"]:
                raise ProtocolError("the worker ran another contract")
            current = unit["jobs"][job]
            if current.get("status") == "completed":
                if current.get("lease_id") == lease_id and current.get("files_sha256") == _digest(files):
                    return {"job": job, "status": "already_accepted"}
                raise ProtocolError(f"{job} is already completed")
            owners = _read(campaign.dir / "file_owners.json", {})
            for name, digest in files.items():
                target = campaign.output_dir / name
                if target.exists() and sha256_path(target) != digest and owners.get(name) != lease["unit_key"]:
                    raise ProtocolError(f"{name} exists with other content from another unit")
            for name in files:
                target = campaign.output_dir / name
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(f".{target.name}.{lease_id}.tmp")
                shutil.copyfile(staging / "files" / name, temporary)
                os.replace(temporary, target)
                owners[name] = lease["unit_key"]
            write_json_atomic(campaign.dir / "file_owners.json", owners)
            store_path = None
            if manifest.get("mlflow_sha256"):
                store_path = campaign.dir / "mlflow" / worker / f"{lease_id}.db"
                store_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(store, store_path.with_suffix(".tmp"))
                os.replace(store_path.with_suffix(".tmp"), store_path)
            unit["jobs"][job] = {
                **entry, "host": worker, "environment_id": lease["environment_id"], "lease_id": lease_id,
                "mlflow_store": str(store_path) if store_path else None, "files_sha256": _digest(files),
                "worker_environment": manifest.get("environment", {}), "returned_at": _iso(now),
            }
            write_json_atomic(campaign.plan_path, plan)
            lease["returned"].append(job)
            lease["expires_at"] = now + campaign.config["lease_ttl_seconds"]
            campaign.save_lease(lease)
            _touch_block(campaign, lease["block"], now)
            campaign.event("return", now, lease_id=lease_id, job=job, worker=worker, files=len(files))
        return {"job": job, "status": "accepted", "files": len(files)}
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _digest(files: dict[str, str]) -> str:
    return sha256_bytes(json.dumps(files, sort_keys=True).encode())


def write_snapshot(root: Path, campaign_id: str, worker: str, out: BinaryIO) -> None:
    """Stream the campaign's worker files and a manifest of their hashes as a tar."""

    campaign = Campaign(root, campaign_id)
    if worker not in campaign.config["pool"]:
        raise ProtocolError(f"{worker} is not in the pool of {campaign_id}")
    files_root = Path(campaign.config["files_root"])
    paths: list[Path] = []
    for name in campaign.config["worker_files"]:
        path = files_root / _safe_relative(name)
        paths.extend(sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path])
    hashes = {p.relative_to(files_root).as_posix(): sha256_path(p) for p in paths}
    manifest = json.dumps({"campaign_id": campaign_id, "files": hashes}, sort_keys=True).encode()
    with tarfile.open(fileobj=out, mode="w|") as archive:
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
        for path in paths:
            archive.add(path, arcname=f"files/{path.relative_to(files_root).as_posix()}", recursive=False)


def status(root: Path, campaign_id: str, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    campaign = Campaign(root, campaign_id)
    plan = campaign.plan()
    jobs = [job for unit in plan["units"] for job in unit["jobs"].values()]
    by_host: dict[str, int] = {}
    for job in jobs:
        if job.get("status") == "completed":
            host = job.get("host", campaign.config["coordinator_host"])
            by_host[host] = by_host.get(host, 0) + 1
    return {
        "campaign_id": campaign_id, "status": campaign.config["status"], "jobs": len(jobs),
        "completed": sum(by_host.values()), "completed_by_host": by_host,
        "live_leases": [{k: lease[k] for k in ("lease_id", "unit_key", "worker")}
                        for lease in campaign.leases() if _alive(lease, now)],
        "blocks": _read(campaign.dir / "blocks.json", {}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--worker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ping")
    for name in ("claim",):
        p = sub.add_parser(name)
        p.add_argument("campaign")
        p.add_argument("environment")
    for name in ("heartbeat", "release", "close"):
        p = sub.add_parser(name)
        p.add_argument("campaign")
        p.add_argument("lease")
    p = sub.add_parser("return")
    p.add_argument("campaign")
    p.add_argument("lease")
    p.add_argument("job")
    sub.add_parser("snapshot").add_argument("campaign")
    p = sub.add_parser("register")
    p.add_argument("campaign")
    p.add_argument("--spec", type=Path, required=True, help="JSON with the register arguments")
    p = sub.add_parser("set-status")
    p.add_argument("campaign")
    p.add_argument("status")
    sub.add_parser("status").add_argument("campaign")
    args = parser.parse_args(argv)

    if args.command in WORKER_COMMANDS and args.command != "ping" and not args.worker:
        parser.error("worker commands need --worker")
    try:
        if args.command == "ping":
            result: Any = {"coordinator": "ok", "worker": args.worker}
        elif args.command == "claim":
            result = claim(args.root, args.campaign, args.worker, args.environment)
        elif args.command == "heartbeat":
            result = heartbeat(args.root, args.campaign, args.worker, args.lease)
        elif args.command in ("release", "close"):
            status_name = "released" if args.command == "release" else "closed"
            result = end_lease(args.root, args.campaign, args.worker, args.lease, status_name)
        elif args.command == "return":
            result = accept_return(args.root, args.campaign, args.worker, args.lease, args.job, sys.stdin.buffer)
        elif args.command == "snapshot":
            write_snapshot(args.root, args.campaign, args.worker, sys.stdout.buffer)
            return 0
        elif args.command == "register":
            spec = json.loads(args.spec.read_text(encoding="utf-8"))
            for key in ("plan_path", "output_dir", "files_root"):
                spec[key] = Path(spec[key])
            result = register(args.root, args.campaign, **spec)
        elif args.command == "set-status":
            result = set_status(args.root, args.campaign, args.status)
        else:
            result = status(args.root, args.campaign)
    except ProtocolError as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
