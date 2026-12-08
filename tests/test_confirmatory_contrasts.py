from pathlib import Path

import pytest
import yaml

from capsprom.confirmatory_contrasts import contrast, dataset_clusters, run

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/confirmatory_contrasts_v1.yaml"
SEEDS = [13, 29, 42, 71, 101, 137, 173, 211, 251, 293]
UNCERTAINTY = {"minimum_clusters": 10, "confidence": 0.95, "resamples": 200, "seed": 1}


def _contract() -> dict:
    return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))


def test_primary_datasets_fall_in_24_clusters() -> None:
    clusters, primary = dataset_clusters(_contract(), ROOT)
    assert len(clusters) == 36 and len(primary) == 30
    assert len({clusters[d] for d in primary}) == 24


def test_deterministic_baseline_is_subtracted_from_every_seed() -> None:
    clusters, primary = dataset_clusters(_contract(), ROOT)
    a = {d: {s: 0.6 + s / 1000 for s in SEEDS} for d in primary}
    single = {d: {42: 0.5} for d in primary}
    spec = {"experiment": "E5", "thesis_experiment": "Exp 4", "family": "f", "model_a": "a", "model_b": "b", "alpha": 0.0167}
    out = contrast("e5", spec, {"a": a, "b": single}, clusters, primary, SEEDS, UNCERTAINTY)
    # median over seeds of 0.1 + seed/1000 for the ten run seeds
    assert out["dataset_effects"][primary[0]] == pytest.approx(0.1 + (101 + 137) / 2000)
    assert out["summary"]["wins"] == 24 and out["rejected"] is True


def test_a_missing_seed_is_refused() -> None:
    clusters, primary = dataset_clusters(_contract(), ROOT)
    a = {d: {s: 0.6 for s in SEEDS} for d in primary}
    b = {d: {s: 0.5 for s in SEEDS[:-1]} for d in primary}
    spec = {"experiment": "E3", "thesis_experiment": "Exp 2", "family": "f", "model_a": "a", "model_b": "b", "alpha": 0.025}
    with pytest.raises(ValueError, match="lacks run seeds"):
        contrast("e3", spec, {"a": a, "b": b}, clusters, primary, SEEDS, UNCERTAINTY)


def test_closed_gate_without_release_is_refused() -> None:
    assert _contract()["execution_gates"]["confirmatory_ranking_enabled"] is False
    with pytest.raises(ValueError, match="no release"):
        run(CONTRACT, ROOT, None)


def test_release_opens_only_the_ranking_gate_of_this_contract() -> None:
    from capsprom.data.loading import sha256_file
    from capsprom.recon_global import check_release

    release = ROOT / "configs/confirmatory_contrasts_v1_release_v1.yaml"
    check_release(release, "contract_sha256", sha256_file(CONTRACT), "confirmatory_ranking_enabled")
