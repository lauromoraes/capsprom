"""Build the divergent-TSS exclusion lists of pilot V (configs/modeling_pilot_v_v1.yaml, R-658).

For each pilot dataset: the TSS of every positive record of its source collection (single locus of
the pinned coordinate mapping, canonical TSS index), then the training positives with an opposite-
strand TSS within 25 bp. Writes one sorted record_id list per dataset under the ignored data root
and a summary with counts and hashes only.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
from pathlib import Path

import yaml

from capsprom.modeling_pilot_v import DIVERGENT_WINDOW_BP, divergent_exclusions, positive_tss

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/modeling_pilot_v_v1.yaml"
AUDIT = ROOT / "configs/prokaryotic_eligibility_audit_v4.yaml"
RELEASE_U = ROOT / "configs/modeling_pilot_u_v1_release_v1.yaml"
OUT = ROOT / "data/interim/modeling_pilot_v_v1/divergent_exclusions"
SUMMARY = ROOT / "manifests/provenance/modeling_pilot_v_v1_exclusions/summary.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    pins = contract["inputs"]
    for key in ("eligibility_audit", "pilot_u_release"):
        if sha256(ROOT / pins[key]) != pins[f"{key}_sha256"]:
            raise SystemExit(f"{pins[key]} does not match its contract pin")
    audit = yaml.safe_load(AUDIT.read_text(encoding="utf-8"))
    collections = {c["collection_id"]: c for c in audit["e9"]["datasets"]}
    release = yaml.safe_load(RELEASE_U.read_text(encoding="utf-8"))
    summary = {"contract": str(CONTRACT.relative_to(ROOT)), "contract_sha256": sha256(CONTRACT),
               "window_bp": DIVERGENT_WINDOW_BP, "datasets": {}}  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    for source in release["transfer"]["sources"]:
        dataset_id = source["dataset_id"]
        collection = collections[dataset_id.removesuffix(".orig-common-v1")]
        train_path = ROOT / source["train"]
        canonical_path = ROOT / collection["canonical_table"]["path"]
        loci_path = (
            ROOT
            / collection["mapping"]["output_dir"]
            / "loci"
            / f"{collection['collection_id']}.csv.gz"
        )
        for path, expected in (
            (train_path, source["train_sha256"]),
            (canonical_path, collection["canonical_table"]["sha256"]),
        ):
            if sha256(path) != expected:
                raise SystemExit(f"{path} does not match its pin")
        canonical = [r for r in read_csv(canonical_path) if r["source_class"] == "positive"]
        loci: dict[str, list[tuple[str, int, int, str]]] = {}
        for row in read_csv(loci_path):
            loci.setdefault(row["record_id"], []).append(
                (row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"])
            )
        index = audit["e9"]["crops_under_test"][collection["crop"]][
            "tss_index"
        ]  # the anchor E9 v4 verified
        tss, unplaced = positive_tss(((r["record_id"], index) for r in canonical), loci)
        train_positives = [r["record_id"] for r in read_csv(train_path) if r["label"] == "1"]
        excluded = divergent_exclusions(train_positives, tss)
        list_path = OUT / f"{dataset_id}.txt"
        list_path.write_text("".join(f"{r}\n" for r in excluded), encoding="utf-8", newline="\n")
        entry = {
            "train_sha256": source["train_sha256"],
            "canonical_table_sha256": collection["canonical_table"]["sha256"],
            "tss_index": index,
            "loci_file": str(loci_path.relative_to(ROOT)),
            "loci_file_sha256": sha256(loci_path),
            "collection_positives": len(canonical),
            "collection_positives_placed": len(tss),
            "collection_positives_without_single_locus": len(unplaced),
            "train_positives": len(train_positives),
            "train_positives_placed": sum(r in tss for r in train_positives),
            "train_positives_excluded": len(excluded),
            "list": str(list_path.relative_to(ROOT)),
            "list_sha256": sha256(list_path),
        }
        if (
            collection["crop"] == "cnnprom"
        ):  # the CNNProm header states the TSS: ...__forward__208411
            agree = checked = 0
            for r in canonical:
                match = re.search(r"__(forward|reverse)__(\d+)$", r["original_header"])
                if match and r["record_id"] in tss:
                    checked += 1
                    _, position, strand = tss[r["record_id"]]
                    agree += strand == (
                        "+" if match[1] == "forward" else "-"
                    ) and position + 1 == int(match[2])
            entry["header_check"] = {"checked": checked, "agree_1based": agree}
        summary["datasets"][dataset_id] = entry
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
