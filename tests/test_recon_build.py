import numpy as np
import pytest

from capsprom.data.recon_build import ReconPositive, build_pairs, control_id, pair_rows, resolve_loci
from capsprom.data.recon_capacity import window_sequence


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
