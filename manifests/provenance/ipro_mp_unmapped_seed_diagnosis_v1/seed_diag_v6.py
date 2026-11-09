"""Identity-only seed diagnosis of the mapping-v6 unmapped records (M2, F-175).

For every unmapped record: 32-nt and 16-nt seeds, exact hits on its own assembly
(each contig extended circularly by its first 80 nt) and on the other 22 iPro-MP
assemblies. Counts and placements only; no sequence content statistic, no
partition, build, or model output is read. Writes one JSON summary.
"""
import collections
import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, "src")
from capsprom.data.exact_mapping import read_fasta  # noqa: E402
from capsprom.data.genome_scan import ExactScanner, encode  # noqa: E402
from capsprom.data.seed_diagnosis import classify, seed_offsets  # noqa: E402

CFG = Path("configs/reference_coordinate_mapping_v6.yaml")
OUT = Path(sys.argv[1])


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def gz(p):
    with gzip.open(p, "rt", encoding="utf-8", newline="") as h:
        return list(csv.DictReader(h))


cfg = yaml.safe_load(CFG.read_text())
assert sha(CFG).startswith("314fc2c0"), "mapping config hash"
mdir = Path(cfg["mapping"]["output_dir"])
assert sha(mdir / "mapping_manifest.json").startswith("edd2e074"), "mapping manifest hash"

assemblies, records = {}, []
for e in cfg["collections"]:
    root = Path("data/acquired") / e["acquisition"]
    files = json.loads((root / "acquisition_manifest.json").read_text())["files"]
    fna = next(k for k in files if k.startswith(e["source_id"] + "/") and "_genomic.fna" in k)
    assemblies[e["collection_id"]] = root / fna
    un = {r["record_id"] for r in gz(mdir / "records" / f"{e['collection_id']}.csv.gz") if r["status"] == "unmapped"}
    if un:
        canon = gz(Path(cfg["mapping"]["canonical_root"]) / f"{e['collection_id']}.csv.gz")
        records += [r for r in canon if r["record_id"] in un]
print("unmapped records", len(records), flush=True)

result = {"mapping_config_sha256": sha(CFG), "mapping_manifest_sha256": sha(mdir / "mapping_manifest.json"),
          "script_sha256": sha(__file__), "records": len(records), "k": {}}
for k in (32, 16):
    seeds = {r["record_id"]: {o: r["sequence"].upper()[o:o + k] for o in seed_offsets(len(r["sequence"]), k)} for r in records}
    by_record = {r["record_id"]: r for r in records}
    own_cat = collections.Counter()
    own_support = collections.Counter()
    foreign = collections.Counter()  # (record collection, assembly collection) -> records with >=2 colinear seeds
    foreign_any = collections.Counter()
    best_foreign = {}
    for cid, path in assemblies.items():
        contigs = read_fasta(path)
        scanner = ExactScanner({s for per in seeds.values() for s in per.values() if set(s) <= set("ACGT")}, k=k, max_hits=1000)
        for name, seq in sorted(contigs.items()):
            scanner.scan(name, encode(seq + seq[:80]))
        for rid, per in seeds.items():
            r = by_record[rid]
            hits = {o: scanner.loci(s) if s in scanner.hits else () for o, s in per.items()}
            rep = {o for o, s in per.items() if s in scanner.truncated}
            c = classify(len(r["sequence"]), hits, rep, k=k, tolerance=8)
            key = r["collection_id"]
            group = f"{key}|{r['source_class']}"
            if cid == key:
                own_cat[f"{group}|{c['category']}"] += 1
                own_support[f"{group}|best_cluster_seeds={c['best_cluster_seeds']}"] += 1
            else:
                if c["best_cluster_seeds"] >= 2:
                    foreign[f"{group}|in:{cid}"] += 1
                    prev = best_foreign.get(rid)
                    if prev is None or c["best_cluster_seeds"] > prev[1]:
                        best_foreign[rid] = (cid, c["best_cluster_seeds"])
                elif c["seeds_with_hits"]:
                    foreign_any[f"{group}|in:{cid}"] += 1
        print(k, cid, flush=True)
    result["k"][k] = {"seeds_per_record": len(seed_offsets(81, k)), "own_assembly_category": dict(sorted(own_cat.items())),
                      "own_assembly_best_cluster": dict(sorted(own_support.items())),
                      "other_assembly_colinear_records": dict(sorted(foreign.items())),
                      "other_assembly_single_seed_records": dict(sorted(foreign_any.items())),
                      "records_with_colinear_hit_elsewhere": len(best_foreign)}
OUT.write_text(json.dumps(result, indent=2))
print(json.dumps(result, indent=2))
