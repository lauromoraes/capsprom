"""E9 v4: verify the TSS index of positives against primary TSS maps.

Config: ``configs/prokaryotic_eligibility_audit_v4.yaml``. ``--maps-only``
parses the declared maps and checks their coordinates against the pinned
assemblies (declared TSS base, contig names) without reading any record.
The full run reads canonical tables (identity and sequence length only) and
mapping loci, and writes one result per dataset atomically, so an interrupted
run resumes where it stopped. Reads no partition, build, or model output.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import io
import json
import subprocess
from pathlib import Path

import yaml

from capsprom.data.ecoli_genomic_pilot import read_regulondb_acquisition, regulondb_union
from capsprom.data.loading import sha256_file
from capsprom.data.tss_maps import (
    STATUSES,
    base_concordance,
    carry_positions,
    classify,
    parse_gff,
    parse_table,
    read_member,
    xls_rows,
    xlsx_rows,
)
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/prokaryotic_eligibility_audit_v4.yaml")
    )
    parser.add_argument(
        "--maps-only", action="store_true", help="parse and check maps; read no record"
    )
    parser.add_argument(
        "--collection", action="append", help="restrict to these collections (repeatable)"
    )
    parser.add_argument(
        "--skip-regulondb",
        action="store_true",
        help="leave datasets with a RegulonDB map for a local run",
    )
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    gates = config["execution_gates"]
    e9 = config["e9"]
    config_sha = sha256_file(args.config)
    out = Path(config["audit"]["output_dir"])
    datasets = [
        d for d in e9["datasets"] if not args.collection or d["collection_id"] in args.collection
    ]
    if args.skip_regulondb:
        datasets = [
            d
            for d in datasets
            if not any(_map(e9, m)["kind"] == "regulondb" for m in d.get("maps", []))
        ]

    if args.maps_only:
        if not gates.get("map_check_enabled"):
            raise SystemExit("map_check_enabled is false in the audit config")
        report = {}
        for dataset in datasets:
            genome = _genome(dataset)
            for map_id in dataset.get("maps", []):
                tss, info = _load_map(e9, map_id, genome)
                on_assembly = collections.Counter(
                    "known_contig" if c in genome else f"unknown:{c}" for c, _, _ in tss
                )
                report[f"{dataset['collection_id']}::{map_id}"] = {
                    **info,
                    "tss": len(tss),
                    "contigs": dict(on_assembly),
                }
        write_json_atomic(out / "map_check.json", {"config_sha256": config_sha, "maps": report})
        print(json.dumps(report, indent=1))
        return

    if not gates.get("audit_enabled"):
        raise SystemExit("audit_enabled is false in the audit config")
    state_dir = out / "datasets"
    state_dir.mkdir(parents=True, exist_ok=True)
    for dataset in datasets:
        collection = dataset["collection_id"]
        target = state_dir / f"{collection}.json"
        if (
            target.exists()
            and json.loads(target.read_text(encoding="utf-8")).get("config_sha256") == config_sha
        ):
            print(f"skip {collection}: done under this config")
            continue
        started = _now()
        genome = _genome(dataset) if dataset.get("maps") else {}
        maps: dict[str, list] = collections.defaultdict(list)
        map_info = {}
        for map_id in dataset.get("maps", []):
            tss, info = _load_map(e9, map_id, genome)
            maps[_map(e9, map_id)["role"]].extend(tss)
            map_info[map_id] = info
        crop = e9["crops_under_test"][dataset["crop"]]
        records = _positives(dataset, crop)
        rows = classify(records, maps, crop["tss_index"], e9["position_tolerance_nt"])
        csv_path = state_dir / f"{collection}.records.csv"
        _write_csv_atomic(csv_path, rows, ["record_id", "status", "offset", "role"])
        counts = collections.Counter(row["status"] for row in rows)
        offsets = collections.Counter(str(row["offset"]) for row in rows if row["offset"] != "")
        extra = {}
        if window := dataset.get("descriptive_offset_window_nt"):
            # Descriptive only: nearest map TSS within a wider window; statuses keep the tolerance.
            wide = classify(records, maps, crop["tss_index"], window)
            extra["descriptive_offsets"] = dict(
                sorted(collections.Counter(int(r["offset"]) for r in wide if r["offset"] != "").items())
            )
            extra["descriptive_offset_window_nt"] = window
        write_json_atomic(
            target,
            {
                **extra,
                "collection_id": collection,
                "config_sha256": config_sha,
                "started_utc": started,
                "finished_utc": _now(),
                "code_commit": _git("rev-parse", "HEAD"),
                "code_clean": _git("status", "--porcelain") == "",
                "positives": len(rows),
                "counts": {status: counts.get(status, 0) for status in STATUSES},
                "offsets": dict(sorted(offsets.items())),
                "maps": map_info,
                "records_csv_sha256": sha256_file(csv_path),
            },
        )
        print(collection, dict(counts))


def _map(e9: dict, map_id: str) -> dict:
    spec = next(m for m in e9["maps"] if m["map_id"] == map_id)
    if "same_as" in spec:
        extra = {k: spec[k] for k in ("role", "study", "carry") if k in spec}
        return {**_map(e9, spec["same_as"]), **extra}
    return spec


def _load_map(
    e9: dict, map_id: str, genome: dict[str, str]
) -> tuple[list[tuple[str, int, str]], dict]:
    spec = _map(e9, map_id)
    info: dict = {"role": spec["role"], "study": spec["study"]}
    if spec["kind"] == "regulondb":
        root = Path(spec["root"])
        _pin(spec["manifest"], spec["manifest_sha256"])
        ht_rows, promoters = read_regulondb_acquisition(root, spec["datasets"])
        contig = spec["contig"]
        reference = genome
        if "carry" in spec:
            reference = _fasta(spec["carry"]["map_genome"], spec["carry"]["map_genome_sha256"])
        union = regulondb_union(ht_rows, promoters, contig, len(reference[contig]))
        info["regulondb_sources"] = union.per_source
        tss = [(contig, pos, strand) for pos, strand in union.positions]
        if "carry" in spec:
            tss, carried = carry_positions(tss, reference, genome, spec["carry"]["flank"])
            info["carry"] = dict(carried)
        return sorted(set(tss)), info
    if spec["kind"] == "ledger":
        _pin(spec["path"], spec["sha256"])
        with open(spec["path"], encoding="utf-8", newline="") as handle:
            tss = sorted(
                {
                    (row["contig"], int(row["tss_zero_based"]), row["strand"])
                    for row in csv.DictReader(handle)
                }
            )
        return tss, info
    _pin(spec["bundle"], spec["bundle_sha256"])
    bundle = Path(spec["bundle"]).read_bytes()
    tss: list[tuple[str, int, str]] = []
    checks = collections.Counter()
    skipped = collections.Counter()
    for table in spec["tables"]:
        # a table acquired on its own (no zip bundle) has no member
        data = read_member(bundle, table["member"]) if "member" in table else bundle
        if spec["kind"] == "gff":
            tss.extend(
                parse_gff(
                    data.decode("utf-8", "replace"), table["feature"], table.get("contig_map", {})
                )
            )
            continue
        name = table.get("member", spec["bundle"])
        sheets = xls_rows(data) if name.lower().endswith(".xls") else xlsx_rows(data)
        rows = sheets[table["sheet"]]
        found, skip = parse_table(rows, table, with_base="base_column" in table)
        skipped.update(skip)
        if "base_column" in table:
            checks.update(base_concordance(found, genome))
        tss.extend(item[:3] for item in found)
    if "carry" in spec:
        source = _fasta(spec["carry"]["map_genome"], spec["carry"]["map_genome_sha256"])
        tss, carried = carry_positions(tss, source, genome, spec["carry"]["flank"])
        info["carry"] = dict(carried)
    info["skipped_rows"] = dict(skipped)
    if checks:
        info["base_check"] = dict(checks)
    return sorted(set(tss)), info


def _positives(dataset: dict, crop: dict) -> list[tuple[str, list[tuple[str, int, int, str]]]]:
    _pin(dataset["canonical_table"]["path"], dataset["canonical_table"]["sha256"])
    mapping = dataset["mapping"]
    _pin(Path(mapping["output_dir"]) / "mapping_manifest.json", mapping["manifest_sha256"])
    shard = json.loads(
        (Path(mapping["output_dir"]) / "mapping_manifest.json").read_text(encoding="utf-8")
    )["shards"][dataset["collection_id"]]
    loci_path = Path(mapping["output_dir"]) / "loci" / f"{dataset['collection_id']}.csv.gz"
    _pin(loci_path, shard["loci_sha256"])
    loci = collections.defaultdict(list)
    for row in _rows(loci_path):
        if row["match_class"] in ("exact", "iupac_compatible"):
            loci[row["record_id"]].append(
                (row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"])
            )
    return [
        (row["record_id"], loci.get(row["record_id"], []))
        for row in _rows(Path(dataset["canonical_table"]["path"]))
        if row["source_class"] == crop["source_class"]
        and int(row["length"]) == crop["record_length"]
        and row["strict_dna"] == "true"
    ]


def _genome(dataset: dict) -> dict[str, str]:
    return _fasta(dataset["genome_fasta"], dataset["genome_fasta_sha256"])


def _fasta(path, sha256: str) -> dict[str, str]:
    _pin(path, sha256)
    sequences, name, parts = {}, None, []
    with (
        gzip.open(path, "rt")
        if str(path).endswith(".gz")
        else open(path, encoding="utf-8") as handle
    ):
        for line in handle:
            if line.startswith(">"):
                if name:
                    sequences[name] = "".join(parts)
                name, parts = line[1:].split()[0], []
            else:
                parts.append(line.strip())
    if name:
        sequences[name] = "".join(parts)
    return sequences


def _rows(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv_atomic(path: Path, rows: list[dict], fields: list[str]) -> None:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(buffer.getvalue(), encoding="utf-8")
    tmp.replace(path)


def _pin(path, expected: str) -> None:
    if sha256_file(Path(path)) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=False
    ).stdout.strip()


if __name__ == "__main__":
    main()
