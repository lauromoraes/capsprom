"""Resolve the GenBank entries cited by the CNNProm mammalian negative headers (metadata only).

Writes a JSON resolution: human LOCUS names resolved by an NCBI esearch on
length, organism, genomic molecule, and publication date (accepted only when
unique, then described by esummary), and the mouse accessions read from the
headers. The output feeds a versioned acquisition config; no sequence is read.
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from capsprom.data.genbank_sources import human_search_term, parse_human_header, parse_mouse_accessions
from capsprom.state import write_json_atomic

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
CANONICAL = Path("data/canonical/source_canonicalization_v1")


def eutils(endpoint: str, **params: str) -> dict:
    query = urllib.parse.urlencode({**params, "retmode": "json", "tool": "capsprom"})
    with urllib.request.urlopen(f"{EUTILS}{endpoint}?{query}", timeout=60) as response:
        payload = json.load(response)
    time.sleep(0.4)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    human = collections.Counter()
    for row in _gz(CANONICAL / "cnnprom-human-non-tata.csv.gz"):
        if row["source_class"] != "positive":
            human[row["original_header"].strip()] += 1
    resolved = {}
    for header, records in sorted(human.items()):
        parsed = parse_human_header(header)
        term = human_search_term(parsed)
        ids = eutils("esearch.fcgi", db="nuccore", term=term, retmax="20")["esearchresult"]["idlist"]
        entry = {**parsed, "records": records, "term": term, "candidate_uids": ids}
        if len(ids) == 1:
            summary = eutils("esummary.fcgi", db="nuccore", id=ids[0])["result"][ids[0]]
            entry.update(accession_version=summary["accessionversion"], title=summary["title"],
                         slen=summary["slen"], createdate=summary["createdate"], updatedate=summary["updatedate"])
        resolved[parsed["locus"]] = entry
    mouse = collections.Counter()
    for collection in ("cnnprom-mouse-non-tata", "cnnprom-mouse-tata"):
        for row in _gz(CANONICAL / f"{collection}.csv.gz"):
            if row["source_class"] != "positive":
                for accession in parse_mouse_accessions(row["original_header"]):
                    mouse[accession] += 1
    write_json_atomic(args.output, {
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "human": resolved,
        "human_unique": sum("accession_version" in v for v in resolved.values()),
        "mouse_accessions": dict(sorted(mouse.items())),
    })


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


if __name__ == "__main__":
    main()
