"""Pooled search of the cross-dataset neighbour exclusion (configs/cross_dataset_neighbor_exclusion_v3.yaml).

Reads both identities of the 36 datasets: ``orig-common-v1`` from grouped builds v3 and v6,
``recon`` from recon build v3. Each build manifest is checked against its eligibility
manifest entry, and each ``records.csv`` against its build manifest. It then runs the
MMseqs2 search and the GPU Hamming kernel and writes the cross-dataset edge table
(``capsprom.data.neighbor_search``). It is resumable and refuses to run while
``search_enabled`` is false. The ledger, the pools, and the residual audit are later
steps with their own gates.

The two E. coli recon panels may reach a host only after this run is authorized, as
``records.csv`` only (R-198).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import yaml

from capsprom.data.gpu_hamming import cross_group_hamming_pairs
from capsprom.data.homology_grouping import SearchSettings, run_mmseqs_search
from capsprom.data.neighbor_search import file_sha256 as _sha
from capsprom.data.neighbor_search import load_contract_records, run_pooled_search

DEFAULT_CONFIG = Path("configs/cross_dataset_neighbor_exclusion_v3.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--threads", type=int)
    parser.add_argument("--device", help="torch device for the Hamming kernel (default: cuda when available)")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if config["gates"].get("search_enabled") is not True:
        raise SystemExit("execution gates closed: search_enabled")
    records = load_contract_records(config)
    settings = SearchSettings.from_config(config["search"])
    if args.threads:
        settings = dataclasses.replace(settings, threads=args.threads)
    binary_sha = config["tool"]["binary_sha256"]
    if _sha(args.mmseqs) != binary_sha:
        raise SystemExit("MMseqs2 binary differs from the pinned binary")

    def align(grouping, workdir):
        result = run_mmseqs_search(grouping, workdir, args.mmseqs, settings)
        shutil.rmtree(Path(workdir) / "tmp", ignore_errors=True)
        return result

    def hamming(sequences, groups, max_distance, **kw):
        return cross_group_hamming_pairs(sequences, groups, max_distance, device=args.device, **kw)

    window = int(config["scope"]["window_nt"])
    fraction = float(config["edges"]["types"]["hamming"]["max_mismatch_fraction"])
    out = Path(config["runner"]["output_dir"])
    state = run_pooled_search(
        records, out, align=align, hamming=hamming, settings=settings,
        max_distance=math.floor(fraction * window),
        provenance={"config": str(args.config), "config_sha256": _sha(args.config), "records": len(records),
                    # outside a checkout (a host copy) the commit the copy was verified against
                    "code_commit": _git("rev-parse", "HEAD") or os.environ.get("CAPSPROM_CODE_COMMIT") or None},
    )
    print(json.dumps({"records": len(records), **state["edges"]}, indent=1))


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


if __name__ == "__main__":
    main()
