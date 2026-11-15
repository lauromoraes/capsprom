"""Gate 5 of negative-control protocol v2: build the ``recon-genomic-v3`` panels.

Config: ``configs/recon_genomic_build_v3.yaml`` (v1 and v2 still run with ``--config``). For each dataset it pins every input
(protocol, E9 v4 sources, inventory, the ``orig-common-v1`` build and its loci, homology
grouping v2, the MMseqs2 binary), recomputes the exclusion set of the capacity inventory,
and calls ``capsprom.data.recon_build.build_dataset``. Each dataset's folder is written by
one atomic rename with its manifest inside, so a stopped run resumes at the next dataset.

The two E. coli datasets read the RegulonDB union and run on this machine only (R-198);
``--skip-regulondb`` leaves them out on a remote host. Their ``records.csv`` withholds the
per-record E9 status.
"""

from __future__ import annotations

import argparse
import collections
import csv
import dataclasses
import datetime as dt
import json
import os
import shutil
import subprocess
from pathlib import Path

import yaml
from audit_tss_verification import _genome, _load_map, _pin  # same directory
from inventory_recon_capacity import _records  # same directory

from capsprom.data.homology_grouping import SearchSettings, alignment_edges, run_mmseqs_search
from capsprom.data.loading import sha256_file
from capsprom.data.recon_build import aliased_alignment_edges, build_dataset
from capsprom.data.recon_capacity import classify_positives

LOCAL_ONLY = "local_only_regulondb"
REQUIRED_GATES = ("protocol_approved", "inventory_reviewed", "regulondb_decision_made", "builder_fixture_tested",
                  "entry_point_fixture_tested", "construction_enabled")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/recon_genomic_build_v3.yaml"))
    parser.add_argument("--dataset", action="append", help="restrict to these dataset ids (repeatable)")
    parser.add_argument("--mmseqs", type=Path, required=True, help="MMseqs2 binary pinned by the config")
    parser.add_argument("--threads", type=int)
    parser.add_argument("--skip-regulondb", action="store_true", help="leave the local-only E. coli datasets out")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    check_gates(config)
    config_sha = sha256_file(args.config)
    build, inputs, rules = config["build"], config["inputs"], config["rules"]
    _pin(build["protocol"], build["protocol_sha256"])
    for key in ("per_dataset_sources", "capacity_inventory", "homology_grouping"):
        _pin(inputs[key], inputs[f"{key}_sha256"])
    orig_configs = {entry["sha256"] for entry in inputs["orig_builds"]}
    for entry in inputs["orig_builds"]:
        _pin(entry["build"], entry["sha256"])
    _pin(args.mmseqs, inputs["mmseqs2_binary_sha256"])
    grouping = yaml.safe_load(Path(inputs["homology_grouping"]).read_text(encoding="utf-8"))
    settings = SearchSettings.from_config(grouping["search"])
    if args.threads:
        settings = dataclasses.replace(settings, threads=args.threads)
    e9_config = yaml.safe_load(Path(inputs["per_dataset_sources"]).read_text(encoding="utf-8"))
    e9 = e9_config["e9"]
    e9_by_collection = {d["collection_id"]: d for d in e9["datasets"]}
    e9_out = Path(e9_config["audit"]["output_dir"]) / "datasets"

    anchors, by_assembly = load_anchors(e9)
    orig = {d["dataset_id"]: _orig(d, orig_configs) for d in config["datasets"]}
    forbidden = forbidden_positives(orig)

    root = Path(build["output_root"])
    selected = [d for d in config["datasets"] if not args.dataset or d["dataset_id"] in args.dataset]
    if args.skip_regulondb:
        selected = [d for d in selected if d["host"] != LOCAL_ONLY]
    for entry in selected:
        out_dir = root / entry["recon_identity"]
        manifest_path = out_dir / "build_manifest.json"
        if manifest_path.exists():
            if json.loads(manifest_path.read_text(encoding="utf-8")).get("config_sha256") != config_sha:
                raise SystemExit(f"{out_dir} was built under another config; outputs are immutable")
            print(f"skip {entry['dataset_id']}: done under this config")
            continue
        dataset = e9_by_collection[entry["collection_id"]]
        crop = e9["crops_under_test"][dataset["crop"]]
        genome = _genome(dataset)
        siblings = by_assembly[dataset["genome_fasta_sha256"]]
        exclusion, blocked = exclusion_inputs(e9, dataset, genome, anchors, siblings)
        rows, native_loci, orig_hashes = orig[entry["dataset_id"]]
        e9_status, e9_sha = _e9_status(e9_out, entry["collection_id"], inputs["per_dataset_sources_sha256"])
        mmseqs_runs: list[dict] = []
        work = root / f".mmseqs-{entry['recon_identity']}"

        def align(records, round_number, work=work, runs=mmseqs_runs):
            def search(alias):
                result = run_mmseqs_search(alias, work / f"round-{round_number}", args.mmseqs, settings)
                runs.append({"round": round_number, **{k: result[k] for k in ("version", "command_line", "hits_sha256")}})
                return alignment_edges(Path(result["hits"]), settings)

            edges = aliased_alignment_edges(records, search)
            shutil.rmtree(work / f"round-{round_number}", ignore_errors=True)
            return edges

        started = _now()
        manifest = build_dataset(
            out_dir,
            genome=genome,
            orig_rows=rows,
            loci_of=anchors[entry["collection_id"]]["loci"],
            native_loci=native_loci,
            e9_status=e9_status,
            tss_index=crop["tss_index"],
            exclusion_tss=exclusion,
            blocked=blocked,
            forbidden_sequences=forbidden,
            alignment_fn=align,
            rules={
                "seed": rules["sampling_seed"],
                "radius": rules["exclusion_radius_nt"],
                "max_gc": rules["maximum_gc_count_difference"],
                "max_rounds": rules["max_replacement_rounds"],
                "hamming_fraction": grouping["grouping"]["hamming_edge"]["max_mismatch_fraction"],
                "min_shared": grouping["grouping"]["genomic_overlap_edge"]["minimum_shared_bases"],
                **v2_rules(rules),
            },
            withhold_e9_status=entry["host"] == LOCAL_ONLY,
            provenance={
                "config_sha256": config_sha,
                "protocol_sha256": build["protocol_sha256"],
                "dataset_id": entry["dataset_id"],
                "collection_id": entry["collection_id"],
                "identity": entry["recon_identity"],
                "host_class": entry["host"],
                "assembly_sha256": dataset["genome_fasta_sha256"],
                "same_assembly_datasets": siblings,
                "orig_inputs": orig_hashes,
                "e9_records_sha256": e9_sha,
                "exclusion_anchors": sum(len(v) for v in exclusion.values()),
                "blocked_intervals": sum(len(v) for v in blocked.values()),
                "forbidden_sequences": len(forbidden),
                "mmseqs_binary_sha256": inputs["mmseqs2_binary_sha256"],
                "mmseqs_runs": mmseqs_runs,
                **code_provenance(),
                "started_utc": started,
            },
        )
        shutil.rmtree(work, ignore_errors=True)
        print(entry["dataset_id"], manifest["pairs"], manifest["excluded_by_reason"], manifest["rounds"], flush=True)


def load_anchors(e9: dict) -> tuple[dict, dict[str, list[str]]]:
    """Positive loci, exclusion anchors, and native-negative intervals of every dataset, by assembly (as the inventory)."""

    anchors, by_assembly = {}, collections.defaultdict(list)
    for dataset in e9["datasets"]:
        crop = e9["crops_under_test"][dataset["crop"]]
        positives, negatives = _records(dataset, crop)
        anchors[dataset["collection_id"]] = {
            "loci": dict(positives),
            "exclusion": classify_positives(positives, crop["tss_index"])["exclusion"],
            "negatives": negatives,
        }
        by_assembly[dataset["genome_fasta_sha256"]].append(dataset["collection_id"])
    return anchors, by_assembly


def exclusion_inputs(e9: dict, dataset: dict, genome: dict, anchors: dict, siblings: list[str]) -> tuple[dict, dict]:
    """TSS anchors (positives of same-assembly datasets and E9 v4 maps) and blocked native-negative intervals."""

    exclusion, blocked = collections.defaultdict(list), collections.defaultdict(list)
    for contig, tss, _ in [a for s in siblings for a in anchors[s]["exclusion"]]:
        exclusion[contig].append(tss)
    for map_id in dataset.get("maps", []):
        for contig, tss, _ in _load_map(e9, map_id, genome)[0]:
            exclusion[contig].append(tss)
    for contig, start, end in [b for s in siblings for b in anchors[s]["negatives"]]:
        blocked[contig].append((start, end))
    return dict(exclusion), dict(blocked)


def forbidden_positives(orig: dict) -> list[str]:
    return sorted({r["sequence"].upper() for rows, _, _ in orig.values() for r in rows if r["label"] == "1"})


def v2_rules(rules: dict) -> dict:
    """Replacement options of build config v2 (R-206); absent in v1, which keeps the old rule."""

    if "replacement_side" not in rules:
        return {}
    if not rules["replacement_side"].startswith("one_side_"):
        raise SystemExit(f"unknown replacement_side {rules['replacement_side']}")
    options = {"one_side": True, "family_kmer": int(rules["family_ban_kmer"]),
               "max_replacements": int(rules["max_replacements_per_positive"])}
    scope = rules.get("control_identity_scope", "contig")  # build config v3 (R-209)
    if scope not in ("contig", "dataset"):
        raise SystemExit(f"unknown control_identity_scope {scope}")
    return {**options, "dataset_identity": scope == "dataset"}


def check_gates(config: dict) -> None:
    gates = config["execution_gates"]
    closed = [gate for gate in dict.fromkeys([*REQUIRED_GATES, *gates]) if gates.get(gate) is not True]
    if closed:
        raise SystemExit(f"execution gates closed: {', '.join(closed)}")


def _orig(entry: dict, orig_configs: set[str]) -> tuple[list[dict], dict, dict]:
    """Rows and every-locus table of an ``orig-common-v1`` build, pinned by its manifest."""

    folder = Path(entry["orig_records"]).parent
    manifest = json.loads((folder / "build_manifest.json").read_text(encoding="utf-8"))
    if manifest["config_sha256"] not in orig_configs or manifest["dataset_id"] != entry["dataset_id"]:
        raise SystemExit(f"{folder} is not a pinned orig build of {entry['dataset_id']}")
    for name in ("records.csv", "loci.csv"):
        _pin(folder / name, manifest["outputs"][name])
    with (folder / "records.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    loci = collections.defaultdict(list)
    with (folder / "loci.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            loci[row["record_id"]].append((row["contig"], int(row["start"]), int(row["end"]), row["strand"]))
    hashes = {"build_config_sha256": manifest["config_sha256"], **{n: manifest["outputs"][n] for n in ("records.csv", "loci.csv")}}
    return rows, dict(loci), hashes


def _e9_status(out: Path, collection: str, e9_sha: str) -> tuple[dict[str, str], str]:
    summary = json.loads((out / f"{collection}.json").read_text(encoding="utf-8"))
    if summary["config_sha256"] != e9_sha:
        raise SystemExit(f"E9 v4 result of {collection} is not under the pinned config")
    path = out / f"{collection}.records.csv"
    _pin(path, summary["records_csv_sha256"])
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["record_id"]: row["status"] for row in csv.DictReader(handle)}, summary["records_csv_sha256"]


def _now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def code_provenance() -> dict:
    """Commit and cleanliness from git; outside a checkout (a host copy), the commit the copy was
    verified against comes from ``CAPSPROM_CODE_COMMIT`` and cleanliness is not claimed."""

    commit = _git("rev-parse", "HEAD")
    if commit:
        return {"code_commit": commit, "code_clean": _git("status", "--porcelain") == ""}
    return {"code_commit": os.environ.get("CAPSPROM_CODE_COMMIT", ""), "code_clean": None,
            "code_source": "host copy verified by SHA-256 against the commit"}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


if __name__ == "__main__":
    main()
