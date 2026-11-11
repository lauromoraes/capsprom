"""E12 audit of the iPro-MP datasets (configs/ipro_mp_external_resource_audit_v1.yaml).

For the test partition of each grouped-build-v6 dataset, counts the records with a
neighbour in each external training resource of a released baseline:
- the released iPro-MP training split (the data behind its released weights): the
  record itself, an exact identity on either strand, and an MMseqs2 neighbour, each
  in the same collection and in any collection;
- the GUE promoter sets (DNABERT-2 and EDEN fine-tuning), read from the pinned
  archive.
Neighbours follow R-032: identity >= 0.80, coverage >= 0.80 of both 81-nt sequences
for iPro-MP, of the query for GUE (300- and 70-nt windows), both strands. Record
IDs reach MMseqs2 as positional aliases (R-142). Test records are read for identity
only; counts per dataset and label are written, never IDs or sequences. Reads no
model output.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import hashlib
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic

COLUMNS = "query,target,fident,alnlen,qstart,qend,tstart,tend,qlen,tlen"
_COMPLEMENT = str.maketrans("ACGT", "TGCA")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/ipro_mp_external_resource_audit_v1.yaml"))
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=None)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["audit_enabled"]:
        raise SystemExit("audit_enabled is false in the audit config")
    for pin in config["pins"]:
        _pin(pin["path"], pin["sha256"])
    if sha256_file(args.mmseqs) != config["search"]["mmseqs2_binary_sha256"]:
        raise SystemExit("MMseqs2 binary differs from the pinned binary")
    started = _now()
    out = Path(config["audit"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    build = yaml.safe_load(Path(config["build_config"]).read_text(encoding="utf-8"))
    root = Path(build["output_root"])

    test: list[dict] = []  # query records: dataset, collection, label, sequence, released split
    released_train: list[tuple[str, str]] = []  # (collection, sequence)
    for dataset in build["datasets"]:
        collection = dataset["collection_id"]
        manifest = json.loads((root / dataset["dataset_id"] / "build_manifest.json").read_text(encoding="utf-8"))
        records = root / dataset["dataset_id"] / "records.csv"
        _pin(records, manifest["outputs"]["records.csv"])
        with records.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["partition"] == "test":
                    test.append({"dataset": dataset["dataset_id"], "collection": collection, "label": int(row["label"]),
                                 "sequence": row["sequence"], "source_split": row["source_split"]})
        _pin(dataset["canonical_table"]["path"], dataset["canonical_table"]["sha256"])
        with gzip.open(dataset["canonical_table"]["path"], "rt", encoding="utf-8", newline="") as handle:
            released_train += [(collection, row["sequence"].strip().upper()) for row in csv.DictReader(handle)
                               if row["source_split"] == "train" and row["strict_dna"] == "true"]

    gue = []
    with zipfile.ZipFile(config["resources"]["gue"]["archive"]) as archive:
        for member in config["resources"]["gue"]["members"]:
            with archive.open(member) as handle:
                gue += [row["sequence"].strip().upper() for row in csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8"))]

    search = config["search"]
    work = out / "mmseqs"
    queries = [r["sequence"] for r in test]
    ipro_hits, ipro_info = _neighbours(args.mmseqs, queries, [s for _, s in released_train], work / "ipro_mp", search, both=True, threads=args.threads)
    gue_hits, gue_info = _neighbours(args.mmseqs, queries, gue, work / "gue", search, both=False, threads=args.threads)

    exact_any: set[str] = set()
    exact_by_collection: dict[str, set[str]] = collections.defaultdict(set)
    for collection, sequence in released_train:
        key = min(sequence, sequence.translate(_COMPLEMENT)[::-1])
        exact_any.add(key)
        exact_by_collection[collection].add(key)

    per = collections.defaultdict(lambda: collections.Counter())
    for index, record in enumerate(test):
        key = min(record["sequence"], record["sequence"].translate(_COMPLEMENT)[::-1])
        same = {t for t in ipro_hits.get(index, ()) if released_train[t][0] == record["collection"]}
        flags = {
            "records": True,
            "is_released_train_record": record["source_split"] == "train",
            "exact_released_train_same_collection": key in exact_by_collection[record["collection"]],
            "exact_released_train_any_collection": key in exact_any,
            "neighbour_released_train_same_collection": bool(same) or key in exact_by_collection[record["collection"]],
            "neighbour_released_train_any_collection": bool(ipro_hits.get(index)) or key in exact_any,
            "neighbour_gue": bool(gue_hits.get(index)),
        }
        for name, value in flags.items():
            per[record["dataset"]][f"{name}|{record['label']}"] += int(value)

    results = {
        "test_records": len(test),
        "released_train_records": len(released_train),
        "gue_records": len(gue),
        "search": {"ipro_mp": ipro_info, "gue": gue_info},
        "datasets": {d: dict(sorted(c.items())) for d, c in per.items()},
    }
    write_json_atomic(out / "results.json", results)
    write_json_atomic(out / "audit_manifest.json", {
        "config": str(args.config), "config_sha256": sha256_file(args.config),
        "started_utc": started, "finished_utc": _now(), **_code_identity(),
        "results_sha256": sha256_file(out / "results.json"),
    })
    print(json.dumps({k: results[k] for k in ("test_records", "released_train_records", "gue_records")}))


def _neighbours(binary: Path, queries: list[str], targets: list[str], work: Path, search: dict, *, both: bool, threads: int | None):
    """Query index -> set of target indices passing the thresholds; fails if a query reaches max_seqs."""

    work.mkdir(parents=True, exist_ok=True)
    for name, sequences, prefix in (("query.fasta", queries, "q"), ("target.fasta", targets, "t")):
        with (work / name).open("w", encoding="ascii", newline="\n") as handle:
            handle.writelines(f">{prefix}{i}\n{s}\n" for i, s in enumerate(sequences))
    hits = work / "hits.m8"
    command = [
        str(binary), "easy-search", str(work / "query.fasta"), str(work / "target.fasta"), str(hits), str(work / "tmp"),
        "--search-type", "3", "--strand", "2", "--min-seq-id", str(search["min_seq_id"]), "-c", str(search["coverage"]),
        "--cov-mode", "0" if both else "2", "-k", str(search["kmer_size"]), "-e", str(search["e_value"]),
        "--max-seqs", str(search["max_seqs"]), "--format-output", COLUMNS,
    ] + (["--threads", str(threads)] if threads else [])
    subprocess.run(command, check=True, capture_output=True, text=True)
    shutil.rmtree(work / "tmp", ignore_errors=True)
    found: dict[int, set[int]] = collections.defaultdict(set)
    per_query = collections.Counter()
    for line in hits.read_text(encoding="ascii").splitlines():
        q, t, fident, _alnlen, qs, qe, ts, te, ql, tl = line.split("\t")
        per_query[q] += 1
        qcov = (abs(int(qe) - int(qs)) + 1) / int(ql)
        tcov = (abs(int(te) - int(ts)) + 1) / int(tl)
        if float(fident) >= search["min_seq_id"] and (min(qcov, tcov) if both else qcov) >= search["coverage"]:
            found[int(q[1:])].add(int(t[1:]))
    largest = max(per_query.values(), default=0)
    if largest >= search["max_seqs"]:
        raise RuntimeError(f"{sum(c >= search['max_seqs'] for c in per_query.values())} queries reached max_seqs")
    info = {"command_line": " ".join(command), "hits_sha256": hashlib.sha256(hits.read_bytes()).hexdigest(),
            "max_hits_per_query": largest, "queries_with_neighbour": len(found)}
    return found, info


def _pin(path, expected: str) -> None:
    if sha256_file(Path(path)) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _code_identity() -> dict:
    inside = _git("rev-parse", "--is-inside-work-tree") == "true"
    return {
        "code_commit": _git("rev-parse", "HEAD") if inside else None,
        "code_clean": _git("status", "--porcelain") == "" if inside else None,
        "code_sha256": {"scripts/audit_ipro_mp_external_resources.py": sha256_file(Path("scripts/audit_ipro_mp_external_resources.py"))},
    }


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()
    except FileNotFoundError:
        return ""


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
