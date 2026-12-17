"""Stages of the substitution sensitivity (capsprom.substitution_run) on a fake model and fake data."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from capsprom import substitution_run as sr
from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
MOTIF = "TATAAT"


def _seq(rng, promoter):
    s = list(rng.choice(list("ACGT"), size=81))
    if promoter:
        s[48:54] = MOTIF
    return "".join(s)


def _predict(path, config, seed, sequences):
    return np.array([0.2 + 0.7 * sum(a == b for a, b in zip(s[48:54], MOTIF)) / 6 for s in sequences])


def _fake_run(tmp_path, stage_id, *, stored_shift=0.0, fold_mcc=None):
    rng = np.random.default_rng(0)
    seqs = [_seq(rng, i % 2 == 0) for i in range(20)]
    labels = [1 if i % 2 == 0 else 0 for i in range(20)]
    if fold_mcc is None:  # what the fake model reaches unperturbed
        from sklearn.metrics import matthews_corrcoef

        fold_mcc = float(matthews_corrcoef(labels, (_predict(None, None, None, seqs) > 0.5).astype(int)))
    checkpoint = tmp_path / "best.pt"
    checkpoint.write_text("weights")
    digest = sha256_file(checkpoint)
    stage = SimpleNamespace(
        contract_sha256="c" * 64,
        locks={"d1": {"config": {}}},
        final_plan={"jobs": [{"dataset": "d1", "seed": 13, "fold": k, "stage": "inner_fold", "best_validation_mcc": fold_mcc}
                             for k in range(5)]},  # fmt: skip
        checkpoints=lambda d, s, strategy: [(checkpoint, digest)] * (1 if strategy == "A" else 5),
        panels={"d1": ("panel.csv", "sha")},
        output_dir=tmp_path,
    )
    source = sr.Source(stage, _predict, ("d1",))
    contract = yaml.safe_load((ROOT / sr.CONTRACT).read_text(encoding="utf-8"))
    scope = {"stage": stage_id, "seeds": [13], "datasets": ["d1"], "models": {"tuned_capsprom": []},
             "window_length": 6, "repetitions": 3, "mutagenesis": stage_id == "1b",
             "unperturbed_tolerance": 1e-6, "unperturbed_mcc_tolerance": 0.002, "tracking": False}  # fmt: skip
    run = sr.Run(tmp_path, "release", scope, contract, {"tuned_capsprom": [source]}, tmp_path / "out")
    return run, seqs, labels, stored_shift


@pytest.fixture
def patched(monkeypatch):
    def apply(seqs, labels, stored_shift):
        monkeypatch.setattr(sr, "fold_rows", lambda root, contract, d, fold: (seqs, labels, seqs))
        monkeypatch.setattr(sr, "_load", lambda path: {})
        from capsprom import g3_test

        monkeypatch.setattr(g3_test, "read_panel", lambda *a: {"sequence": seqs, "label": labels})
        monkeypatch.setattr(sr, "_stored_scores", lambda source, d, s: _predict(None, None, None, seqs) + stored_shift)
    return apply


def test_stage_1a_scores_the_folds_and_reads_no_test(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1a")
    patched(seqs, labels, shift)
    plan = sr.run_stage(run)
    assert [j["status"] for j in plan["jobs"]] == ["completed"] * 5 and not plan["test_partitions_read"]
    summary = plan["jobs"][0]["summary"]
    assert summary["regional"]["minus_10"] > summary["regional"]["minus_35"] == 0
    assert summary["unperturbed"]["fold_mcc_difference"] == 0
    readout = sr.repetition_readout(run.output_dir, [plan], [2, 3], 1.0)
    first = readout["candidates"][2]
    assert readout["chosen"] == 2 and 0 <= first["pooled_max_se"] <= first["per_job_max_se"]
    assert sr.repetition_readout(run.output_dir, [plan], [2, 3], 0.0)["chosen"] is None
    again = sr.run_stage(run)  # resumable: nothing left to do
    assert again["jobs"] == plan["jobs"]


def test_stage_1a_stops_when_the_unperturbed_fold_mcc_differs(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1a", fold_mcc=0.5)
    patched(seqs, labels, shift)
    with pytest.raises(ValueError, match="unperturbed fold MCC"):
        sr.run_stage(run)


def test_stage_1b_checks_stored_scores_and_writes_mutagenesis(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1b")
    patched(seqs, labels, shift)
    plan = sr.run_stage(run)
    assert plan["test_partitions_read"] and plan["jobs"][0]["fold"] == "final"
    arrays = np.load(tmp_path / "out" / "jobs" / "tuned_capsprom" / "d1" / "seed-13-final" / "profile.npz")
    assert arrays["mutagenesis_mean"].shape == (81,) and arrays["mean"].shape == (76, 3)


def test_stage_1b_stops_when_the_unperturbed_pass_differs(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1b", stored_shift=0.01)
    patched(seqs, labels, shift)
    with pytest.raises(ValueError, match="unperturbed pass"):
        sr.run_stage(run)


def test_a_release_with_its_gate_closed_opens_no_stage(tmp_path):
    release = tmp_path / "release.yaml"
    gates = {g: False for g in yaml.safe_load((ROOT / sr.CONTRACT).read_text(encoding="utf-8"))["execution_gates"]}
    release.write_text(yaml.safe_dump({"scope": {"contract_sha256": sha256_file(ROOT / sr.CONTRACT), "stage": "1a"},
                                       "execution_gates": gates}), encoding="utf-8")  # fmt: skip
    with pytest.raises(ValueError, match="does not open stage_1a_enabled"):
        sr.open_stage(ROOT, release, "1a", "cpu")


def test_shards_split_the_jobs_and_keep_their_own_plans(tmp_path, patched):
    run, seqs, labels, shift = _fake_run(tmp_path, "1a")
    patched(seqs, labels, shift)
    run.scope["tracking"] = True  # each shard writes its own MLflow store
    plans = []
    for index in range(2):
        run.shard = (index, 2)
        plans.append(sr.run_stage(run))
    assert [len(p["jobs"]) for p in plans] == [3, 2]
    assert sorted(j["fold"] for p in plans for j in p["jobs"]) == [0, 1, 2, 3, 4]
    assert sorted(f.name for f in run.output_dir.glob("plan_state*.json")) == [
        "plan_state_shard-0-of-2.json", "plan_state_shard-1-of-2.json"]
    assert len(list(run.output_dir.glob("mlflow_shard-*.db"))) == 2 and all(j["run_id"] for p in plans for j in p["jobs"])
    assert sr.repetition_readout(run.output_dir, plans, [3], 1.0)["chosen"] == 3


def test_descriptive_readout_takes_seed_then_cluster_medians(tmp_path):
    # tuned drops 0.5 at the -10 starts, the other model 0.2; d1 and d2 share a cluster, d3 is sensitivity
    contract = yaml.safe_load((ROOT / sr.CONTRACT).read_text(encoding="utf-8"))
    regions, tss = contract["perturbation"]["arrangement"]["elements"], contract["data"]["tss_index"]
    minus_10 = sr.sub.region_starts(regions["minus_10"], length=6, width=81, tss_index=tss)
    jobs = []
    for model, height in (("tuned_capsprom", 0.5), ("matched_cnn", 0.2)):
        for k, dataset in enumerate(("d1", "d2", "d3")):
            for seed, bump in ((13, 0.0), (29, 0.1), (42, 0.3)):
                drop = np.zeros(76)
                drop[minus_10] = height + bump + 0.01 * k
                folder = tmp_path / "jobs" / model / dataset / f"seed-{seed}-final"
                folder.mkdir(parents=True)
                np.savez(folder / "profile.npz", original_mean=1.0, mean=np.repeat(1 - drop[:, None], 2, axis=1))
                regional = sr.sub.regional_summary(drop, regions, length=6, width=81, tss_index=tss)
                jobs.append({"model": model, "dataset": dataset, "seed": seed, "fold": "final", "status": "completed",
                             "summary": {"regional": regional, "flags": sr.sub.flags(drop, length=6)}})  # fmt: skip
    arguments = dict(clusters={"d1": "c1", "d2": "c1", "d3": "c3"}, primary=["d1", "d2"],
                     comparisons=["tuned_capsprom - matched_cnn"], uncertainty={"confidence": 0.95, "resamples": 50, "seed": 1},
                     length=6, regions=regions, tss_index=tss)  # fmt: skip
    out = sr.descriptive_readout(tmp_path, [{"jobs": jobs}], **arguments)
    tuned = out["models"]["tuned_capsprom"]["minus_10"]
    # seed median is the bump 0.1 run; the cluster median averages d1 (0.60) and d2 (0.61)
    assert tuned["cluster_count"] == 1 and tuned["median_effect"] == pytest.approx(0.605)
    assert tuned["sensitivity_datasets"] == {"d3": pytest.approx(0.62)} and tuned["positive"] == 1
    assert out["models"]["tuned_capsprom"]["minus_35"]["median_effect"] == 0
    assert out["comparisons"]["tuned_capsprom - matched_cnn"]["minus_10"]["median_effect"] == pytest.approx(0.3)
    profile = out["profiles"]["tuned_capsprom"]["d1"]
    assert profile["peak"]["regions"] == ["minus_10"] and profile["peak"]["height"] == pytest.approx(0.6)
    assert profile["min"][minus_10[0]] == pytest.approx(0.5) and profile["max"][minus_10[0]] == pytest.approx(0.8)
    assert out["flagged_jobs"] == []
    jobs[0]["status"] = "pending"
    with pytest.raises(ValueError, match="not complete"):
        sr.descriptive_readout(tmp_path, [{"jobs": jobs}], **arguments)
    jobs[0]["status"] = "completed"
    with pytest.raises(ValueError, match="lacks primary datasets"):
        sr.descriptive_readout(tmp_path, [{"jobs": jobs}], **{**arguments, "primary": ["d1", "d9"]})


def test_stage_1a_release_pins_and_partitions():
    release = yaml.safe_load((ROOT / "configs/substitution_sensitivity_v2_stage_1a_release_v1.yaml").read_text(encoding="utf-8"))
    scope = release["scope"]
    assert scope["contract_sha256"] == sha256_file(ROOT / sr.CONTRACT) and scope["stage"] == "1a"
    assert len(scope["datasets"]) == len(set(scope["datasets"])) == 36 and scope["repetitions"] == 50
    for entries in scope["models"].values():
        for entry in entries:
            assert sha256_file(ROOT / entry["test_release"]) == entry["test_release_sha256"]
    usual, ecoli, bacillus = scope["models"]["cnnprom"]
    assert sorted(usual["datasets"] + ["cnnprom-bacillus-subtilis.orig-common-v1", "cnnprom-ecoli-sigma70.orig-common-v1"]) \
        == sorted(scope["datasets"])
    assert [name for name, open_ in release["execution_gates"].items() if open_] in ([], ["stage_1a_enabled"])
