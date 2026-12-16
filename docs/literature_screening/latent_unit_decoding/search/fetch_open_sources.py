"""Run the open-database searches of the latent-unit-decoding scoping review and save raw and RIS exports.

Reproduces search_log.md: same strings, same sources, two strands (A capsules, B sequence models).
Standard library only.
Usage: py -3 fetch_open_sources.py OUTDIR
Writes OUTDIR/<source>_<strand>_raw/ (every API page as returned), OUTDIR/<source>_<strand>.ris and
OUTDIR/run.json (UTC time, query URLs, counts, SHA-256 of each file).
"""

import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

# Concept blocks (search_log.md section 2). Expanded word forms, because arXiv does not truncate reliably.
CAPSULE = ['"capsule network"', '"capsule networks"', '"capsule neural network"', '"capsule neural networks"',
           'capsnet', 'capsnets', '"dynamic routing"', '"routing by agreement"', '"em routing"',
           '"capsule layer"', '"matrix capsules"', '"capsule autoencoder"', '"capsule autoencoders"']
DECODE = ['decoder', 'decoders', 'decoding', 'reconstruction', 'reconstructions', 'reconstruct',
          'autoencoder', 'autoencoders', '"variational autoencoder"', 'vae', 'gan',
          '"generative adversarial"', 'latent', '"latent space"', '"latent variable"', 'probe',
          'probing', 'invert', 'inverting', 'inversion']
SEQUENCE = ['"dna sequence"', '"dna sequences"', '"genomic sequence"', '"genomic sequences"',
            '"nucleotide sequence"', '"nucleotide sequences"', '"rna sequence"', '"rna sequences"',
            '"promoter sequence"', '"promoter sequences"', '"promoter prediction"',
            '"enhancer sequence"', '"enhancer sequences"', '"enhancer prediction"',
            '"regulatory sequence"', '"regulatory sequences"', '"regulatory element"',
            '"regulatory elements"', '"regulatory dna"', '"cis-regulatory"',
            '"transcription factor binding"', '"binding site"', '"binding sites"',
            '"splice site"', '"splice sites"', '"genomic language model"', '"dna language model"']
LATENT = ['"latent space"', '"latent spaces"', '"latent dimension"', '"latent dimensions"',
          '"latent variable"', '"latent variables"', '"latent representation"',
          '"latent representations"', '"latent vector"', '"latent vectors"', '"latent factor"',
          '"latent factors"', 'disentangled', 'disentanglement', '"latent traversal"',
          '"instantiation parameters"']
GENERATIVE = ['"generative model"', '"generative models"', '"generative adversarial"',
              'autoencoder', 'autoencoders', '"variational autoencoder"', 'decoder',
              'decoders'] + LATENT
# Strand A (capsules): population AND decoding.
# Strand A wide ("a_wide"): population alone, the sensitive option; it needs no decoding term in
# the abstract, so it also finds capsule papers whose decoder appears only in the experiments.
# Strand B (sequence models): population AND generative/latent. The population block is
# phrase-based because bare "promoter" matches catalysis on arXiv (24,496 records).
# The counts behind each choice are in search_log.md section 3.
STRANDS = {"a": (CAPSULE, DECODE), "a_wide": (CAPSULE,), "b": (SEQUENCE, GENERATIVE)}
# Strands actually exported by main(); "a_wide" is run only if the owner chooses it.
EXPORT = ["a_wide", "b"]
UA = {"User-Agent": "literature-screening-script/1.0"}


def get(url, attempts=6):
    """Both APIs answer 503 under load; retry with backoff so a long export survives it."""
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(5 * (i + 1))


def arxiv_query(strand):
    def block(terms):
        return "(" + " OR ".join(f"ti:{t} OR abs:{t}" for t in terms) + ")"
    return " AND ".join(block(b) for b in STRANDS[strand])


def fetch_arxiv(out, strand):
    raw = out / f"arxiv_{strand}_raw"
    raw.mkdir(parents=True, exist_ok=True)
    ns = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/",
          "x": "http://arxiv.org/schemas/atom"}
    q = arxiv_query(strand)
    recs, start, total, urls = [], 0, None, []
    while total is None or start < total:
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"search_query": q, "start": start, "max_results": 200, "sortBy": "submittedDate", "sortOrder": "ascending"})
        body = get(url)
        urls.append(url)
        (raw / f"page_{start:05d}.xml").write_bytes(body)
        root = ET.fromstring(body)
        total = int(root.find("o:totalResults", ns).text)
        entries = root.findall("a:entry", ns)
        for e in entries:
            doi = e.find("x:doi", ns)
            recs.append({
                "TY": "UNPB",
                "TI": " ".join(e.find("a:title", ns).text.split()),
                "AU": [a.find("a:name", ns).text for a in e.findall("a:author", ns)],
                "PY": e.find("a:published", ns).text[:4],
                "AB": " ".join((e.find("a:summary", ns).text or "").split()),
                "DO": doi.text if doi is not None else "10.48550/arXiv." + e.find("a:id", ns).text.rsplit("/abs/", 1)[1].split("v")[0],
                "UR": e.find("a:id", ns).text,
                "DB": "arXiv",
                "N1": "arXiv id " + e.find("a:id", ns).text.rsplit("/abs/", 1)[1],
            })
        if not entries:
            break
        start += len(entries)
        time.sleep(3)  # arXiv API terms: one request every 3 s
    return recs, total, urls


def epmc_query(strand):
    def block(terms):
        return "(" + " OR ".join(f"TITLE:{t} OR ABSTRACT:{t}" for t in terms) + ")"
    return " AND ".join(block(b) for b in STRANDS[strand])


def fetch_epmc(out, strand):
    raw = out / f"europepmc_{strand}_raw"
    raw.mkdir(parents=True, exist_ok=True)
    q = epmc_query(strand)
    recs, cursor, total, urls, page = [], "*", None, [], 0
    while True:
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
            {"query": q, "format": "json", "resultType": "core", "pageSize": 1000, "cursorMark": cursor})
        body = get(url)
        urls.append(url)
        (raw / f"page_{page:03d}.json").write_bytes(body)
        d = json.loads(body)
        total = d.get("hitCount", 0)
        res = d.get("resultList", {}).get("result", [])
        for r in res:
            pubtype = "; ".join(r.get("pubTypeList", {}).get("pubType", []))
            recs.append({
                "TY": "UNPB" if r.get("source") == "PPR" else "JOUR",
                "TI": r.get("title", ""),
                "AU": [a.get("fullName", "") for a in r.get("authorList", {}).get("author", [])],
                "PY": str(r.get("pubYear", "")),
                "AB": r.get("abstractText", ""),
                "DO": r.get("doi", ""),
                "JO": r.get("journalInfo", {}).get("journal", {}).get("title", "") or r.get("bookOrReportDetails", {}).get("publisher", ""),
                "UR": f"https://europepmc.org/article/{r.get('source')}/{r.get('id')}",
                "DB": "Europe PMC",
                "N1": f"source {r.get('source')} id {r.get('id')} pmid {r.get('pmid', '')} pubtype {pubtype}",
            })
        nxt = d.get("nextCursorMark")
        if not res or not nxt or nxt == cursor:
            break
        cursor, page = nxt, page + 1
        time.sleep(1)
    return recs, total, urls


def write_ris(recs, path):
    lines = []
    for r in recs:
        lines.append(f"TY  - {r['TY']}")
        for k in ("TI", "PY", "JO", "DO", "UR", "DB", "N1", "AB"):
            if r.get(k):
                lines.append(f"{k}  - {r[k]}")
        lines += [f"AU  - {a}" for a in r["AU"] if a]
        lines.append("ER  - ")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    run = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    for name, fn, qfn in (("arxiv", fetch_arxiv, arxiv_query), ("europepmc", fetch_epmc, epmc_query)):
        for strand in EXPORT:
            label = f"{name}_{strand}"
            recs, total, urls = fn(out, strand)
            ris = out / f"{label}.ris"
            write_ris(recs, ris)
            run["sources"][label] = {"query": qfn(strand), "hit_count_reported": total,
                                     "records_written": len(recs), "request_urls": urls,
                                     "ris_sha256": sha(ris)}
            print(label, "reported", total, "written", len(recs))
    run["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run["raw_sha256"] = {str(p.relative_to(out)).replace("\\", "/"): sha(p)
                         for p in sorted(out.rglob("*")) if p.is_file() and p.parent.name.endswith("_raw")}
    (out / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
