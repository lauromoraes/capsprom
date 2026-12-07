"""Gate 2 of negative-control protocol v2: static control capacity of the 36 datasets.

Config: ``configs/recon_capacity_inventory_v1.yaml``. Per-dataset inputs come from the
E9 v4 audit config. Reads canonical tables (record class, length, strict DNA), mapping
loci, pinned assemblies, and the E9 v4 TSS maps (RegulonDB only on this machine).
Reads no build, partition, or model output, and generates no control. One JSON per
dataset is written atomically, so a stopped run resumes.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import yaml
from audit_tss_verification import _genome, _load_map, _map, _pin, _rows  # same directory

from capsprom.data.loading import sha256_file
from capsprom.data.recon_capacity import classify_positives, dataset_capacity
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/recon_capacity_inventory_v1.yaml"))
    parser.add_argument("--collection", action="append", help="restrict to these collections")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"].get("inventory_enabled") or config["execution_gates"].get("control_generation_enabled"):
        raise SystemExit("inventory gate closed, or control generation wrongly open")
    source = config["sources"]
    _pin(source["e9_config"], source["e9_config_sha256"])
    e9 = yaml.safe_load(Path(source["e9_config"]).read_text(encoding="utf-8"))["e9"]
    rules = config["rules"]
    config_sha = sha256_file(args.config)
    out = Path(config["inventory"]["output_dir"]) / "datasets"
    out.mkdir(parents=True, exist_ok=True)
    datasets = e9["datasets"]

    # Pass 1: anchors and negative intervals of every dataset, keyed by assembly.
    anchors: dict[str, dict] = {}
    by_assembly: dict[str, list[str]] = collections.defaultdict(list)
    for dataset in datasets:
        collection = dataset["collection_id"]
        crop = e9["crops_under_test"][dataset["crop"]]
        positives, negatives = _records(dataset, crop)
        anchors[collection] = {"positives": classify_positives(positives, crop["tss_index"]), "negatives": negatives}
        by_assembly[dataset["genome_fasta_sha256"]].append(collection)

    selected = [d for d in datasets if not args.collection or d["collection_id"] in args.collection]
    for dataset in selected:
        collection = dataset["collection_id"]
        target = out / f"{collection}.json"
        if target.exists() and json.loads(target.read_text(encoding="utf-8")).get("config_sha256") == config_sha:
            print(f"skip {collection}")
            continue
        genome = _genome(dataset)
        siblings = by_assembly[dataset["genome_fasta_sha256"]]
        exclusion = [a for s in siblings for a in anchors[s]["positives"]["exclusion"]]
        blocked = [b for s in siblings for b in anchors[s]["negatives"]]
        map_tss, map_info = [], {}
        for map_id in dataset.get("maps", []):
            tss, info = _load_map(e9, map_id, genome)
            map_tss.extend(tss)
            map_info[map_id] = {"role": info["role"], "tss": len(tss), "kind": _map(e9, map_id)["kind"]}
        own = anchors[collection]["positives"]
        capacity = dataset_capacity(
            genome, own["single"], exclusion + map_tss, blocked,
            rules["exclusion_radius_nt"], rules["maximum_gc_count_difference"],
        )
        write_json_atomic(target, {
            "collection_id": collection,
            "config_sha256": config_sha,
            "assembly_sha256": dataset["genome_fasta_sha256"],
            "same_assembly_datasets": siblings,
            "positives": {k: len(v) for k, v in own.items() if k != "exclusion"},
            "exclusion_anchors": {"positive_loci_same_assembly": len(exclusion), "map_tss": len(map_tss)},
            "blocked_native_negative_intervals": len(blocked),
            "maps": map_info,
            **capacity,
        })
        print(collection, capacity["free_slots_per_positive"], capacity["positives_without_window_within_caliper"])


def _records(dataset: dict, crop: dict, negative_strand: bool = False) -> tuple[list, list]:
    """Positive loci (matching crop length) and native-negative intervals, from mapping loci.

    The exclusion set of protocol v2 section 3.2 blocks a native-negative interval on
    either strand, so the negatives are three-tuples by default; ``negative_strand`` keeps
    the fourth field for callers that measure where the negatives sit, not what they block.
    """

    _pin(dataset["canonical_table"]["path"], dataset["canonical_table"]["sha256"])
    mapping = Path(dataset["mapping"]["output_dir"])
    _pin(mapping / "mapping_manifest.json", dataset["mapping"]["manifest_sha256"])
    shard = json.loads((mapping / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"][dataset["collection_id"]]
    loci_path = mapping / "loci" / f"{dataset['collection_id']}.csv.gz"
    _pin(loci_path, shard["loci_sha256"])
    loci = collections.defaultdict(list)
    for row in _rows(loci_path):
        if row["match_class"] in ("exact", "iupac_compatible"):
            loci[row["record_id"]].append((row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"]))
    positives, negatives = [], []
    for row in _rows(Path(dataset["canonical_table"]["path"])):
        if row["strict_dna"] != "true":
            continue
        if row["source_class"] == crop["source_class"] and int(row["length"]) == crop["record_length"]:
            positives.append((row["record_id"], loci.get(row["record_id"], [])))
        elif row["source_class"].startswith("negative"):
            found = loci.get(row["record_id"], [])
            negatives.extend(found if negative_strand else [(c, s, e) for c, s, e, _ in found])
    return positives, negatives


if __name__ == "__main__":
    main()
