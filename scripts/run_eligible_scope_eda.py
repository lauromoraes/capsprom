"""Eligible-scope EDA (configs/eda_eligible_scope_v1.yaml, specs/eda_feature_interpretability_v2.md).

Reads the pinned builds, checks every build manifest and records file against its pin, and
writes one CSV per analysis. Content statistics use non-test rows only; group sizes use all
rows (owner decision, 2026-12-08). No model is fitted.

Usage: PYTHONPATH=src python scripts/run_eligible_scope_eda.py --config configs/eda_eligible_scope_v1.yaml
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

from capsprom.eda import eligible_scope as es
from capsprom.eda import panel_analysis as pa


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_pinned(root: Path, entry: dict, key: str) -> dict:
    path = root / entry[key]
    actual = sha256(path)
    if actual != entry["sha256"]:
        raise SystemExit(f"pin mismatch: {path} {actual} != {entry['sha256']}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def check_build(folder: Path, manifest_sha: str | None, config_sha: str | None) -> dict:
    """Verify build_manifest.json and records.csv; stop on any mismatch."""

    manifest_path = folder / "build_manifest.json"
    if manifest_sha is not None and sha256(manifest_path) != manifest_sha:
        raise SystemExit(f"build manifest mismatch: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if config_sha is not None and manifest.get("config_sha256") != config_sha:
        raise SystemExit(f"build config mismatch: {manifest_path}")
    if sha256(folder / "records.csv") != manifest["outputs"]["records.csv"]:
        raise SystemExit(f"records mismatch: {folder / 'records.csv'}")
    return manifest


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:  # a smoke subset may leave an analysis empty
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(
        dict.fromkeys(key for row in rows for key in row)
    )  # eukaryotic rows add CpG columns
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def annotation_for(root: Path, genome_fasta: str) -> Path | None:
    """RefSeq GFF beside the FASTA or any acquired copy of that name, else a GenBank flat file."""

    fasta = root / genome_fasta
    if fasta.name.endswith("_genomic.fna.gz"):
        name = fasta.name.replace("_genomic.fna.gz", "_genomic.gff.gz")
        if (fasta.parent / name).exists():
            return fasta.parent / name
        found = sorted((root / "data/acquired").glob(f"*/*/{name}"))
        if found:
            return found[0]
    stem = fasta.name.split(".fasta")[0]
    # a header-only record (no features) can share the name; the full one is the largest
    found = sorted(
        (root / "data/acquired").glob(f"*/*/{stem}*.gb"), key=lambda path: path.stat().st_size
    )
    return found[-1] if found else None


def read_annotations(paths: list[Path]) -> dict[str, tuple[list[int], list[int]]]:
    merged: dict[str, tuple[list[int], list[int]]] = {}
    for path in paths:
        reader = (
            es.read_cds_intervals
            if path.name.endswith(".gff.gz")
            else es.read_cds_intervals_genbank
        )
        intervals = reader(path)
        if not any(starts for starts, _ in intervals.values()):
            raise SystemExit(f"annotation without CDS: {path}")
        merged.update(intervals)
    return merged


def collection_fastas(node, found: dict[str, str]) -> dict[str, str]:
    """collection_id -> genome_fasta from every block of the assembly-source audit."""

    if isinstance(node, dict):
        if "collection_id" in node and "genome_fasta" in node:
            found[node["collection_id"]] = node["genome_fasta"]
        for value in node.values():
            collection_fastas(value, found)
    elif isinstance(node, list):
        for value in node:
            collection_fastas(value, found)
    return found


def published_datasets(root: Path, config: dict) -> list[dict]:
    recon_frame = collection_fastas(
        load_pinned(root, config["inputs"]["assembly_sources"], "path"), {}
    )
    datasets = []
    for entry in config["inputs"]["published_prokaryotic"]:
        manifest = load_pinned(root, entry, "manifest")
        pin = manifest["evidence"]["build"]
        build_path = root / pin["config"]
        build_sha = sha256(build_path)
        if build_sha != pin["config_sha256"]:
            raise SystemExit(f"build config mismatch: {build_path}")
        build = yaml.safe_load(build_path.read_text(encoding="utf-8"))
        entries = {item["dataset_id"]: item for item in build["datasets"]}
        for item in manifest["datasets"]:
            entry = entries[item["dataset_id"]]
            fastas = {
                (entry.get("assembly") or entry).get("genome_fasta"),
                recon_frame.get(entry["collection_id"]),
            }
            annotations = [annotation_for(root, fasta) for fasta in sorted(f for f in fastas if f)]
            if None in annotations or not annotations:
                raise SystemExit(
                    f"no annotation for {item['dataset_id']}: {sorted(f for f in fastas if f)}"
                )
            datasets.append(
                {
                    "dataset_id": item["dataset_id"],
                    "identity": item["identity"],
                    "scope": item.get("analysis_scope", "primary"),
                    "folder": root / build["output_root"] / item["dataset_id"],
                    "manifest_sha": item["build_manifest_sha256"],
                    "config_sha": build_sha,
                    "annotations": annotations,
                }
            )
    if len(datasets) != 36:
        raise SystemExit(f"expected 36 published identities, found {len(datasets)}")
    return datasets


def recon_datasets(root: Path, config: dict, published: list[dict]) -> list[dict]:
    contract = load_pinned(root, config["inputs"]["reconstructed_prokaryotic"][0], "contract")
    pattern, entries = _find_recon_block(contract)
    by_id = {item["dataset_id"]: item for item in published}
    datasets = []
    for item in entries:
        datasets.append(
            {
                "dataset_id": item["dataset_id"],
                "identity": item["identity"],
                "scope": item["analysis_scope"],
                "folder": root / Path(pattern.replace("<identity>/records.csv", item["identity"])),
                "manifest_sha": item["build_manifest_sha256"],
                "config_sha": None,
                "annotations": by_id[item["dataset_id"]]["annotations"],
                "published_folder": by_id[item["dataset_id"]]["folder"],
            }
        )
    if len(datasets) != 36:
        raise SystemExit(f"expected 36 reconstructed identities, found {len(datasets)}")
    return datasets


def _find_recon_block(node) -> tuple[str, list[dict]]:
    """The contract block that holds records_path_pattern and its 36 datasets."""

    if isinstance(node, dict):
        if "records_path_pattern" in node and "datasets" in node:
            return node["records_path_pattern"], node["datasets"]
        for value in node.values():
            found = _find_recon_block(value)
            if found:
                return found
    elif isinstance(node, list):
        for value in node:
            found = _find_recon_block(value)
            if found:
                return found
    return None  # type: ignore[return-value]


def eukaryotic_datasets(root: Path, config: dict) -> list[dict]:
    protocol = load_pinned(root, config["inputs"]["eukaryotic"][0], "protocol")
    datasets = []
    for variant, key in (
        ("eukaryotic_reconstructed", "primary"),
        ("eukaryotic_published", "matched_reference"),
    ):
        identity = protocol["identities"][key]
        build_path = root / identity["build"]
        if sha256(build_path) != identity["build_sha256"]:
            raise SystemExit(f"build config mismatch: {build_path}")
        build = yaml.safe_load(build_path.read_text(encoding="utf-8"))
        for item in protocol["scope"]["datasets"]:
            name = identity["pattern"].replace("<collection_id>", item["collection_id"])
            candidates = [
                root / build["output_root"] / item["dataset_id"],
                root / build["output_root"] / name,
            ]
            folder = next((path for path in candidates if path.exists()), candidates[0])
            datasets.append(
                {
                    "dataset_id": item["dataset_id"],
                    "identity": name,
                    "variant": variant,
                    "scope": "descriptive",
                    "cluster": item["cluster"],
                    "folder": folder,
                    "manifest_sha": None,
                    "config_sha": identity["build_sha256"],
                }
            )
    return datasets


def published_loci(folder: Path) -> dict[str, tuple[str, int, int]]:
    """Single-locus records only; multi-locus records have no coding call."""

    counts = Counter(row["record_id"] for row in read_csv(folder / "loci.csv"))
    return {
        row["record_id"]: (row["contig"], int(row["start"]), int(row["end"]))
        for row in read_csv(folder / "loci.csv")
        if counts[row["record_id"]] == 1
    }


def coding_values(rows, coordinates, intervals: dict) -> np.ndarray:
    values = []
    for row in rows:
        located = coordinates.get(row["record_id"])
        # a contig absent from every annotation gives NaN, reported as coverage
        if located is None or located[0] not in intervals:
            values.append(np.nan)
        else:
            values.append(es.coding_fraction(intervals[located[0]], located[1], located[2]))
    return np.array(values)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument(
        "--smoke", help="comma-separated identities; writes under the output dir's smoke/ only"
    )
    args = parser.parse_args()
    root = args.root
    config = yaml.safe_load((root / args.config).read_text(encoding="utf-8"))
    out = root / config["analysis"]["output_dir"]
    test_fraction = config["redundancy"]["random_split_test_fraction"]
    top = config["recurrent_trimers"]["top_per_dataset"]
    k = config["recurrent_trimers"]["k"]
    motifs = config["positional_profile"]["motifs"]
    offset = -config["positional_profile"]["coordinates"][0]

    dependency = load_pinned(root, config["inputs"]["dependency_manifest"], "path")
    clusters = {
        item["dataset_id"]: item["dependency_cluster_id"] for item in dependency["datasets"]
    }

    published = published_datasets(root, config)
    recon = recon_datasets(root, config, published)
    eukaryotic = eukaryotic_datasets(root, config)
    for item in published:
        item["variant"] = "published"
    for item in recon:
        item["variant"] = "reconstructed"
    if args.smoke:
        wanted = set(args.smoke.split(","))
        published, recon, eukaryotic = (
            [item for item in group if item["identity"] in wanted]
            for group in (published, recon, eukaryotic)
        )
        out = out / "smoke"

    composition, separation, redundancy, motif_rows, trimer_rows, inputs = [], [], [], [], [], []
    positive_codes: dict[str, list[np.ndarray]] = {}
    for item in published + recon + eukaryotic:
        manifest = check_build(item["folder"], item["manifest_sha"], item["config_sha"])
        inputs.append(
            {
                "identity": item["identity"],
                "records_sha256": manifest["outputs"]["records.csv"],
                "annotations": "",
            }
        )
        rows = read_csv(item["folder"] / "records.csv")
        group_sizes = list(Counter(row["group"] for row in rows).values())
        train = [row for row in rows if row["partition"] != "test"]
        labels = np.array([int(row["label"]) for row in train])
        codes = pa.encode([row["sequence"] for row in train])
        gc = pa.gc_fraction(codes)
        cluster = item.get("cluster") or clusters.get(item["dataset_id"], "")
        base = {
            "identity": item["identity"],
            "dataset_id": item["dataset_id"],
            "variant": item["variant"],
            "scope": item["scope"],
            "cluster": cluster,
        }

        if item["variant"] in ("published", "reconstructed"):
            if item["variant"] == "published":
                coordinates = published_loci(item["folder"])
            else:
                coordinates = published_loci(item["published_folder"])
                for row in read_csv(item["folder"] / "pair_ledger.csv"):
                    coordinates[row["control_id"]] = (
                        row["contig"],
                        int(row["control_start"]),
                        int(row["control_end"]),
                    )
            coding = coding_values(train, coordinates, read_annotations(item["annotations"]))
            inputs[-1]["annotations"] = ";".join(
                f"{path.relative_to(root)}={sha256(path)}" for path in item["annotations"]
            )
            second = ("coding_fraction", coding)
        else:
            second = (
                "cpg_observed_to_expected",
                es.cpg_observed_to_expected([row["sequence"] for row in train]),
            )

        for label in (1, 0):
            mask = labels == label
            row = dict(
                base, label=label, training_records=int(mask.sum()), gc_mean=float(gc[mask].mean())
            )
            values = second[1][mask]
            row[f"{second[0]}_mean"] = (
                float(np.nanmean(values)) if np.isfinite(values).any() else float("nan")
            )
            row[f"{second[0]}_coverage"] = float(np.isfinite(values).mean())
            composition.append(row)
        finite = np.isfinite(second[1])
        separation.append(
            dict(
                base,
                auroc_gc=es.auroc(gc, labels),
                **{
                    f"auroc_{second[0]}": es.auroc(second[1][finite], labels[finite])
                    if finite.any()
                    else float("nan")
                },
            )
        )
        redundancy.append(
            dict(
                base,
                records=len(rows),
                groups=len(group_sizes),
                fraction_in_multi_record_groups=sum(size for size in group_sizes if size > 1)
                / len(rows),
                largest_group_fraction=max(group_sizes) / len(rows),
                expected_test_with_training_homolog_random_split=es.expected_cross_split_fraction(
                    group_sizes, test_fraction
                ),
            )
        )

        if item["variant"] == "published":
            positive_codes.setdefault(item["dataset_id"].split("-")[0], []).append(
                codes[labels == 1]
            )
            for name, motif in motifs.items():
                start, stop = (value + offset for value in motif["coordinates"])
                mismatches = pa.best_motif_mismatches(codes, motif["consensus"], start, stop)
                for label in (1, 0):
                    motif_rows.append(
                        dict(
                            base,
                            motif=name,
                            label=label,
                            mean_mismatches=float(mismatches[labels == label].mean()),
                            fraction_within_one=float((mismatches[labels == label] <= 1).mean()),
                        )
                    )
            differences = es.trimer_differences(codes, labels, k)
            names = pa.kmer_names(k)
            for rank, index in enumerate(
                np.argsort(-np.abs(differences), kind="mergesort")[:top], start=1
            ):
                trimer_rows.append(
                    dict(base, rank=rank, kmer=names[index], difference=float(differences[index]))
                )

    profile = []
    for source, blocks in sorted(positive_codes.items()):
        frequencies = pa.position_frequencies(np.vstack(blocks))
        bits = es.information_content(frequencies)
        for index in range(frequencies.shape[0]):
            profile.append(
                {
                    "source": source,
                    "position": index - offset,
                    **dict(zip("ACGT", map(float, frequencies[index]))),
                    "information_bits": float(bits[index]),
                }
            )

    heterogeneity = []
    for (cluster, variant), members in sorted(_group(composition).items()):
        positives = [row for row in members if row["label"] == 1]
        negatives = [row for row in members if row["label"] == 0]
        heterogeneity.append(
            {
                "cluster": cluster,
                "variant": variant,
                "datasets": len(positives),
                "training_records": sum(row["training_records"] for row in members),
                "positive_share": sum(row["training_records"] for row in positives)
                / sum(row["training_records"] for row in members),
                "gc_mean_positive": float(np.mean([row["gc_mean"] for row in positives])),
                "gc_mean_negative": float(np.mean([row["gc_mean"] for row in negatives])),
            }
        )

    for name, rows in (
        ("inputs", inputs),
        ("composition", composition),
        ("composition_separation", separation),
        ("redundancy", redundancy),
        ("motif_matches", motif_rows),
        ("positional_profile", profile),
        ("heterogeneity_by_cluster", heterogeneity),
        ("recurrent_trimers", trimer_rows),
    ):
        write_csv(out / f"{name}.csv", rows)
    print(f"wrote {out} ({len(inputs)} identities)")


def _group(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        grouped.setdefault((row["cluster"], row["variant"]), []).append(row)
    return grouped


if __name__ == "__main__":
    main()
