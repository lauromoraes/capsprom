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
import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import yaml

from capsprom.data.gpu_hamming import cross_group_hamming_pairs
from capsprom.data.homology_grouping import SearchSettings, run_mmseqs_search
from capsprom.data.neighbor_search import read_identity_records, run_pooled_search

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
    records = load_records(config)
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


def load_records(config: dict) -> list:
    """Both identities of every dataset in scope, in scope order, after the pin checks."""

    inputs = config["inputs"]
    for key in ("eligibility_manifest", "dependency_manifest", "homology_grouping"):
        _pin(inputs[key], inputs[f"{key}_sha256"])
    recon = inputs["recon_builds"]
    _pin(recon["build"], recon["sha256"])
    eligibility = _load(inputs["eligibility_manifest"])
    cluster = {d["dataset_id"]: d["dependency_cluster_id"] for d in _load(inputs["dependency_manifest"])["datasets"]}
    recon_entry = {d["dataset_id"]: d for d in eligibility["datasets"]}
    orig_entry = {}
    for manifest in _supersedes_chain(eligibility):
        for d in manifest.get("datasets", []):
            if "build_manifest_sha256" in d and d.get("identity", "").endswith(".orig-common-v1"):
                orig_entry.setdefault(d["dataset_id"], d)
    orig_root = {}
    for build in inputs["orig_builds"]:
        _pin(build["build"], build["sha256"])
        spec = _load(build["build"])
        for d in spec["datasets"]:
            orig_root[d["dataset_id"]] = Path(spec["output_root"]) / d["dataset_id"]
    recon_root = Path(_load(recon["build"])["build"]["output_root"])
    local_only = config["runner"].get("local_only_recon_records_sha256", {})

    records = []
    for entry in config["scope"]["datasets"]:
        dataset = entry["dataset_id"]
        sources = (("orig-common-v1", orig_root[dataset], orig_entry[dataset]),
                   ("recon", recon_root / recon_entry[dataset]["identity"], recon_entry[dataset]))
        for identity, folder, pinned in sources:
            manifest_path = folder / "build_manifest.json"
            if identity == "recon" and dataset in local_only and not manifest_path.exists():
                expected = local_only[dataset]  # a host holds records.csv only (R-198)
            else:
                _pin(manifest_path, pinned["build_manifest_sha256"])
                expected = json.loads(manifest_path.read_text(encoding="utf-8"))["outputs"]["records.csv"]
                if identity == "recon" and dataset in local_only and expected != local_only[dataset]:
                    raise SystemExit(f"{dataset}: the contract pin differs from its build manifest")
            records += read_identity_records(folder / "records.csv", dataset, identity, cluster[dataset], expected)
    return records


def _supersedes_chain(manifest: dict) -> list[dict]:
    chain, current = [], manifest
    while current:
        chain.append(current)
        path = current["manifest"].get("supersedes")
        if not path or "supersedes_sha256" not in current["manifest"]:
            break  # the early manifests carry no pinned predecessor and no orig-common-v1 build hashes
        _pin(path, current["manifest"]["supersedes_sha256"])
        current = _load(path)
    return chain


def _load(path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _pin(path, expected: str) -> None:
    if _sha(path) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


if __name__ == "__main__":
    main()
