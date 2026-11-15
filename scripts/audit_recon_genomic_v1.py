"""Gate 6 of negative-control protocol v2: independent audit of the ``recon-genomic-v3`` panels.

Config: ``configs/recon_genomic_audit_v2.yaml`` (v1 audited build config v2). For each built dataset it re-reads the pinned
inputs of the build config, checks the panel with ``capsprom.data.recon_audit.audit_dataset``
(fresh MMseqs2 run for the cross-partition edges), and writes one JSON per dataset
atomically, so a stopped audit resumes. Distributions are computed on training pairs only.
The two E. coli audits run on this machine only, like their builds (R-198).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
from pathlib import Path

import yaml
from audit_tss_verification import _genome, _pin  # same directory
from build_recon_genomic_v1 import (
    LOCAL_ONLY,
    _now,
    _orig,
    code_provenance,
    exclusion_inputs,
    forbidden_positives,
    load_anchors,
)

from capsprom.data.homology_grouping import SearchSettings, alignment_edges, run_mmseqs_search
from capsprom.data.loading import sha256_file
from capsprom.data.recon_audit import audit_dataset
from capsprom.data.recon_build import aliased_alignment_edges
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/recon_genomic_audit_v2.yaml"))
    parser.add_argument("--dataset", action="append", help="restrict to these dataset ids (repeatable)")
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--threads", type=int)
    parser.add_argument("--skip-regulondb", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if config["execution_gates"].get("audit_enabled") is not True:
        raise SystemExit("execution gates closed: audit_enabled")
    audit_sha = sha256_file(args.config)
    _pin(config["audit"]["build_config"], config["audit"]["build_config_sha256"])
    build_config = yaml.safe_load(Path(config["audit"]["build_config"]).read_text(encoding="utf-8"))
    inputs, rules = build_config["inputs"], build_config["rules"]
    for key in ("per_dataset_sources", "homology_grouping"):
        _pin(inputs[key], inputs[f"{key}_sha256"])
    _pin(args.mmseqs, inputs["mmseqs2_binary_sha256"])
    grouping = yaml.safe_load(Path(inputs["homology_grouping"]).read_text(encoding="utf-8"))
    settings = SearchSettings.from_config(grouping["search"])
    if args.threads:
        settings = dataclasses.replace(settings, threads=args.threads)
    e9 = yaml.safe_load(Path(inputs["per_dataset_sources"]).read_text(encoding="utf-8"))["e9"]
    e9_by_collection = {d["collection_id"]: d for d in e9["datasets"]}
    anchors, by_assembly = load_anchors(e9)
    orig_configs = {entry["sha256"] for entry in inputs["orig_builds"]}
    orig = {d["dataset_id"]: _orig(d, orig_configs) for d in build_config["datasets"]}
    forbidden = forbidden_positives(orig)
    root = Path(build_config["build"]["output_root"])
    out = Path(config["audit"]["output_dir"])
    selected = [d for d in build_config["datasets"] if not args.dataset or d["dataset_id"] in args.dataset]
    if args.skip_regulondb:
        selected = [d for d in selected if d["host"] != LOCAL_ONLY]
    for entry in selected:
        build_dir = root / entry["recon_identity"]
        target = out / f"{entry['recon_identity']}.json"
        if target.exists() and json.loads(target.read_text(encoding="utf-8")).get("audit_config_sha256") == audit_sha:
            print(f"skip {entry['dataset_id']}: audited under this config")
            continue
        manifest_path = build_dir / "build_manifest.json"
        if not manifest_path.exists():
            print(f"skip {entry['dataset_id']}: not built")
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["config_sha256"] != config["audit"]["build_config_sha256"]:
            raise SystemExit(f"{build_dir} was built under another config")
        dataset = e9_by_collection[entry["collection_id"]]
        genome = _genome(dataset)
        exclusion, blocked = exclusion_inputs(e9, dataset, genome, anchors, by_assembly[dataset["genome_fasta_sha256"]])
        rows, native_loci, _ = orig[entry["dataset_id"]]
        work = out / f".mmseqs-{entry['recon_identity']}"
        runs: list[dict] = []

        def align(records, round_number, work=work, runs=runs):
            def search(alias):
                result = run_mmseqs_search(alias, work, args.mmseqs, settings)
                runs.append({k: result[k] for k in ("version", "command_line", "hits_sha256")})
                return alignment_edges(Path(result["hits"]), settings)

            return aliased_alignment_edges(records, search)

        started = _now()
        result = audit_dataset(
            build_dir, genome=genome, orig_rows=rows, native_loci=native_loci, exclusion_tss=exclusion,
            blocked=blocked, forbidden_sequences=forbidden, alignment_fn=align,
            rules={"radius": rules["exclusion_radius_nt"], "max_gc": rules["maximum_gc_count_difference"],
                   "hamming_fraction": grouping["grouping"]["hamming_edge"]["max_mismatch_fraction"],
                   "min_shared": grouping["grouping"]["genomic_overlap_edge"]["minimum_shared_bases"],
                   "max_replacements": rules.get("max_replacements_per_positive")},
            withhold_e9_status=entry["host"] == LOCAL_ONLY,
        )
        shutil.rmtree(work, ignore_errors=True)
        write_json_atomic(target, {
            **result, "audit_config_sha256": audit_sha, "dataset_id": entry["dataset_id"],
            "build_manifest_sha256": sha256_file(manifest_path), "mmseqs_runs": runs,
            **code_provenance(),
            "started_utc": started, "finished_utc": _now(),
        })
        print(entry["dataset_id"], "passed" if result["passed"] else
              {k: n for k, n in result["violations"].items() if n}, flush=True)


if __name__ == "__main__":
    main()
