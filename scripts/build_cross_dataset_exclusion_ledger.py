"""Ledger step of the cross-dataset neighbour exclusion (contract v3, release configs/*_ledger_release_v1.yaml).

Reads the records of both identities again, checks that they are the records the search ran
on, reads the edge table, and writes the exclusion ledger E(C) and the pretraining pool
pool(C) of each of the 24 primary clusters (``capsprom.data.neighbor_search.build_cluster_ledger``).
It refuses to run while the release gate ``ledger_build_enabled`` is false. It trains nothing
and reads no prediction or test outcome.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import yaml

from capsprom.data.neighbor_search import (
    build_cluster_ledger,
    file_sha256,
    load_contract_records,
    pin_file,
    read_edges,
    records_digest,
)

DEFAULT_RELEASE = Path("configs/cross_dataset_neighbor_exclusion_v3_ledger_release_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    args = parser.parse_args()
    release = yaml.safe_load(args.release.read_text(encoding="utf-8"))
    if release["gates"].get("ledger_build_enabled") is not True:
        raise SystemExit("execution gates closed: ledger_build_enabled")
    pin_file(release["contract"], release["contract_sha256"])
    config = yaml.safe_load(Path(release["contract"]).read_text(encoding="utf-8"))
    if config["gates"].get("search_enabled") is not True:
        raise SystemExit("the contract search was never authorized")
    search = release["search"]
    pin_file(search["state"], search["state_sha256"])
    pin_file(search["edges"], search["edges_sha256"])
    records = load_contract_records(config)
    if records_digest(records) != search["records_sha256"]:
        raise SystemExit("the records differ from the records of the search")
    state = build_cluster_ledger(
        records, read_edges(Path(search["edges"])),
        clusters=config["scope"]["primary_clusters"],
        donors=[d["dataset_id"] for d in config["scope"]["datasets"]],
        out_dir=Path(release["ledger"]["output_dir"]),
        provenance={"release": str(args.release), "release_sha256": file_sha256(args.release),
                    "contract_sha256": release["contract_sha256"], "edges_sha256": search["edges_sha256"],
                    "code_commit": _git("rev-parse", "HEAD") or os.environ.get("CAPSPROM_CODE_COMMIT") or None},
    )
    print(json.dumps({"ledger": state["ledger"],
                      "clusters": {c: {"excluded": v["exclusion"]["excluded_records"], "pool": v["pool"]["records"]}
                                   for c, v in state["clusters"].items()}}, indent=1))


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


if __name__ == "__main__":
    main()
