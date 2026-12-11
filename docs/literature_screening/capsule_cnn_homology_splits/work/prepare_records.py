"""De-duplicate the open exports into work/records.csv (id, source, year, doi, title, abstract).

Usage: py -I work/prepare_records.py search/exports_<date>
Duplicates: same DOI (case-insensitive) or same normalized title; the first record (arXiv, then Europe PMC) is kept.
"""
import csv, re, sys
from pathlib import Path

def read_ris(p):
    recs, cur = [], {}
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        if line.startswith("ER  -"):
            recs.append(cur); cur = {}
        elif len(line) > 6 and line[2:6] == "  - ":
            k, v = line[:2], line[6:]
            cur[k] = cur.get(k, "") + ("; " if k in cur else "") + v
    return recs

def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())

exp = Path(sys.argv[1]); out = Path(__file__).parent
seen_doi, seen_ti, rows, dups = set(), set(), [], []
for src in ("arxiv", "europepmc"):
    for r in read_ris(exp / f"{src}.ris"):
        doi, ti = r.get("DO", "").lower(), norm(r.get("TI", ""))
        if (doi and doi in seen_doi) or ti in seen_ti:
            dups.append((src, r.get("DO", ""), r.get("TI", ""))); continue
        seen_doi.add(doi); seen_ti.add(ti)
        rows.append({"id": f"C{len(rows)+1:04d}", "source": src, "year": r.get("PY", ""), "doi": r.get("DO", ""),
                     "title": r.get("TI", ""), "abstract": r.get("AB", ""), "note": r.get("N1", "")})
with open(out / "records.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
with open(out / "duplicates.csv", "w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows([("source", "doi", "title"), *dups])
print("unique", len(rows), "duplicates", len(dups))
