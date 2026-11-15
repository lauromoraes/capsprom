import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from capsprom.data.exact_mapping import reverse_complement
from capsprom.data.homology_grouping import GroupingRecord, hamming_edges
from capsprom.data.recon_build import (
    OUTPUT_FILES,
    ReconPositive,
    aliased_alignment_edges,
    build_dataset,
    build_pairs,
    control_edges,
    control_hamming_edges,
    control_id,
    KmerIndex,
    pair_rows,
    replacement_targets,
    resolve_loci,
)
from capsprom.data.recon_capacity import domain_window, window_sequence


def test_resolve_loci_picks_one_copy_only_within_a_replicon() -> None:
    assert resolve_loci([]) == ("no_locus", None)
    assert resolve_loci([("c", 5, 86, "-")]) == ("single", ("c", 5, 86, "-"))
    same = [("c", 900, 981, "+"), ("c", 100, 181, "-"), ("c", 100, 181, "+")]
    assert resolve_loci(same) == ("multiple_resolved_same_replicon", ("c", 100, 181, "+"))
    assert resolve_loci([("c", 1, 82, "+"), ("p", 1, 82, "+")]) == ("multiple_loci_cross_replicon", None)

RNG = np.random.default_rng(7)
CONTIG = "".join(RNG.choice(list("ACGT"), 30_000))
GENOME = {"c": CONTIG}


def _positive(rid: str, tss: int, strand: str, partition: str) -> ReconPositive:
    return ReconPositive(rid, window_sequence(GENOME, "c", tss, strand), "c", tss, strand, f"g-{rid}", partition, "declared_only")


POSITIVES = [_positive("p1", 2_000, "+", "test"), _positive("p2", 9_000, "-", "train:0"), _positive("p3", 20_000, "+", "train:1")]
NATIVE = {p.record_id: p.partition for p in POSITIVES} | {"n1": "test", "n2": "train:0"}
EXCLUSION = {"c": [p.tss for p in POSITIVES]}


def _build(edge_fn, **kw):
    return build_pairs(GENOME, POSITIVES, EXCLUSION, {"c": [(25_000, 25_100)]}, NATIVE, edge_fn,
                       seed=20261114, radius=100, max_gc=4, **kw)


def test_one_control_per_positive_inherits_partition_and_respects_rules() -> None:
    build = _build(lambda pairs: [])
    assert len(build.pairs) == 3 and not build.excluded and build.rounds == 1
    for pair in build.pairs:
        p = pair.positive
        assert pair.gc_distance <= 4
        assert abs((pair.control_sequence.count("G") + pair.control_sequence.count("C"))
                   - (p.sequence.count("G") + p.sequence.count("C"))) == pair.gc_distance
        for t in EXCLUSION["c"]:
            assert not (pair.control_start - 100 <= t < pair.control_start + 81 + 100)
        assert not (pair.control_start < 25_100 and pair.control_start + 81 > 25_000)
    rows = pair_rows(build)
    assert [r["label"] for r in rows] == [1, 0] * 3
    assert all(rows[i]["partition"] == rows[i + 1]["partition"] for i in range(0, 6, 2))


def test_selection_is_deterministic() -> None:
    first = [(p.control_start, p.control_sequence) for p in _build(lambda pairs: []).pairs]
    second = [(p.control_start, p.control_sequence) for p in _build(lambda pairs: []).pairs]
    assert first == second


def test_cross_partition_control_is_replaced_from_its_own_candidates() -> None:
    first_start = {p.positive.record_id: p.control_start for p in _build(lambda pairs: []).pairs}

    def edges(pairs):
        # The first choice of p1's control links to a train record; later choices do not.
        return [(control_id("p1"), "n2")] if any(
            p.positive.record_id == "p1" and p.control_start == first_start["p1"] for p in pairs) else []

    build = _build(edges)
    chosen = {p.positive.record_id: p for p in build.pairs}
    assert build.rounds == 2 and build.replacements == 1
    assert chosen["p1"].control_start != first_start["p1"] and chosen["p1"].replacements == 1
    assert chosen["p2"].control_start == first_start["p2"]


def test_positive_without_partition_safe_control_leaves_with_reason() -> None:
    genome = {"s": "".join(np.random.default_rng(3).choice(list("ACGT"), 900))}
    p = ReconPositive("q", window_sequence(genome, "s", 150, "+"), "s", 150, "+", "g", "test")
    build = build_pairs(genome, [p], {"s": [150]}, {}, {"q": "test", "n": "train:0"},
                        lambda pairs: [(control_id("q"), "n")] if pairs else [],
                        seed=5, radius=100, max_gc=0, max_rounds=1_000)
    assert build.excluded == {"q": "no_partition_safe_control"}
    assert build.pairs == [] and build.rounds > 1


def test_inputs_that_do_not_match_the_locus_are_excluded() -> None:
    bad = ReconPositive("px", "A" * 81, "c", 5_000, "+", "g", "test")
    other = ReconPositive("py", "A" * 81, "missing", 5_000, "+", "g", "test")
    build = build_pairs(GENOME, [bad, other], {}, {}, {"px": "test", "py": "test"}, lambda pairs: [],
                        seed=1, radius=100, max_gc=4)
    assert build.excluded == {"px": "sequence_differs_from_locus", "py": "contig_not_in_assembly"}


def test_round_limit_stops_a_non_converging_edge_function() -> None:
    with pytest.raises(RuntimeError):
        _build(lambda pairs: [(control_id("p1"), "n2")], max_rounds=3)


def _orig_rows() -> list[dict]:
    rows = [{"record_id": p.record_id, "sequence": p.sequence, "label": "1", "group": p.group, "partition": p.partition}
            for p in POSITIVES]
    rows.append({"record_id": "multi", "sequence": "A" * 81, "label": "1", "group": "g-m", "partition": "test"})
    rows.append({"record_id": "none", "sequence": "C" * 81, "label": "1", "group": "g-x", "partition": "train:0"})
    rows.append({"record_id": "n1", "sequence": CONTIG[14_000:14_081], "label": "0", "group": "g-n1", "partition": "test"})
    rows.append({"record_id": "n2", "sequence": CONTIG[16_000:16_081], "label": "0", "group": "g-n2", "partition": "train:0"})
    return rows


def _loci() -> dict:
    loci = {p.record_id: [("c", *domain_window(p.tss, p.strand), p.strand)] for p in POSITIVES}
    loci["multi"] = [("c", 100, 181, "+"), ("plasmid", 100, 181, "+")]
    return loci


def _dataset(out: Path, alignment_fn, withhold: bool = False) -> dict:
    return build_dataset(
        out, genome=GENOME, orig_rows=_orig_rows(), loci_of=_loci(),
        native_loci={"n1": [("c", 14_000, 14_081, "+")], "n2": [("c", 16_000, 16_081, "+")]},
        e9_status={"p1": "independently_verified"}, tss_index=60, exclusion_tss=EXCLUSION,
        blocked={"c": [(14_000, 14_081), (16_000, 16_081)]}, forbidden_sequences=[], alignment_fn=alignment_fn,
        rules={"seed": 20261114, "radius": 100, "max_gc": 4, "max_rounds": 100, "hamming_fraction": 0.2, "min_shared": 1},
        withhold_e9_status=withhold, provenance={"config_sha256": "x"},
    )


def test_build_dataset_writes_every_output_once_with_reasons_and_hashes(tmp_path) -> None:
    calls = []

    def align(records, round_number):
        calls.append(round_number)
        ids = {r.record_id for r in records}
        assert {"n1", "n2", control_id("p1")} <= ids  # natives plus controls
        # Round 1 links p1's control to a train record; the native-native edge is ignored.
        return {(control_id("p1"), "n2"), ("n1", "n2")} if round_number == 1 else {("n1", "n2")}

    out = tmp_path / "ds.recon-genomic-v3"
    manifest = _dataset(out, align)
    assert calls == [1, 2] and manifest["rounds"] == 2 and manifest["replacements"] == 1
    assert manifest["pairs"] == 3 and manifest["positives"] == 5
    assert manifest["excluded_by_reason"] == {"multiple_loci_cross_replicon": 1, "no_locus": 1}
    assert manifest["edges_touching_controls_by_round"][0]["alignment"] == 1
    assert manifest["edges_touching_controls_by_round"][1]["alignment"] == 0
    assert sorted(p.name for p in out.iterdir()) == sorted([*OUTPUT_FILES, "build_manifest.json"])
    assert not (tmp_path / ".staging-ds.recon-genomic-v3").exists()
    for name in OUTPUT_FILES:
        assert manifest["outputs"][name] == hashlib.sha256((out / name).read_bytes()).hexdigest()
    with (out / "records.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [r["label"] for r in rows] == ["1", "0"] * 3
    assert {r["e9_status"] for r in rows if r["pair_id"] == "p1"} == {"independently_verified"}
    with (out / "replacement_log.csv").open(encoding="utf-8", newline="") as handle:
        log = list(csv.DictReader(handle))
    assert [(r["round"], r["positive_id"], r["linked_partitions"]) for r in log] == [("1", "p1", "train:0")]
    assert json.loads((out / "build_manifest.json").read_text(encoding="utf-8"))["pairs"] == 3
    with pytest.raises(FileExistsError):
        _dataset(out, align)


def test_regulondb_datasets_withhold_the_e9_status_from_records(tmp_path) -> None:
    out = tmp_path / "ecoli.recon-genomic-v3"
    manifest = _dataset(out, lambda records, round_number: set(), withhold=True)
    with (out / "records.csv").open(encoding="utf-8", newline="") as handle:
        assert {r["e9_status"] for r in csv.DictReader(handle)} == {"withheld_local"}
    with (out / "pair_ledger.csv").open(encoding="utf-8", newline="") as handle:
        assert "independently_verified" in {r["e9_status"] for r in csv.DictReader(handle)}
    assert manifest["transferable_files"] == ["records.csv"]


def test_control_edges_keep_only_edges_that_touch_a_control() -> None:
    pairs = _build(lambda pairs: []).pairs
    control = pairs[0]
    natives = [GroupingRecord("twin", control.control_sequence, 0, "twin"),
               GroupingRecord("a", "A" * 81, 0, "a"), GroupingRecord("b", "A" * 81, 0, "b")]
    native_loci = {"near": [(control.positive.contig, control.control_start + 80, control.control_start + 161, "-")],
                   "a": [("c", 0, 81, "+")], "b": [("c", 40, 121, "+")]}
    edges = control_edges(natives, native_loci, pairs, lambda records, r: {("a", "b")}, 1,
                          hamming_fraction=0.2, min_shared=1)
    assert edges["alignment"] == set()
    assert ("twin", control.control_id) in {tuple(sorted(e)) for e in edges["hamming"]} or \
        (control.control_id, "twin") in edges["hamming"]
    assert all("a" not in e or "b" not in e for e in edges["hamming"])
    assert {tuple(sorted(e)) for e in edges["genomic_overlap"]} == {tuple(sorted((control.control_id, "near")))}


def test_control_hamming_edges_equal_the_reference_restricted_to_controls() -> None:
    rng = np.random.default_rng(11)

    def rand():
        return "".join(rng.choice(list("ACGT"), 81))

    def mutate(seq, k):
        s = list(seq)
        for i in rng.choice(81, k, replace=False):
            s[i] = next(b for b in "ACGT" if b != s[i])
        return "".join(s)

    controls = [GroupingRecord(f"c{i}", rand(), 0, f"c{i}") for i in range(40)]
    natives = [GroupingRecord(f"n{i}", rand(), i % 2, f"n{i}") for i in range(200)]
    for i, c in enumerate(controls[:20]):  # planted neighbours at the threshold and just above, both strands
        k = (16, 17, 5, 0)[i % 4]
        seq = mutate(c.sequence, k)
        natives.append(GroupingRecord(f"m{i}", reverse_complement(seq) if i % 3 else seq, 1, f"m{i}"))
    natives.append(GroupingRecord("twin", controls[30].sequence, 0, "twin"))
    natives.append(GroupingRecord("cc", mutate(controls[31].sequence, 3), 0, "cc"))
    natives += [GroupingRecord("x1", "A" * 81, 0, "x1"), GroupingRecord("x2", "A" * 80 + "C", 0, "x2")]  # native pair
    controls.append(GroupingRecord("c-dup", mutate(controls[0].sequence, 2), 0, "c-dup"))  # control-control pair
    ids = {c.record_id for c in controls}
    reference = {e for e in hamming_edges([*natives, *controls], 0.2) if e[0] in ids or e[1] in ids}
    fast = control_hamming_edges(controls, natives, 0.2, device="cpu")
    assert fast == reference
    assert len(reference) >= 15 and tuple(sorted(("x1", "x2"))) not in fast


def test_alignment_runs_on_aliases_and_maps_edges_back() -> None:
    records = [GroupingRecord("ipro-mp/Benchmark Dataset/a 1", "A" * 81, 1, "x"),
               GroupingRecord("ipro-mp/Benchmark Dataset/b 2", "C" * 81, 0, "y")]

    def search(alias):
        assert [a.record_id for a in alias] == ["r0", "r1"]
        return {("r1", "r0")}

    assert aliased_alignment_edges(records, search) == {("ipro-mp/Benchmark Dataset/a 1", "ipro-mp/Benchmark Dataset/b 2")}


def test_entry_point_refuses_to_run_while_gates_are_closed(tmp_path) -> None:
    root = Path(__file__).resolve().parents[1]
    text = (root / "configs/recon_genomic_build_v1.yaml").read_text(encoding="utf-8")
    closed = tmp_path / "closed.yaml"
    closed.write_text(text.replace("construction_enabled: true", "construction_enabled: false"), encoding="utf-8")
    result = subprocess.run([sys.executable, "scripts/build_recon_genomic_v1.py", "--mmseqs", "missing",
                             "--config", str(closed)],
                            cwd=root, capture_output=True, text=True, check=False,
                            env={**os.environ, "PYTHONPATH": str(root / "src")})
    assert result.returncode != 0 and "execution gates closed" in result.stderr
    assert "construction_enabled" in result.stderr


# ---- build config v2 options (F-199, R-206) ----

def test_replacement_targets_take_one_side_of_a_control_edge_blind_to_partition() -> None:
    a, b, c = control_id("p1"), control_id("p2"), control_id("p3")
    partition = {a: "test", b: "train:0", c: "train:1", "n": "train:0", "m": "test"}
    targets = replacement_targets(partition, [a, b, c], [(a, b), (c, "n"), ("n", "m")], seed=20261114)
    assert c in targets  # an edge to a native always replaces the control
    assert len(targets & {a, b}) == 1  # one side of the control-control edge
    swapped = {**partition, a: "train:0", b: "test"}
    assert replacement_targets(swapped, [a, b, c], [(a, b), (c, "n")], seed=20261114) == targets
    assert replacement_targets({a: "test", b: "test"}, [a, b], [(a, b)], seed=1) == set()  # same partition


def test_kmer_family_starts_match_a_brute_force_search_on_both_strands() -> None:
    rng = np.random.default_rng(5)
    unit = "".join(rng.choice(list("ACGT"), 120))
    left, mid, right = ("".join(rng.choice(list("ACGT"), n)) for n in (700, 900, 600))
    contig = left + unit + mid + reverse_complement(unit) + right
    k, w = 21, 81
    index = KmerIndex(contig, k)
    start = 700 + 10  # a window inside the first copy

    def canon(s):
        return min(s, reverse_complement(s))

    own = {canon(contig[start + i:start + i + k]) for i in range(w - k + 1)}
    brute = {s for s in range(len(contig) - w + 1)
             if own & {canon(contig[s + i:s + i + k]) for i in range(w - k + 1)}}
    found = index.family_starts(start, w)
    assert found == brute
    second = 700 + 120 + 900
    assert any(second - w < s < second + 120 for s in found)  # the reverse-complement copy is banned
    assert all(abs(s - start) < 200 or second - w < s < second + 120 for s in found)


def test_one_side_rule_replaces_a_single_control_of_a_linked_pair() -> None:
    first = {p.positive.record_id: p.control_start for p in _build(lambda pairs: []).pairs}

    def edges(pairs):
        now = {p.positive.record_id: p.control_start for p in pairs}
        both = now["p1"] == first["p1"] and now["p2"] == first["p2"]
        return [(control_id("p1"), control_id("p2"))] if both else []

    two = _build(edges)
    one = _build(edges, one_side=True)
    assert two.replacements == 2 and one.replacements == 1 and one.rounds == 2
    moved = [p.positive.record_id for p in one.pairs if p.control_start != first[p.positive.record_id]]
    assert len(moved) == 1 and moved[0] in {"p1", "p2"}


def test_family_ban_moves_the_next_control_to_another_family() -> None:
    first = {p.positive.record_id: p for p in _build(lambda pairs: []).pairs}
    replaced = first["p1"].control_start

    def edges(pairs):
        return [(control_id("p1"), "n2")] if any(
            p.positive.record_id == "p1" and p.control_start == replaced for p in pairs) else []

    build = _build(edges, one_side=True, family_kmer=21, max_replacements=50)
    new = {p.positive.record_id: p for p in build.pairs}["p1"]
    k = 21

    def kmers(s):
        return {min(s[i:i + k], reverse_complement(s[i:i + k])) for i in range(len(s) - k + 1)}

    old_window = CONTIG[replaced:replaced + 81]
    assert new.control_start != replaced and not kmers(old_window) & kmers(CONTIG[new.control_start:new.control_start + 81])
    assert build.replacement_log[0]["family_banned_starts"] >= 1 and new.replacements == 1


def test_replacement_cap_excludes_a_positive_that_stays_linked() -> None:
    build = _build(lambda pairs: [(control_id("p1"), "n2")] if any(p.positive.record_id == "p1" for p in pairs) else [],
                   one_side=True, family_kmer=21, max_replacements=2)
    assert build.excluded == {"p1": "replacement_cap_reached"}
    assert {p.positive.record_id for p in build.pairs} == {"p2", "p3"}
    assert build.rounds == 4 and build.replacements == 2


def test_dataset_identity_forbids_a_control_already_chosen_on_another_contig() -> None:
    # Two identical replicons whose only admissible window is the same sequence (F-201).
    window = CONTIG[:81]
    swap = window.replace("A", "T", 1)  # same GC count, not a positive
    contig = window + CONTIG[81:300] + swap
    genome = {"a": contig, "b": contig}
    positives = [ReconPositive(f"p{c}", window_sequence(genome, c, 60, "+"), c, 60, "+", f"g{c}", "train:0", "declared_only")
                 for c in ("a", "b")]
    partition = {p.record_id: p.partition for p in positives}
    common = dict(seed=20261114, radius=100, max_gc=4, one_side=True, family_kmer=21, max_replacements=50)
    blocked = {"a": [(150, 300)], "b": [(150, 300)]}
    exclusion = {"a": [60], "b": [60]}
    contig_only = build_pairs(genome, positives, exclusion, blocked, partition, lambda pairs: [], **common)
    assert [p.control_sequence for p in contig_only.pairs] == [swap, swap]  # build config v2 behaviour
    dataset = build_pairs(genome, positives, exclusion, blocked, partition, lambda pairs: [], dataset_identity=True, **common)
    assert [p.positive.record_id for p in dataset.pairs] == ["pa"]
    assert dataset.excluded == {"pb": "no_admissible_control"}


def test_entry_point_maps_the_control_identity_scope() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from build_recon_genomic_v1 import v2_rules

    base = {"replacement_side": "one_side_x", "family_ban_kmer": 21, "max_replacements_per_positive": 50}
    assert v2_rules(base)["dataset_identity"] is False
    assert v2_rules({**base, "control_identity_scope": "dataset"})["dataset_identity"] is True
    with pytest.raises(SystemExit):
        v2_rules({**base, "control_identity_scope": "genome"})
