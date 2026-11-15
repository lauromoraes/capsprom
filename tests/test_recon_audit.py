import csv
import os
import subprocess
import sys
from pathlib import Path

import yaml
from test_recon_build import EXCLUSION, GENOME, _dataset, _orig_rows

from capsprom.data.recon_audit import audit_dataset
from capsprom.data.recon_build import control_id

ROOT = Path(__file__).resolve().parents[1]
NATIVE_LOCI = {"n1": [("c", 14_000, 14_081, "+")], "n2": [("c", 16_000, 16_081, "+")]}
BLOCKED = {"c": [(14_000, 14_081), (16_000, 16_081)]}
RULES = {"radius": 100, "max_gc": 4, "hamming_fraction": 0.2, "min_shared": 1}


def _built(tmp_path: Path) -> Path:
    out = tmp_path / "ds.recon-genomic-v3"
    _dataset(out, lambda records, round_number: set())
    return out


def _audit(build_dir: Path, *, exclusion=EXCLUSION, forbidden=(), alignment=lambda records, r: set(), withhold=False):
    return audit_dataset(build_dir, genome=GENOME, orig_rows=_orig_rows(), native_loci=NATIVE_LOCI,
                         exclusion_tss=exclusion, blocked=BLOCKED, forbidden_sequences=forbidden,
                         alignment_fn=alignment, rules=RULES, withhold_e9_status=withhold)


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_a_correct_build_passes_every_check(tmp_path) -> None:
    result = _audit(_built(tmp_path))
    assert result["passed"], {k: n for k, n in result["violations"].items() if n}
    assert result["counts"]["pairs"] == 3 and result["counts"]["positives"] == 5
    # p1 is a test pair: distributions see only the two training pairs.
    assert result["training_distributions"]["pairs"] == 2


def test_a_tampered_control_fails_hash_and_genome_checks(tmp_path) -> None:
    build = _built(tmp_path)
    rows = _rows(build / "records.csv")
    rows[1]["sequence"] = "A" * 81
    with (build / "records.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    v = _audit(build)["violations"]
    assert v["output_hash_mismatch"] == 1 and v["control_not_genome_window"] == 1


def test_margin_identity_and_partition_rules_are_rechecked(tmp_path) -> None:
    build = _built(tmp_path)
    ledger = {r["positive_id"]: r for r in _rows(build / "pair_ledger.csv")}
    start = int(ledger["p1"]["control_start"])
    control = next(r["sequence"] for r in _rows(build / "records.csv") if r["record_id"] == control_id("p1"))
    v = _audit(build, exclusion={"c": [*EXCLUSION["c"], start + 40]}, forbidden=[control],
               alignment=lambda records, r: {(control_id("p1"), "n2"), ("n1", "n2")})["violations"]
    assert v["tss_margin_violation"] == 1
    assert v["identity_with_a_positive"] == 1
    assert v["cross_partition_edges"] == 1


def test_withheld_status_is_checked_for_regulondb_datasets(tmp_path) -> None:
    assert _audit(_built(tmp_path), withhold=True)["violations"]["e9_status_not_withheld"] == 1


def test_replacement_cap_is_rechecked(tmp_path) -> None:
    build = _built(tmp_path)
    log = build / "replacement_log.csv"
    log.write_text("round,positive_id,replaced_start,linked_partitions\n" + "1,p1,0,train:0\n" * 3, encoding="utf-8")
    rules = {**RULES, "max_replacements": 2}
    result = audit_dataset(build, genome=GENOME, orig_rows=_orig_rows(), native_loci=NATIVE_LOCI,
                           exclusion_tss=EXCLUSION, blocked=BLOCKED, forbidden_sequences=(),
                           alignment_fn=lambda records, r: set(), rules=rules, withhold_e9_status=False)
    assert result["violations"]["replacement_cap_exceeded"] == 1
    assert _audit(_built(tmp_path / "clean"))["violations"]["replacement_cap_exceeded"] == 0


def test_audit_config_is_authorized_and_lists_every_reported_check(tmp_path) -> None:
    config = yaml.safe_load((ROOT / "configs/recon_genomic_audit_v1.yaml").read_text(encoding="utf-8"))
    assert config["audit"]["status"] == "authorized_execution"  # R-208
    assert config["execution_gates"]["audit_enabled"] is True
    assert config["distributions"]["scope"] == "training_pairs_only"
    reported = set(_audit(_built(tmp_path))["violations"])
    assert reported == set(config["checks"]["rule_checks_every_pair"])
    result = subprocess.run([sys.executable, "scripts/audit_recon_genomic_v1.py", "--mmseqs", "missing"],
                            cwd=ROOT, capture_output=True, text=True, check=False,
                            env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert result.returncode != 0  # the pinned MMseqs2 binary is required
