"""Materialize the datasets of a common training contract from grouped-build records.

The contract (for example `configs/prokaryotic_orig_common_training_v1.yaml`) pins each
dataset's `records.csv`. This module checks that pin, maps the records to the pilot
writer's records, and writes one training file, one test file, and one fold manifest per
dataset with `pilot_panels.write_condition`. Test rows are written but never read here.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Mapping

import yaml

from .loading import sha256_file
from .pilot_panels import PanelRecord, write_condition

PARTITIONS = frozenset({"test", "train:0", "train:1", "train:2", "train:3", "train:4"})


def read_build_records(path: Path, expected_sha256: str) -> list[PanelRecord]:
    """Read one grouped-build `records.csv` after checking its pinned hash."""

    if sha256_file(path) != expected_sha256:
        raise ValueError(f"records hash differs from the training contract: {path}")
    records = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["partition"] not in PARTITIONS:
                raise ValueError(f"unknown partition {row['partition']!r} in {path}")
            label = int(row["label"])
            if label not in {0, 1}:
                raise ValueError(f"label must be 0 or 1 in {path}")
            records.append(
                PanelRecord(
                    row["record_id"],
                    row["sequence"].upper(),
                    label,
                    row["group"],
                    row["partition"],
                    row["source_class"],
                )
            )
    return records


def records_path_pattern(data: Mapping[str, Any], entry: Mapping[str, Any]) -> str:
    """Return the records path pattern of one entry: per build (v2 contracts) or shared (v1)."""

    if "build" in entry:
        return data["records_path_patterns"][entry["build"]]
    return data["records_path_pattern"]


def materialized_dataset_id(contract: Mapping[str, Any], entry: Mapping[str, Any]) -> str:
    pattern = contract["data"]["proposed"]["materialized_dataset_id"]
    return pattern.replace("<collection_id>", entry["collection_id"])


def check_materialization_release(
    release_path: Path, contract_sha256: str
) -> str:
    """Return the release hash if it opens materialization of this contract only."""

    release = yaml.safe_load(release_path.read_text(encoding="utf-8"))
    if release["scope"].get("training_contract_sha256") != contract_sha256:
        raise ValueError("materialization release targets a different training contract")
    gates = release["execution_gates"]
    if gates.get("materialization_enabled") is not True:
        raise ValueError("materialization release does not open materialization")
    if any(open_ for name, open_ in gates.items() if name != "materialization_enabled"):
        raise ValueError("materialization release opens another gate")
    return sha256_file(release_path)


def materialize_common_training(
    contract_path: Path, root: Path, *, release_path: Path | None = None
) -> dict[str, Any]:
    """Write every dataset of the contract; existing outputs are never overwritten."""

    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    contract_sha256 = sha256_file(contract_path)
    release_sha256 = None
    if contract["execution_gates"].get("materialization_enabled") is not True:
        if release_path is None:
            raise ValueError("materialization is blocked by the training contract")
        release_sha256 = check_materialization_release(release_path, contract_sha256)
    data = contract["data"]["established"]
    output_root = root / contract["data"]["proposed"]["materialized_root"]
    written = {}
    for entry in data["datasets"]:
        records_path = root / records_path_pattern(data, entry).replace("<dataset_id>", entry["dataset_id"])
        records = read_build_records(records_path, entry["records_sha256"])
        dataset_id = materialized_dataset_id(contract, entry)
        written[dataset_id] = write_condition(records, output_root / dataset_id, dataset_id)
    return {
        "training_contract_sha256": contract_sha256,
        "release_sha256": release_sha256,
        "output_root": str(output_root),
        "datasets": written,
    }
