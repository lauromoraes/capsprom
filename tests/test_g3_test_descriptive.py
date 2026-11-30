"""Descriptive test reports of the local G3 study on synthetic builds and predictions only."""

import csv
import gzip
import hashlib
import json
import random
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import g3_test, g3_test_descriptive as gd
from capsprom.g3_final import load_final_stage
from capsprom.statistical_comparison import group_bootstrap_mcc_intervals

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (13, 42)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _gff(path: Path, seqid: str, spans) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("##gff-version 3\n")
        handle.write(f"{seqid}\tRefSeq\tregion\t1\t20000\t.\t+\t.\tID={seqid}\n")
        for start, end, strand in spans:  # zero-based, end-exclusive
            handle.write(f"{seqid}\tRefSeq\tCDS\t{start + 1}\t{end}\t.\t{strand}\t0\tID=cds-{start}\n")


def test_cds_intervals_merge_strands_and_count_bases(tmp_path):
    _gff(tmp_path / "a.gff.gz", "c1", [(100, 200, "+"), (150, 300, "-"), (500, 600, "+")])
    intervals = gd.cds_intervals([tmp_path / "a.gff.gz"])
    assert intervals["c1"] == ([100, 500], [300, 600])
    assert gd.cds_bases(intervals["c1"], 250, 331) == 50
    assert gd.cds_bases(intervals["c1"], 280, 520) == 40
    assert gd.cds_bases(intervals["c1"], 0, 81) == 0
    _gff(tmp_path / "b.gff.gz", "c1", [])
    with pytest.raises(ValueError, match="two annotations"):
        gd.cds_intervals([tmp_path / "a.gff.gz", tmp_path / "b.gff.gz"])


def test_bootstrap_differences_are_paired_on_the_same_resamples():
    rng = np.random.default_rng(5)
    labels = [i % 2 for i in range(80)]
    groups = [i // 4 for i in range(80)]
    a = [y if rng.random() < 0.85 else 1 - y for y in labels]
    b = [y if rng.random() < 0.6 else 1 - y for y in labels]
    kwargs = {"resamples": 300, "random_seed": 3}
    result = group_bootstrap_mcc_intervals(labels, groups, {"a": a, "b": b}, differences={"a-b": ("a", "b")}, **kwargs)
    assert result["a-b"]["mcc"] == pytest.approx(result["a"]["mcc"] - result["b"]["mcc"])
    assert result["a-b"]["interval"][0] < result["a-b"]["mcc"] < result["a-b"]["interval"][1]
    assert result["a"] == group_bootstrap_mcc_intervals(labels, groups, {"a": a, "b": b}, **kwargs)["a"]


def _build(folder: Path, seqid: str, seed: int) -> gd.Build:
    """160 test and 200 training records: half coding (start below 4,900), half not, one mixed record."""

    rng = random.Random(seed)
    folder.mkdir(parents=True, exist_ok=True)
    records, loci = [], []
    for i in range(361):
        partition = "test" if i < 160 or i == 360 else f"train:{i % 5}"
        label = i % 2
        coding = (i // 2) % 2 == 0
        gc = "GC" if not label else "AT"
        sequence = "".join(rng.choice("ACGT" + gc) for _ in range(81))
        records.append([f"{seqid}-r{i}", i, "source", label, sequence, f"g{i // 2}", partition, "x", 1])
        start = rng.randrange(0, 4800) if coding else rng.randrange(5100, 9800)
        loci.append([f"{seqid}-r{i}", seqid, start, start + 81, "+"])
    loci.append([f"{seqid}-r360", seqid, 6000, 6081, "-"])  # r360 is coding at its first locus only
    records[360][-1] = 2
    with (folder / "records.csv").open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([["record_id", "record_index", "source_class", "label", "sequence", "group",
                                       "partition", "v3_partition", "n_loci"], *records])  # fmt: skip
    with (folder / "loci.csv").open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows([["record_id", "contig", "start", "end", "strand"], *loci])
    return gd.Build(folder / "records.csv", _sha(folder / "records.csv"), folder / "loci.csv", _sha(folder / "loci.csv"))


def _stage(tmp_path: Path) -> gd.DescriptiveStage:
    datasets = {"cdbprom-x.orig-common-v1": "c1", "ipro-mp-01-y.orig-common-v1": "c2"}
    test_dir = tmp_path / "final" / "test"
    builds, annotations, jobs = {}, [], []
    for index, (dataset, seqid) in enumerate(datasets.items()):
        build = _build(tmp_path / "builds" / dataset, seqid, index)
        builds[dataset] = build
        annotation = tmp_path / "annotations" / f"{seqid}.gff.gz"
        _gff(annotation, seqid, [(0, 5000, "+"), (12000, 15000, "-")])
        annotations.append(annotation)
        with build.records.open(encoding="utf-8") as handle:
            test = [row for row in csv.DictReader(handle) if row["partition"] == "test"]
        for seed in SEEDS:
            for strategy in g3_test.STRATEGIES:
                rng = np.random.default_rng(seed + index)
                scores = [min(0.99, max(0.01, (0.7 if int(r["label"]) else 0.3) + rng.normal(0, 0.15))) for r in test]
                path = test_dir / "predictions" / dataset / f"seed-{seed}-{strategy}.csv"
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("w", newline="", encoding="utf-8") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(g3_test.PREDICTION_COLUMNS)
                    for row, score in zip(test, scores):
                        writer.writerow([row["record_id"], row["group"], "source", row["label"], repr(score), int(score > 0.5)])
                jobs.append({"dataset": dataset, "seed": seed, "strategy": strategy, "status": "completed",
                             "predictions_sha256": _sha(path)})  # fmt: skip
    plan = test_dir / "plan_state.json"
    plan.write_text(json.dumps({"contract_sha256": "c" * 64, "jobs": jobs}), encoding="utf-8")
    return gd.DescriptiveStage(
        contract_sha256="c" * 64, release_sha256="r" * 64, datasets=tuple(datasets),
        scopes={d: "primary" for d in datasets}, seeds=SEEDS, test_dir=test_dir, test_plan_sha256=_sha(plan),
        builds=builds, annotations=tuple(annotations),
        uncertainty={"confidence_level": 0.95, "bootstrap_resamples": 200, "resampling_seed": 1},
    )  # fmt: skip


def test_report_strata_references_and_per_source(tmp_path):
    stage = _stage(tmp_path)
    report = gd.run_descriptive(stage)
    entry = report["datasets"]["cdbprom-x.orig-common-v1"]
    assert entry["rows"] == 161 and entry["multi_locus_rows"] == 1
    assert entry["strata"]["mixed"] == {"positives": 0, "negatives": 1, "counts_only": True}
    assert (entry["strata"]["coding"]["positives"], entry["strata"]["coding"]["negatives"]) == (40, 40)
    assert entry["intragenic_fraction"] == pytest.approx(0.5)
    assert entry["references"]["gc_only"]["training_rows"] == 200
    assert entry["references"]["gc_only"]["coefficient"] < 0  # positives are AT-rich by construction
    # CDS status is balanced across labels here, so the CDS-only reference stays near chance
    assert abs(entry["panel"]["references"]["cds_only"]["auroc"] - 0.5) < 0.15
    margin = entry["panel"]["strategies"]["A"]["margin_over"]["gc_only"]
    assert margin["mcc"] == pytest.approx(entry["panel"]["strategies"]["A"]["seed_median"]["mcc"]
                                          - entry["panel"]["references"]["gc_only"]["mcc"])  # fmt: skip
    side = entry["positive_side"]["intragenic"]
    assert (side["positives"], side["negatives"]) == (40, 81) and "mcc" not in side["strategies"]["A"]["seed_median"]
    assert set(report["per_source"]["primary"]) == {"cdbprom_cnnprom", "ipro_mp"}
    rows = list(csv.DictReader((stage.output_dir / "covariates" / "cdbprom-x.orig-common-v1.csv").open()))
    assert {r["stratum"] for r in rows} == {"coding", "non_coding", "mixed"}
    assert json.loads((stage.output_dir / "descriptive_report.json").read_text())["test_plan_sha256"] == stage.test_plan_sha256


def test_changed_inputs_stop_the_report(tmp_path):
    stage = _stage(tmp_path)
    loci = stage.builds[stage.datasets[0]].loci
    loci.write_text(loci.read_text() + "x,c1,0,81,+\n")
    with pytest.raises(ValueError, match="build file differs"):
        gd.run_descriptive(stage)
    (stage.test_dir / "plan_state.json").write_text("{}")
    with pytest.raises(ValueError, match="test plan state differs"):
        gd.run_descriptive(stage)


def test_the_real_stage_refuses_without_an_open_release(tmp_path):
    stage = load_final_stage(ROOT / "configs/capsprom_g3_local_final_v1.yaml", ROOT, check_ledgers=False)
    with pytest.raises(ValueError, match="needs its release"):
        gd.load_descriptive_stage(stage, ROOT, None)
    path = ROOT / "configs/capsprom_g3_local_final_v1_test_descriptive_release_v1.yaml"
    with pytest.raises(ValueError, match="does not open"):
        gd.load_descriptive_stage(stage, ROOT, path)
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    release["execution_gates"]["test_evaluation_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="protocol execution successor is closed"):
        gd.load_descriptive_stage(stage, ROOT, opened)


def test_every_build_contig_has_one_pinned_annotation():
    """The pinned annotations cover the contigs of every build; reads loci contigs only, no test outcome."""

    release = yaml.safe_load((ROOT / "configs/capsprom_g3_local_final_v1_test_descriptive_release_v1.yaml")
                             .read_text(encoding="utf-8"))["scope"]  # fmt: skip
    paths = [ROOT / entry["path"] for entry in release["annotations"]]
    if not all(path.exists() for path in paths):
        pytest.skip("acquired annotations are not on this machine")
    for entry, path in zip(release["annotations"], paths):
        assert _sha(path) == entry["sha256"]
    intervals = gd.cds_intervals(paths)
    stage = load_final_stage(ROOT / "configs/capsprom_g3_local_final_v1.yaml", ROOT, check_ledgers=False)
    contract = stage.study.training_contract
    patterns = contract["data"]["established"]["records_path_patterns"]
    for entry in contract["data"]["established"]["datasets"]:
        loci = ROOT / patterns[entry["build"]].replace("<dataset_id>", entry["dataset_id"]).replace("records.csv", "loci.csv")
        if not loci.exists():
            pytest.skip("builds are not on this machine")
        with loci.open(encoding="utf-8", newline="") as handle:
            assert {row["contig"] for row in csv.DictReader(handle)} <= intervals.keys(), entry["dataset_id"]
