"""Residual test-dependence audit of the cross-dataset neighbour exclusion (contract v3, rule ii, R-182).

Checks the records against the search digest, the edge table and the ledger state against the
release pins, and each pool file against the ledger state. It then writes the test-to-test
neighbour pairs across clusters, the rule (ii) removal lists and counts, and the pool overlap
(``capsprom.data.neighbor_search.residual_dependence_audit``). It refuses to run while the
release gate ``residual_audit_enabled`` is false. It retrains nothing and reads no prediction.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import yaml

from capsprom.data.neighbor_search import (
    file_sha256,
    load_contract_records,
    pin_file,
    read_edges,
    read_pools,
    records_digest,
    residual_dependence_audit,
)

DEFAULT_RELEASE = Path("configs/cross_dataset_neighbor_exclusion_v3_residual_audit_release_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=DEFAULT_RELEASE)
    args = parser.parse_args()
    release = yaml.safe_load(args.release.read_text(encoding="utf-8"))
    if release["gates"].get("residual_audit_enabled") is not True:
        raise SystemExit("execution gates closed: residual_audit_enabled")
    pin_file(release["contract"], release["contract_sha256"])
    config = yaml.safe_load(Path(release["contract"]).read_text(encoding="utf-8"))
    search, ledger = release["search"], release["ledger"]
    pin_file(search["state"], search["state_sha256"])
    pin_file(search["edges"], search["edges_sha256"])
    pin_file(ledger["state"], ledger["state_sha256"])
    ledger_state = json.loads(Path(ledger["state"]).read_text(encoding="utf-8"))
    records = load_contract_records(config)
    if records_digest(records) != search["records_sha256"] or ledger_state["records_sha256"] != search["records_sha256"]:
        raise SystemExit("the records differ from the records of the search and the ledger")
    state = residual_dependence_audit(
        records, read_edges(Path(search["edges"])), read_pools(Path(ledger["dir"]), ledger_state),
        out_dir=Path(release["audit"]["output_dir"]),
        provenance={"release": str(args.release), "release_sha256": file_sha256(args.release),
                    "contract_sha256": release["contract_sha256"], "edges_sha256": search["edges_sha256"],
                    "ledger_state_sha256": ledger["state_sha256"],
                    "code_commit": _git("rev-parse", "HEAD") or os.environ.get("CAPSPROM_CODE_COMMIT") or None},
    )
    print(json.dumps({k: state[k] for k in ("reports", "removed")}, indent=1))


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


if __name__ == "__main__":
    main()
