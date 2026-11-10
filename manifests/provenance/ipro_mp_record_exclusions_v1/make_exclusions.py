"""Declared record exclusions of the iPro-MP collections (R-134, F-173, F-174, F-177).

Lists every mapping-v6 record without an exact locus with its reason. Identity
only: reads the mapping v6 records, the canonical record IDs and sequences, and
the assembly FASTA (for the 80 + 80 nt origin junction of each replicon). No
label is read for a decision and nothing is relabelled.
"""
import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, "src")
from capsprom.data.exact_mapping import read_fasta, reverse_complement  # noqa: E402

CFG = Path("configs/reference_coordinate_mapping_v6.yaml")
BLOCK = "ipro-mp-03-burkholderia-cenocepacia-j2315"
OUT = Path(sys.argv[1])


def gz(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


assert hashlib.sha256(CFG.read_bytes()).hexdigest().startswith("314fc2c0")
cfg = yaml.safe_load(CFG.read_text())
mdir = Path(cfg["mapping"]["output_dir"])
assert hashlib.sha256((mdir / "mapping_manifest.json").read_bytes()).hexdigest().startswith("edd2e074")
rows = []
for e in cfg["collections"]:
    cid = e["collection_id"]
    unmapped = {r["record_id"]: r for r in gz(mdir / "records" / f"{cid}.csv.gz") if r["status"] == "unmapped"}
    if not unmapped:
        continue
    root = Path("data/acquired") / e["acquisition"]
    files = json.loads((root / "acquisition_manifest.json").read_text())["files"]
    fna = next(k for k in files if k.startswith(e["source_id"] + "/") and "_genomic.fna" in k)
    junctions = [s[-80:] + s[:80] for s in read_fasta(root / fna).values()]
    for r in gz(Path(cfg["mapping"]["canonical_root"]) / f"{cid}.csv.gz"):
        if r["record_id"] not in unmapped:
            continue
        seq = r["sequence"].upper()
        if cid == BLOCK:
            reason, evidence = "not_in_declared_assembly", "F-174, F-177"
        elif any(seq in j or reverse_complement(seq) in j for j in junctions):
            reason, evidence = "origin_spanning_window", "F-173, F-177"
        else:
            reason, evidence = "no_exact_locus", "F-173, F-177"
        rows.append({"record_id": r["record_id"], "collection_id": cid, "source_split": r["source_split"],
                     "source_class": r["source_class"], "mapping_status": "unmapped", "reason": reason, "evidence": evidence})
rows.sort(key=lambda x: (x["collection_id"], x["record_id"]))
with OUT.open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
print(len(rows))
