"""Core of the substitution sensitivity (E11, configs/substitution_sensitivity_v2.yaml) on a synthetic scorer."""

import numpy as np
import pytest

from capsprom import substitution as sub

WIDTH, TSS = 81, 60
MINUS_10 = (-13, -6)  # indices 47 to 54
MOTIF = "TATAAT"


def _sequences(n: int, seed: int = 0) -> list[str]:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        s = list(rng.choice(list("ACGT"), size=WIDTH))
        s[48:54] = MOTIF
        out.append("".join(s))
    return out


def _motif_scorer(sequences):
    """Fraction of the -10 motif present at its place: a model that looks only there."""

    return np.array([sum(a == b for a, b in zip(s[48:54], MOTIF)) / 6 for s in sequences])


def test_window_drop_peaks_on_the_motif_and_is_reproducible():
    seqs = _sequences(40)
    kwargs = dict(length=6, repetitions=5, probabilities=np.full(4, 0.25), key=("d", "m", 13, "final"))
    profile = sub.window_profile(seqs, _motif_scorer, **kwargs)
    drop = sub.relative_drop(profile).mean(axis=1)
    assert drop.shape == (WIDTH - 6 + 1,)
    assert int(np.argmax(drop)) == 48
    assert drop[:40].max() == 0 and drop[60:].max() == 0  # windows away from the motif change nothing
    again = sub.window_profile(seqs, _motif_scorer, **kwargs)
    assert np.array_equal(profile["mean"], again["mean"])  # the seed key fixes every draw
    regional = sub.regional_summary(drop, {"minus_10": MINUS_10, "minus_35": (-36, -29)}, length=6, width=WIDTH,
                                    tss_index=TSS)  # fmt: skip
    assert regional["minus_10"] > 0.3 and regional["minus_35"] == 0
    assert sub.flags(drop, length=6) == {"flat_profile": False, "edge_dominant": False}


def test_repetition_rule_takes_the_smallest_candidate_within_the_limit():
    assert sub.choose_repetitions({10: 0.02, 20: 0.009, 50: 0.004}, 0.01) == 20
    with pytest.raises(ValueError, match="no repetition candidate"):
        sub.choose_repetitions({10: 0.2, 20: 0.1}, 0.01)


def test_per_base_profile_and_region_starts():
    values, coverage = sub.per_base(np.ones(76), 6)
    assert values.shape == (81,) and np.allclose(values, 1)
    assert coverage[0] == 1 and coverage[40] == 6 and coverage[-1] == 1
    starts = sub.region_starts(MINUS_10, length=6, width=WIDTH, tss_index=TSS)
    assert starts == list(range(44, 53))  # overlap of at least 3 of the 6 window bases with 47..54


def test_mutagenesis_hits_only_the_motif_and_rejects_non_acgt():
    seqs = _sequences(5)
    effects = sub.mutagenesis(seqs, _motif_scorer)
    assert effects.shape == (5, WIDTH, 3)
    summary = sub.mutagenesis_summary(effects)
    assert np.allclose(summary["mean"][48:54], 1 / 6) and summary["mean"][:48].max() == 0
    with pytest.raises(ValueError, match="ACGT"):
        sub.mutagenesis(["N" * WIDTH], _motif_scorer)


def test_composition():
    assert np.allclose(sub.composition(["AACG", "TTTT"]), [2 / 8, 1 / 8, 1 / 8, 4 / 8])
