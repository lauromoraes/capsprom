"""Navigation map of the project's experiments: one JSON and one self-contained HTML page.

Usage (repository root): python scripts/build_experiment_map.py [OUTPUT_DIR]
Default output: outputs/experiment_map/{map.json,index.html} (ignored by git; open index.html by file://).

A working tool, not a thesis figure. It reads metadata only: the research log, configs/*.yaml,
manifests/remote_jobs.json, the traceability appendix, the backlog and the glossary; the folder
names under outputs/remote_snapshots/ when they exist. It never writes to a source, reads no
prediction, recomputes no metric and ranks nothing by a test result. An edge exists only when a
source states it; what a source does not state is listed in the node's "gaps".
"""
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

HEADER = re.compile(r"^## R-(\d+)\s*(.*)$", re.M)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
R_REF = re.compile(r"R-(\d+)")
CONFIG_PATH = re.compile(r"configs/[\w.\-]+\.yaml")
# "supersedes" is succession, not correction: measured on the log, it was 4 of 12 sampled body hits
CORRECTS_BODY = re.compile(r"(?i)\b(?:corrects?|correction to)\b[^.\n]{0,40}?R-(\d+)")
FAMILY = re.compile(r"_v\d+(_.*)?$")
VERSION = re.compile(r"_v(\d+)")
STATES = [  # (pattern on the raw status, state shown); first match wins; see map_state for no match
    (r"^(stopped|failed|interrupted)", "stopped"),
    (r"draft", "draft"),
    (r"authorized|execution_enabled|resumed", "release authorized"),
    (r"blocked|approved|locked|frozen|behind_bounded_release|release_pending", "design approved, execution blocked"),
    (r"^(completed|finished|closed)$", "completed"),
    (r"^running$", "running"),
]


def map_state(raw):
    for pattern, state in STATES:
        if raw and re.search(pattern, str(raw)):
            return state
    return "status outside the listed states" if raw else "no status field"


def family_of(stem):
    return FAMILY.sub("", stem)


def parse_log(text):
    """Entries and the edges the text states: 'corrects' (header or body regex) and 'cites'."""
    heads = list(HEADER.finditer(text))
    nodes, edges = [], []
    for i, match in enumerate(heads):
        number, title = match.group(1), match.group(2).strip(" ·—-")
        body = text[match.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        date = DATE.search(match.group(2))
        node = {"id": f"R-{number}", "type": "log entry", "readable_name": DATE.sub("", title, 1).strip(" ·—-()"),
                "code": f"R-{number}", "state": "recorded", "date": date.group(0) if date else None,
                "log": [f"R-{number}"], "path": "docs/provenance/research_log.md", "text": body.strip(),
                "gaps": [] if date else ["date"]}
        nodes.append(node)
        corrected = set()
        if re.search(r"(?i)correct", title):
            corrected = set(R_REF.findall(title)) - {number}
            edges += [{"from": node["id"], "to": f"R-{n}", "type": "corrects", "source": f"log:R-{number}:header",
                       "confidence": "header"} for n in sorted(corrected, key=int)]
        for n in sorted(set(CORRECTS_BODY.findall(body)) - corrected - {number}, key=int):
            edges.append({"from": node["id"], "to": f"R-{n}", "type": "corrects", "source": f"log:R-{number}:body",
                          "confidence": "body-regex"})
            corrected.add(n)
        for n in sorted(set(R_REF.findall(title + body)) - corrected - {number}, key=int):
            edges.append({"from": node["id"], "to": f"R-{n}", "type": "cites", "source": f"log:R-{number}",
                          "confidence": "text"})
        for path in sorted(set(CONFIG_PATH.findall(body))):
            edges.append({"from": node["id"], "to": "cfg:" + Path(path).stem, "type": "cites",
                          "source": f"log:R-{number}", "confidence": "text"})
    return nodes, edges


def walk(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield path + (str(key),), value, str(key), child
            yield from walk(child, path + (str(key),))
    elif isinstance(value, list):
        for child in value:
            yield from walk(child, path)


def parse_config(stem, text):
    """One contract or release: its node, its owner decisions, arms, contrasts, and stated edges."""
    data = yaml.safe_load(text) or {}
    release = "_release_v" in stem
    me = "cfg:" + stem
    # the block that carries the status: the usual ones first, then any top-level block with one
    blocks = [data[k] for k in ("release", "contract", "protocol", "study", "audit", "manifest", "build", "policy")
              if isinstance(data.get(k), dict)] + [v for v in data.values() if isinstance(v, dict)]
    head = next((b for b in blocks if isinstance(b.get("status"), str)), blocks[0] if blocks else {})
    raw = head.get("status")
    gates = {key: child for _, _, key, child in walk(data) if key.endswith("_enabled") and isinstance(child, bool)}
    logs = [f"R-{n}" for n in R_REF.findall(str(head.get("research_log", "")))]
    node = {"id": me, "type": "release" if release else "contract", "readable_name": None, "code": stem,
            "family": family_of(stem), "state": map_state(raw), "state_raw": raw,
            "date": str(head.get("authorized_on") or head.get("approved_on") or head.get("drafted_on") or "") or None,
            "log": logs, "path": f"configs/{stem}.yaml",
            "attrs": {"gates_open": sorted(k for k, v in gates.items() if v),
                      "gates_closed": sorted(k for k, v in gates.items() if not v)},
            "gaps": ["readable_name"] + ([] if raw else ["status"])}
    nodes, edges = [node], []
    if release and node["state"] == "draft" and any(gates.values()):
        node["gaps"].append("conflict: draft status with an open gate")

    def edge(to, kind, source, **extra):
        edges.append({"from": me, "to": to, "type": kind, "source": f"{node['path']}:{source}", "confidence": "field"}
                     | extra)

    # the two owner acts the project keeps apart: approving a contract, authorizing a release
    for act, key, why in (("approves", "approved_on", "approval_log"), ("authorizes", "authorized_on",
                                                                         "authorization_source")):
        if head.get(key):
            nodes.append({"id": f"decision:{stem}:{act}", "type": "owner decision", "code": stem,
                          "readable_name": f"Owner {act} {stem}", "state": "recorded", "date": str(head[key]),
                          "log": [f"R-{n}" for n in R_REF.findall(str(head.get(why, "")))], "path": node["path"],
                          "attrs": {"source_text": str(head.get(why) or "")[:400]},
                          "gaps": [] if head.get(why) else ["source of the decision"]})
            edges.append({"from": f"decision:{stem}:{act}", "to": me, "type": act,
                          "source": f"{node['path']}:{key}", "confidence": "field"})
    if release and not head.get("authorized_on") and node["state"] == "release authorized":
        node["gaps"].append("conflict: authorized status without authorized_on")

    first = None
    for path, parent, key, child in walk(data):
        if not isinstance(child, str):
            continue
        target = CONFIG_PATH.fullmatch(child.strip())
        sha = parent.get(key + "_sha256") if isinstance(parent.get(key + "_sha256"), str) else None
        if target and Path(child).stem != stem:
            to = "cfg:" + Path(child).stem
            if path[0] == "inherits":
                edge(to, "inherits from", "/".join(path), sha256=sha)
            elif release and first is None:
                first = to
                edge(to, "derives from", "/".join(path), sha256=sha)
            if sha:
                edge(to, "pins the hash of", "/".join(path), sha256=sha)
        elif path[0] == "inherits" and re.fullmatch(r"manifests/\S+", child):
            nodes.append({"id": "lock:" + child, "type": "lock", "readable_name": None, "code": Path(child).parent.name,
                          "state": "recorded", "date": None, "log": [], "path": child, "sha256": sha,
                          "gaps": ["readable_name", "date"]})
            edge("lock:" + child, "inherits from", "/".join(path), sha256=sha)
        elif re.fullmatch(r"(src|scripts)/[\w/.\-]+\.py", child) and sha:
            nodes.append({"id": "code:" + child, "type": "code file", "readable_name": child, "code": child,
                          "state": "recorded", "date": None, "log": [], "path": child, "gaps": ["date"]})
            edge("code:" + child, "pins the hash of", "/".join(path), sha256=sha)
    if release and first is None:
        node["gaps"].append("contract this release derives from")
    changes = [k for k in data if re.fullmatch(r"changes_from_v\d+", str(k))]
    version = int(VERSION.search(stem).group(1)) if VERSION.search(stem) else 1
    for key in changes:
        edge(f"cfg:{family_of(stem)}_v{key.rsplit('v', 1)[1]}", "succeeds", key)
    if not release and version > 1 and not changes:
        node["gaps"].append("reason for succeeding the earlier version")

    scope = data.get("scope") if isinstance(data.get("scope"), dict) else {}
    stage = scope.get("stage")
    if isinstance(stage, str | int) and len(str(stage)) <= 24:
        node["attrs"]["stage"] = str(stage)
        nodes.append({"id": f"stage:{family_of(stem)}:{stage}", "type": "stage", "readable_name": f"Stage {stage}",
                      "code": f"{family_of(stem)} {stage}", "family": family_of(stem), "state": "recorded",
                      "date": None, "log": [], "path": node["path"], "gaps": ["date"]})
        edge(f"stage:{family_of(stem)}:{stage}", "belongs to", "scope/stage")
    datasets = scope.get("datasets")
    if isinstance(datasets, list) and all(isinstance(d, str) for d in datasets):
        node["attrs"]["datasets"] = len(datasets)
        for name in datasets:
            nodes.append({"id": "dataset:" + name, "type": "dataset", "readable_name": None, "code": name,
                          "state": "recorded", "date": None, "log": [], "path": None, "gaps": ["readable_name"]})
            edge("dataset:" + name, "uses", "scope/datasets")
    arms = data.get("arms") if isinstance(data.get("arms"), dict) else {}
    for name, body in arms.items():
        nodes.append({"id": f"arm:{stem}:{name}", "type": "arm", "readable_name": None, "code": str(name),
                      "family": family_of(stem), "state": "recorded", "date": None, "log": [], "path": node["path"],
                      "attrs": {"role": str(body.get("role", ""))[:300] if isinstance(body, dict) else str(body)[:300]},
                      "gaps": ["readable_name"]})
        edge(f"arm:{stem}:{name}", "has arm", "arms")
    declared = head.get("confirmatory_use_enabled")
    said = " ".join(str(head.get(k, "")) for k in ("experiment", "purpose"))
    family_kind = ("confirmatory" if declared is True else "descriptive" if declared is False
                   or re.search(r"(?i)outside every Holm|descriptive", said) else "not declared")
    readout = data.get("readout") if isinstance(data.get("readout"), dict) else {}
    for i, line in enumerate(c for c in readout.get("comparisons") or [] if isinstance(c, str)):
        cid = f"contrast:{stem}:{i}"
        sides = re.match(r"\s*(\S+)\s+[-−]\s+(\S+)", line)
        known = sides and all(s in arms for s in sides.groups())
        nodes.append({"id": cid, "type": "contrast", "readable_name": line[:200], "code": f"{stem} #{i + 1}",
                      "family": family_of(stem), "state": "recorded", "date": None, "log": [], "path": node["path"],
                      "attrs": {"inference": family_kind},
                      "gaps": ([] if known else ["the two sides"])
                      + (["confirmatory or descriptive"] if family_kind == "not declared" else [])})
        edge(cid, "declares contrast", "readout/comparisons")
        if known:
            for side, role in zip(sides.groups(), ("arm", "reference")):
                edges.append({"from": cid, "to": f"arm:{stem}:{side}", "type": "compares", "role": role,
                              "source": f"{node['path']}:readout/comparisons", "confidence": "field"})
    return nodes, edges


def parse_jobs(registry, existing):
    nodes, edges = [], []
    for job in registry.get("jobs", []):
        me = "run:" + str(job["job_id"])
        end = next((job[k] for k in ("finished_at_utc", "completed_at_utc", "ended_at_utc", "stopped_at_utc")
                    if job.get(k)), None)
        seconds = None
        try:
            seconds = int((datetime.fromisoformat(str(end).replace("Z", "+00:00"))
                           - datetime.fromisoformat(str(job["started_at_utc"]).replace("Z", "+00:00"))).total_seconds())
        except (ValueError, TypeError, KeyError):
            pass
        host = job.get("server") or job.get("host")
        gaps = [name for name, value in (("host", host), ("end", end), ("exit code", job.get("exit_code"))) if value is None]
        targets = [Path(p).stem for p in CONFIG_PATH.findall(json.dumps(job.get("configuration")))]
        linked = [t for t in targets if t in existing]
        if not linked:
            gaps.append("release or contract of this run")
        nodes.append({"id": me, "type": "run", "readable_name": None, "code": str(job["job_id"]),
                      "family": family_of(linked[0]) if linked else None, "state": map_state(job.get("status")),
                      "state_raw": job.get("status"), "date": str(job.get("started_at_utc") or "")[:10] or None,
                      "log": [f"R-{n}" for n in R_REF.findall(str(job.get("research_log", "")))], "path": "manifests/remote_jobs.json",
                      "attrs": {"host": host, "start": job.get("started_at_utc"), "end": end, "duration_s": seconds,
                                "exit_code": job.get("exit_code"), "result_paths": job.get("result_paths")},
                      "gaps": gaps + ["readable_name"]})
        edges += [{"from": me, "to": "cfg:" + t, "type": "derives from", "source": f"registry:{job['job_id']}:configuration",
                   "confidence": "field"} for t in linked]
    return nodes, edges


def parse_traceability(tex):
    """Thesis experiment number, name, internal code and configuration families (the curated mapping)."""
    nodes, links = [], []
    first_table = tex.split("\\end{longtable}")[0]  # the second table lists records, not experiments
    for row in re.findall(r"^(\d+|--) & (.+?) & (.+?) & (.+?) & (.+?) \\\\", first_table, re.M | re.S):
        number, name, code, families, record = (" ".join(cell.split()) for cell in row)
        if "\\" in number or len(name) > 400:
            continue
        me = f"exp:{number}:{name[:40]}" if number == "--" else f"exp:{number}"
        clean = re.sub(r"\\texttt\{([^}]*)\}", r"\1", name).replace("\\allowbreak", "").replace("\\_", "_").replace("~", " ")
        nodes.append({"id": me, "type": "experiment", "code": None if code == "--" else code,
                      "readable_name": (f"Experiment {number}: " if number != "--" else "") + re.sub(r"\\\w+\{[^}]*\}", "", clean),
                      "state": "pending" if record.strip() == "pending" else "recorded", "date": None,
                      "log": [f"R-{n}" for n in R_REF.findall(record)], "attrs": {"record": record},
                      "path": "docs/thesis/appendices/traceability.tex", "gaps": ["date"]})
        for family in re.findall(r"\\texttt\{([^}]*)\}", families):
            links.append((me, family.replace("\\_", "_").replace("\\allowbreak", "").strip()))
    return nodes, links


def table_rows(markdown):
    return [[c.strip() for c in line.strip().strip("|").split("|")] for line in markdown.splitlines()
            if line.startswith("| ") and not line.startswith("| ---")]


def blame_commits(repo):
    """Commit that last wrote each entry header (one git call); empty when git cannot answer."""
    try:
        out = subprocess.run(["git", "blame", "-s", "--abbrev=8", "docs/provenance/research_log.md"], cwd=repo,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return {f"R-{n}": commit for commit, n in re.findall(r"^\^?([0-9a-f]+)\s.*?\d+\) ## R-(\d+)", out, re.M)}


def build(repo):
    nodes, edges = {}, []

    def add(new_nodes, new_edges):
        for node in new_nodes:
            nodes.setdefault(node["id"], node)
        edges.extend(new_edges)

    add(*parse_log((repo / "docs/provenance/research_log.md").read_text(encoding="utf-8")))
    commits = blame_commits(repo)
    for node in [n for n in nodes.values() if n["type"] == "log entry"]:
        node["commit"] = commits.get(node["id"])
        if not node["commit"]:
            node["gaps"].append("commit")
    configs = {p.stem: p for p in sorted((repo / "configs").glob("*.yaml"))}
    for stem, path in configs.items():
        add(*parse_config(stem, path.read_text(encoding="utf-8")))
        declared = re.search(r"^\s*(?:state_path|state_file):\s*['\"]?([^\s'\"#]+)", path.read_text(encoding="utf-8"), re.M)
        if declared:  # the project rule: a YAML is an immutable contract once its state file exists
            nodes["cfg:" + stem]["attrs"]["state_file"] = declared.group(1)
            nodes["cfg:" + stem]["attrs"]["state_file_present"] = (repo / declared.group(1)).exists()
    registry = repo / "manifests/remote_jobs.json"
    if registry.exists():
        add(*parse_jobs(json.loads(registry.read_text(encoding="utf-8")), configs))

    families = sorted({family_of(stem) for stem in configs})
    for family in families:
        nodes[f"family:{family}"] = {"id": f"family:{family}", "type": "family", "readable_name": None, "code": family,
                                      "family": family, "state": "recorded", "date": None, "log": [], "path": None,
                                      "gaps": ["readable_name"]}
    for stem in configs:
        edges.append({"from": f"family:{family_of(stem)}", "to": "cfg:" + stem, "type": "groups", "source": "file name",
                      "confidence": "name"})
    trace = repo / "docs/thesis/appendices/traceability.tex"
    if trace.exists():
        experiments, links = parse_traceability(trace.read_text(encoding="utf-8"))
        add(experiments, [])
        for me, name in links:
            matched = [f for f in families if f == name or f.startswith(name.rstrip("*").rstrip("_") + "_")]
            for family in matched:
                edges.append({"from": me, "to": f"family:{family}", "type": "fixed by", "source": "traceability.tex",
                              "confidence": "curated"})
                nodes[f"family:{family}"]["readable_name"] = nodes[me]["readable_name"]
                nodes[f"family:{family}"]["gaps"] = []
            if not matched:
                nodes[me]["gaps"].append(f"configuration family {name}")
        for node in experiments:
            edges += [{"from": node["id"], "to": r, "type": "cites", "source": "traceability.tex", "confidence": "curated"}
                      for r in node["log"]]
    glossary = repo / "docs/glossary.md"
    names = {row[0].strip("`"): row[1] for row in table_rows(glossary.read_text(encoding="utf-8")) if len(row) >= 2} \
        if glossary.exists() else {}
    backlog = repo / "docs/experiment_backlog.md"
    if backlog.exists():
        for row in table_rows(backlog.read_text(encoding="utf-8")):
            codes = re.findall(r"\b(E\d+|XA\d|G\d[a-z]?)\b", row[0]) if len(row) >= 6 and row[0] != "Item (code)" else []
            for node in [n for n in nodes.values() if n["type"] == "experiment" and n["code"]
                         and set(codes) & set(re.split(r",\s*", n["code"]))]:
                node.setdefault("attrs", {}).update(backlog_item=row[0], backlog_next=row[4][:300], decides=row[5])
                if not row[5].lower().startswith("owner"):
                    sid = "session:" + row[5]
                    nodes.setdefault(sid, {"id": sid, "type": "session", "readable_name": row[5], "code": None,
                                           "state": "recorded", "date": None, "log": [], "path": "docs/experiment_backlog.md",
                                           "gaps": []})
                    edges.append({"from": node["id"], "to": sid, "type": "belongs to", "source": "backlog:Decides",
                                  "confidence": "field"})
    for node in nodes.values():
        if node.get("code") in names and not node.get("readable_name"):
            node["readable_name"] = names[node["code"]]

    snapshots = repo / "outputs/remote_snapshots"  # optional: not versioned, absent in another clone
    if snapshots.is_dir():
        runs = [n for n in nodes.values() if n["type"] == "run"]
        for folder in sorted(p for p in snapshots.iterdir() if p.is_dir()):
            me = "readout:" + folder.name
            read = [r for r in runs if re.search(rf"(^|/){re.escape(folder.name)}(/|\"|$)", json.dumps(r["attrs"]["result_paths"]))]
            nodes[me] = {"id": me, "type": "readout", "readable_name": None, "code": folder.name,
                         "family": family_of(folder.name) if family_of(folder.name) in families else None,
                         "state": "returned", "date": None, "log": [], "path": f"outputs/remote_snapshots/{folder.name}",
                         "gaps": ["readable_name", "date"] + ([] if read else ["run this readout reads"])}
            edges += [{"from": me, "to": r["id"], "type": "reads", "source": "registry:result_paths", "confidence": "field"}
                      for r in read]
            for run in read:
                if run["state"] == "completed":
                    run["state"] = "read"

    corrected = {e["to"] for e in edges if e["type"] == "corrects"}
    for target in corrected & set(nodes):
        nodes[target]["state"] = "corrected by a later entry"
    kept, dangling = [], 0
    for e in edges:
        if e["from"] in nodes and e["to"] in nodes:
            kept.append(e)
        else:
            dangling += 1
    seen, unique = set(), []
    for e in kept:
        key = (e["from"], e["to"], e["type"], e.get("role"))
        if key not in seen:
            seen.add(key)
            unique.append(e)
    try:
        git_head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    except OSError:
        git_head = None
    return {"generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "git_head": git_head,
            "notice": "Exploratory map. Every run so far is exploratory and nothing here selected a model or a "
                      "feature for the thesis. Edges are only those a source states; gaps are listed, not filled.",
            "not_extracted": ["promotes / does not promote (no structured source)",
                              "states 'not promoted' and 'record only' (free text in the log)",
                              "which spec is approved (52 of 66 specs carry no status line)",
                              "readout contents (only folder names are read)"],
            "edges_to_missing_nodes": dangling, "snapshots_present": snapshots.is_dir(),
            "nodes": list(nodes.values()), "edges": unique}


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>CapsProm experiment map</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--ink:#1E2833;--muted:#5d6975;--line:#d5dbe1;--bg:#f6f7f9;--card:#fff;--accent:#1F5F9E;--warn:#9B2C2C}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}
header{padding:8px 14px;background:var(--card);border-bottom:1px solid var(--line)}
header h1{font-size:16px;margin:0 0 2px}.notice{color:var(--warn);font-size:12.5px}.meta{color:var(--muted);font-size:12px}
main{display:grid;grid-template-columns:300px minmax(0,1fr) 380px;height:calc(100vh - 78px)}
aside,section{overflow:auto;padding:10px}aside{background:var(--card);border-right:1px solid var(--line)}
#detail{border-left:1px solid var(--line);border-right:0}
label{display:block;font-size:12px;color:var(--muted);margin-top:6px}
input,select,button{font:inherit;padding:4px 6px;border:1px solid var(--line);border-radius:4px;background:#fff;color:var(--ink);max-width:100%}
input[type=search],select{width:100%}button{cursor:pointer}button[aria-pressed=true]{background:var(--accent);color:#fff;border-color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
ul{list-style:none;margin:0;padding:0}#list li button,.link{display:block;width:100%;text-align:left;border:0;background:none;padding:3px 4px;border-radius:3px;overflow-wrap:anywhere}
#list li button:hover,.link:hover{background:#e9eef3}.sel{background:#dbe7f3!important}
.t{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}.code{color:var(--muted);font-family:ui-monospace,Consolas,monospace;font-size:12px}
.tree ul{padding-left:18px;border-left:1px solid var(--line);margin-left:6px}.tree li{margin:2px 0}
.pill{display:inline-block;font-size:11px;padding:0 6px;border:1px solid var(--line);border-radius:9px;color:var(--muted);margin-left:4px;white-space:nowrap}
.gap{color:var(--warn)}dl{display:grid;grid-template-columns:110px minmax(0,1fr);gap:2px 8px;margin:6px 0}dt{color:var(--muted)}dd{margin:0;overflow-wrap:anywhere}
pre{white-space:pre-wrap;background:var(--card);border:1px solid var(--line);padding:8px;border-radius:4px;font-size:12px;max-height:50vh;overflow:auto}
svg{width:100%;height:auto;background:var(--card);border:1px solid var(--line);border-radius:4px}
svg text{font-size:10px;fill:var(--ink);pointer-events:none}svg circle{cursor:pointer;stroke:#fff}svg line{stroke:#b9c2cb}
.bar{display:flex;gap:6px;align-items:center;margin-bottom:8px;flex-wrap:wrap}h2{font-size:14px;margin:10px 0 4px}
@media(max-width:1000px){main{grid-template-columns:1fr;height:auto}}
</style></head><body>
<header><h1>CapsProm experiment map</h1><div class="notice" id="notice"></div><div class="meta" id="meta"></div></header>
<main>
<aside aria-label="Filters and list">
<label for="q">Search (R-nnn, name, code, hash)</label><input id="q" type="search">
<label for="ftype">Type</label><select id="ftype"></select>
<label for="fstate">State</label><select id="fstate"></select>
<label for="fhost">Host (runs only; from the job registry)</label><select id="fhost"></select>
<label for="ffrom">Date from / to</label><div style="display:flex;gap:4px"><input id="ffrom" type="date"><input id="fto" type="date" aria-label="Date to"></div>
<h2 id="count"></h2><ul id="list"></ul></aside>
<section aria-label="View"><div class="bar"><button id="bgraph" aria-pressed="true">Graph</button><button id="btree" aria-pressed="false">Tree</button><span class="meta" id="hint"></span></div><div id="view"></div></section>
<aside id="detail" aria-label="Details"><p class="meta">Select a node to see its sources, gaps and edges.</p></aside>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),N=new Map(D.nodes.map(n=>[n.id,n]));
const OUT=new Map(),IN=new Map();for(const e of D.edges){(OUT.get(e.from)||OUT.set(e.from,[]).get(e.from)).push(e);(IN.get(e.to)||IN.set(e.to,[]).get(e.to)).push(e)}
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const COLOR={experiment:'#C25E12',family:'#1F5F9E',contract:'#5AA3D6',release:'#2E8B57','owner decision':'#6A4C93',run:'#1F7A70',readout:'#8a6d1d','log entry':'#6B7784',arm:'#D46FA8',contrast:'#9B2C2C',stage:'#4E5B68',lock:'#4E5B68','code file':'#4E5B68',dataset:'#9aa5b1',session:'#4E5B68'};
// readable name first, internal code in parentheses; a missing name is marked, never invented
const label=n=>n.readable_name?(n.code&&n.code!==n.readable_name?`${n.readable_name} (${n.code})`:n.readable_name):`${n.code||n.id} [name pending]`;
let view='graph',sel=null;
$('notice').textContent=D.notice;
$('meta').textContent=`Generated ${D.generated_at_utc} at ${D.git_head||'unknown commit'} · ${D.nodes.length} nodes, ${D.edges.length} edges · readouts ${D.snapshots_present?'present':'absent on this clone (shown as gaps)'} · not extracted: ${D.not_extracted.join('; ')}`;
function fill(id,values,all){$(id).innerHTML=`<option value="">${all}</option>`+[...values].sort().map(v=>`<option>${esc(v)}</option>`).join('')}
fill('ftype',new Set(D.nodes.map(n=>n.type)),'families and experiments');fill('fstate',new Set(D.nodes.map(n=>n.state)),'any state');
fill('fhost',new Set(D.nodes.map(n=>n.attrs&&n.attrs.host).filter(Boolean)),'any host');
function matches(n){const q=$('q').value.trim().toLowerCase(),t=$('ftype').value,s=$('fstate').value,h=$('fhost').value,a=$('ffrom').value,b=$('fto').value;
 if(t?n.type!==t:!q&&!h&&n.type!=='family'&&n.type!=='experiment')return false;
 if(s&&n.state!==s)return false;if(h&&(!n.attrs||n.attrs.host!==h))return false;
 if((a||b)&&(!n.date||(a&&n.date<a)||(b&&n.date>b)))return false;
 if(q){const hay=[n.id,n.readable_name,n.code,n.sha256,n.commit,n.state_raw,(n.log||[]).join(' ')].join(' ').toLowerCase();if(!hay.includes(q))return false}
 return true}
function renderList(){const rows=D.nodes.filter(matches).sort((x,y)=>x.type.localeCompare(y.type)||label(x).localeCompare(label(y),undefined,{numeric:true}));
 $('count').textContent=`${rows.length} shown`+(rows.length>400?' (first 400 listed)':'');
 $('list').innerHTML=rows.slice(0,400).map(n=>`<li><button data-id="${esc(n.id)}" class="${n.id===sel?'sel':''}"><span class="t">${esc(n.type)}</span> ${esc(label(n))}<span class="pill">${esc(n.state)}</span></button></li>`).join('')}
function pick(id){if(!N.has(id))return;sel=id;renderList();renderView();renderDetail()}
document.addEventListener('click',e=>{const b=e.target.closest('[data-id]');if(b)pick(b.dataset.id)});
for(const id of['q','ftype','fstate','fhost','ffrom','fto'])$(id).addEventListener('input',renderList);
$('bgraph').onclick=()=>setView('graph');$('btree').onclick=()=>setView('tree');
function setView(v){view=v;$('bgraph').setAttribute('aria-pressed',v==='graph');$('btree').setAttribute('aria-pressed',v==='tree');renderView()}
function link(id){const n=N.get(id);return n?`<button class="link" data-id="${esc(id)}"><span class="t">${esc(n.type)}</span> ${esc(label(n))}<span class="pill">${esc(n.state)}</span></button>`:esc(id)}
function renderDetail(){const n=N.get(sel);if(!n){return}
 const by=(IN.get(sel)||[]).filter(e=>e.type==='corrects');
 const file=n.path?`<a href="../../${esc(n.path)}">${esc(n.path)}</a>`:'<span class="gap">none</span>';
 const rows=[['Type',esc(n.type)],['State',esc(n.state)+(n.state_raw?` <span class="code">(${esc(n.state_raw)})</span>`:'')],['Date',n.date?esc(n.date):'<span class="gap">gap</span>'],['Log',(n.log||[]).map(r=>N.has(r)?`<button class="link" style="display:inline;width:auto" data-id="${r}">${r}</button>`:r).join(' ')||'—'],['File',file],['Commit',esc(n.commit||'—')],['Hash',esc(n.sha256||'—')],['Family',n.family?`<button class="link" style="display:inline;width:auto" data-id="family:${esc(n.family)}">${esc(n.family)}</button>`:'—']];
 for(const[k,v]of Object.entries(n.attrs||{}))rows.push([esc(k),esc(typeof v==='object'?JSON.stringify(v):v)]);
 const edges=(list,key,dir)=>list.length?`<h2>${dir}</h2><ul>`+list.slice(0,80).map(e=>`<li><span class="t">${esc(e.type)}${e.role?' · '+esc(e.role):''} · ${esc(e.confidence)}</span>${link(e[key])}</li>`).join('')+(list.length>80?`<li class="meta">${list.length-80} more not listed</li>`:'')+'</ul>':'';
 $('detail').innerHTML=`<h2>${esc(label(n))}</h2><div class="code">${esc(n.id)}</div>`+
  (by.length?`<p class="gap"><strong>Corrected by ${by.map(e=>esc(e.from)).join(', ')}</strong> (${by.map(e=>esc(e.confidence)).join(', ')}). Read the correction with this entry.</p>`:'')+
  `<dl>${rows.map(([k,v])=>`<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`+
  ((n.gaps||[]).length?`<p class="gap">Gaps: ${n.gaps.map(esc).join('; ')}</p>`:'')+
  edges(OUT.get(sel)||[],'to','Edges from this node')+edges(IN.get(sel)||[],'from','Edges to this node')+
  (n.text?`<h2>Log entry</h2><pre>${esc(n.text)}</pre>`:'')+by.map(e=>`<h2>Correction ${esc(e.from)}</h2><pre>${esc(N.get(e.from).text||'')}</pre>`).join('')}
// tree: experiment > families > versions > releases > runs > readouts, built only from stated edges
function kids(id){const n=N.get(id),o=OUT.get(id)||[],i=IN.get(id)||[],t=(l,ty,k)=>l.filter(e=>ty.includes(e.type)).map(e=>e[k]);
 if(n.type==='experiment')return t(o,['fixed by','belongs to'],'to');
 if(n.type==='family')return t(o,['groups'],'to').filter(c=>N.get(c).type==='contract').concat(t(o,['groups'],'to').filter(c=>N.get(c).type==='release'&&!(OUT.get(c)||[]).some(e=>e.type==='derives from')));
 if(n.type==='contract')return[...t(i,['approves','authorizes'],'from'),...t(o,['has arm','declares contrast'],'to'),...t(i,['derives from'],'from')];
 if(n.type==='release')return[...t(i,['approves','authorizes'],'from'),...t(i,['derives from'],'from')];
 if(n.type==='run')return t(i,['reads'],'from');return[]}
function treeHtml(id,seen){if(seen.has(id))return`<li>${link(id)} <span class="meta">(shown above)</span></li>`;seen.add(id);
 const c=[...new Set(kids(id))].sort((a,b)=>a.localeCompare(b,undefined,{numeric:true}));return`<li>${link(id)}${c.length?'<ul>'+c.map(k=>treeHtml(k,seen)).join('')+'</ul>':''}</li>`}
function root(id){const n=N.get(id);if(!n)return null;if(n.type==='experiment'||n.type==='family')return id;return n.family&&N.has('family:'+n.family)?'family:'+n.family:null}
function renderView(){const v=$('view');
 if(view==='tree'){const r=root(sel);$('hint').textContent=r?'Tree of '+label(N.get(r)):'Pick an experiment or a family on the left.';v.innerHTML=r?`<ul class="tree">${treeHtml(r,new Set())}</ul>`:'';return}
 let ids,es;
 if(sel){es=[...(OUT.get(sel)||[]),...(IN.get(sel)||[])].filter(e=>e.type!=='cites'||N.get(sel).type==='log entry').slice(0,70);ids=[...new Set([sel,...es.flatMap(e=>[e.from,e.to])])];$('hint').textContent='Neighbours of the selected node (citations hidden unless a log entry is selected; at most 70 edges).'}
 else{const fam=id=>{const n=N.get(id);return n.type==='experiment'||n.type==='family'?id:n.family?'family:'+n.family:null},k=new Map();
  for(const e of D.edges){if(!['inherits from','fixed by','derives from','succeeds'].includes(e.type))continue;const a=fam(e.from),b=fam(e.to);if(a&&b&&a!==b&&N.has(a)&&N.has(b))k.set(a+'|'+b+'|'+e.type,{from:a,to:b,type:e.type})}
  es=[...k.values()];ids=[...new Set(es.flatMap(e=>[e.from,e.to]))];$('hint').textContent=`Global view: ${ids.length} experiments and families joined by a stated edge between families (families with none are in the list only).`}
 v.innerHTML=draw(ids,es)}
function draw(ids,es){const W=1300,H=Math.max(600,ids.length*9),P=new Map(ids.map((id,i)=>[id,{x:W/2+Math.cos(i*2.4)*(40+i*1.4),y:H/2+Math.sin(i*2.4)*(40+i*1.4)}]));
 for(let it=0;it<160;it++){for(const a of ids)for(const b of ids){if(a>=b)continue;const p=P.get(a),q=P.get(b);let dx=p.x-q.x,dy=p.y-q.y,d2=dx*dx+dy*dy+.01,f=Math.min(.5,260/d2);dx*=f;dy*=f;p.x+=dx;p.y+=dy;q.x-=dx;q.y-=dy}
  for(const e of es){const p=P.get(e.from),q=P.get(e.to),dx=(q.x-p.x)*.03,dy=(q.y-p.y)*.03;p.x+=dx;p.y+=dy;q.x-=dx;q.y-=dy}
  for(const p of P.values()){p.x+=(W/2-p.x)*.01;p.y+=(H/2-p.y)*.01;p.x=Math.min(W-90,Math.max(20,p.x));p.y=Math.min(H-14,Math.max(14,p.y))}}
 return`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Graph of ${ids.length} nodes"><defs><marker id="a" viewBox="0 0 8 8" refX="14" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8z" fill="#8f9aa5"/></marker></defs>`+
  es.map(e=>{const p=P.get(e.from),q=P.get(e.to);return`<line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${q.x.toFixed(1)}" y2="${q.y.toFixed(1)}" marker-end="url(#a)"${e.type==='corrects'?' stroke-dasharray="4 3"':''}><title>${esc(e.type)}</title></line>`}).join('')+
  ids.map(id=>{const n=N.get(id),p=P.get(id);return`<circle data-id="${esc(id)}" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${id===sel?8:5}" fill="${COLOR[n.type]||'#666'}" stroke-width="${id===sel?2.5:1}"><title>${esc(n.type+': '+label(n)+' — '+n.state)}</title></circle><text x="${(p.x+8).toFixed(1)}" y="${(p.y+3).toFixed(1)}">${esc(label(n).slice(0,34))}</text>`}).join('')+'</svg>'}
renderList();renderView();
</script></body></html>
"""


def main(repo, output):
    result = build(repo)
    output.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False)
    (output / "map.json").write_text(payload, encoding="utf-8")
    # "</" would end the inline script element early
    (output / "index.html").write_text(PAGE.replace("__DATA__", payload.replace("</", "<\\/")), encoding="utf-8")
    counts = {}
    for node in result["nodes"]:
        counts[node["type"]] = counts.get(node["type"], 0) + 1
    print(f"wrote {output / 'index.html'} and map.json: {counts}, {len(result['edges'])} edges, "
          f"{result['edges_to_missing_nodes']} edges to missing nodes dropped")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    main(root, Path(sys.argv[1]) if len(sys.argv) > 1 else root / "outputs/experiment_map")
