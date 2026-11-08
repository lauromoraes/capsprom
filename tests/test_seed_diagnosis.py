import random

from capsprom.data.exact_mapping import reverse_complement
from capsprom.data.genome_scan import ExactScanner, encode
from capsprom.data.seed_diagnosis import classify, seed_offsets


def _diagnose(record, genome, k=8, cap=None):
    offsets = seed_offsets(len(record), k)
    seeds = {o: record[o : o + k] for o in offsets}
    scanner = ExactScanner(set(seeds.values()), k=k, max_hits=cap)
    scanner.scan("c", encode(genome))
    hits = {o: scanner.loci(s) for o, s in seeds.items()}
    repetitive = {o for o, s in seeds.items() if s in scanner.truncated}
    return classify(len(record), hits, repetitive, k=k, tolerance=2)


def test_seed_offsets_cover_the_record():
    assert seed_offsets(251) == [0, 32, 64, 96, 128, 160, 192, 219]
    assert seed_offsets(64) == [0, 32]


def test_divergent_copy_on_both_strands():
    rng = random.Random(1)
    genome = "".join(rng.choice("ACGT") for _ in range(2000))
    record = genome[500:540]
    mutated = record[:12] + ("A" if record[12] != "A" else "C") + record[13:]
    result = _diagnose(mutated, genome)
    assert result["category"] == "colinear_partial" and result["best_place"] == ("c", "+", 500)
    reverse = _diagnose(reverse_complement(mutated), genome)
    assert reverse["category"] == "colinear_partial" and reverse["best_place"] == ("c", "-", 500)


def test_absent_and_repeat_only():
    rng = random.Random(2)
    genome = "".join(rng.choice("ACGT") for _ in range(2000))
    foreign = "".join(rng.choice("ACGT") for _ in range(40))
    assert _diagnose(foreign, genome)["category"] == "no_seed_hit"
    repeat = "ACGTTGCA"
    genome2 = repeat * 20 + genome
    record = repeat + foreign[8:]
    assert _diagnose(record, genome2, cap=5)["category"] == "repeat_seeds_only"
