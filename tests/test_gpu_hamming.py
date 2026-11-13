import random

import pytest

from capsprom.data.gpu_hamming import cross_group_hamming_pairs
from capsprom.data.homology_grouping import GroupingRecord, hamming_edges


def _mutate(rng: random.Random, sequence: str, count: int) -> str:
    chars = list(sequence)
    for position in rng.sample(range(len(chars)), count):
        chars[position] = rng.choice([b for b in "ACGT" if b != chars[position]])
    return "".join(chars)


def _reverse_complement(sequence: str) -> str:
    return sequence.translate(str.maketrans("ACGT", "TGCA"))[::-1]


def _fixture() -> tuple[list[str], list[int]]:
    rng = random.Random(7)
    sequences, groups = [], []
    for group in range(4):
        for _ in range(30):
            sequences.append("".join(rng.choice("ACGT") for _ in range(81)))
            groups.append(group)
    for distance in (0, 15, 16, 17):
        base = sequences[rng.randrange(30)]
        sequences.append(_mutate(rng, base, distance))
        groups.append(1)
        sequences.append(_reverse_complement(_mutate(rng, base, distance)))
        groups.append(2)
    return sequences, groups


def _pairs(sequences, groups, **kwargs):
    rows = [p for *_, block in cross_group_hamming_pairs(sequences, groups, 16, device="cpu", **kwargs) for p in block]
    return {(int(i), int(j)): int(d) for i, j, d in rows}


def test_matches_reference_cross_group_edges() -> None:
    sequences, groups = _fixture()
    records = [GroupingRecord(f"r{i:04d}", s, 0, f"r{i:04d}") for i, s in enumerate(sequences)]
    reference = {
        tuple(sorted((int(a[1:]), int(b[1:]))))
        for a, b in hamming_edges(records)
        if groups[int(a[1:])] != groups[int(b[1:])]
    }
    found = _pairs(sequences, groups, block=17)
    assert set(found) == reference
    assert reference  # the fixture contains cross-group pairs at distance 0, 15, and 16
    assert max(found.values()) <= 16


def test_distance_is_strand_minimum_and_resumable_blocks_agree() -> None:
    sequences, groups = _fixture()
    whole = _pairs(sequences, groups, block=1000)
    split = _pairs(sequences, groups, block=10, row_start=0, row_stop=60) | _pairs(sequences, groups, block=10, row_start=60)
    assert whole == split
    for (i, j), distance in whole.items():
        forward = sum(a != b for a, b in zip(sequences[i], sequences[j]))
        reverse = sum(a != b for a, b in zip(sequences[i], _reverse_complement(sequences[j])))
        assert distance == min(forward, reverse)


def test_rejects_non_acgt_and_unequal_lengths() -> None:
    with pytest.raises(ValueError):
        list(cross_group_hamming_pairs(["ACGN", "ACGT"], [0, 1], 1, device="cpu"))
    with pytest.raises(ValueError):
        list(cross_group_hamming_pairs(["ACG", "ACGT"], [0, 1], 1, device="cpu"))
