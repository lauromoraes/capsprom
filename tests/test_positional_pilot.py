"""Positional-feature pilot: contract pins and closed gates, encoder, and runner on synthetic data."""

import csv
import dataclasses
import hashlib
import json
import re
import random
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import positional_pilot as pf
from capsprom.features import KmerFrequencyEncoder, build_feature_set_from_mapping

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/positional_classical_features_pilot_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
PATH_V2 = ROOT / "configs/positional_classical_features_pilot_v2.yaml"
CONTRACT_V2 = yaml.safe_load(PATH_V2.read_text(encoding="utf-8"))
PATH_V3 = ROOT / "configs/positional_classical_features_pilot_v3.yaml"
CONTRACT_V3 = yaml.safe_load(PATH_V3.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_contract_loads_with_the_g0_input_and_grids():
    pilot = pf.load_pilot(PATH, ROOT)  # checks every inherited pin
    v1, v2 = (yaml.safe_load((ROOT / f"configs/g0_local_grid_{v}.yaml").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    assert pilot.arms["PF0"] == v2["features"]
    assert CONTRACT["models"]["logistic_regression"]["grid"] == v2["models"]["logistic_regression"]["grid"]
    assert CONTRACT["models"]["xgboost"]["grid"] == v1["models"]["xgboost"]["grid"]
    for family, source in (("logistic_regression", v2), ("xgboost", v1)):
        assert pilot.fixed[family] == source["models"][family]["fixed"]
    trials = pf._new_ledger(pilot, None)["trials"]
    assert len(trials) * 5 == CONTRACT["cost"]["fits"] == 2160
    assert not any("test.csv" in f for c in pilot.datasets.values() for files in c.values() for f in files.values())


def test_only_a_release_for_this_contract_opens_the_grid(tmp_path):
    assert CONTRACT["execution_gates"][pf.GATE] is False
    with pytest.raises(ValueError, match="closed"):
        pf.gate(PATH, None)
    release = tmp_path / "release.yaml"
    for sha, ok in ((_sha(PATH), True), ("0" * 64, False)):
        release.write_text(yaml.safe_dump({"scope": {"pilot_contract_sha256": sha}, "execution_gates": {pf.GATE: True}}))
        if ok:
            assert pf.gate(PATH, release) == _sha(release)
        else:
            with pytest.raises(ValueError, match="different contract"):
                pf.gate(PATH, release)


def test_the_grid_release_pins_the_contract_and_opens_only_the_grid(tmp_path):
    path = ROOT / "configs/positional_classical_features_pilot_v1_grid_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("pilot_contract", "orig_materialization_record", "recon_materialization_record"):
        assert _sha(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    assert list(release["execution_gates"]) == [pf.GATE]
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            pf.gate(PATH, path)
    release["execution_gates"][pf.GATE] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert pf.gate(PATH, opened)


def test_arm_sizes_and_sub_windows():
    sequence = "".join(random.Random(0).choice("ACGT") for _ in range(81))
    for arm in CONTRACT["arms"].values():
        assert len(build_feature_set_from_mapping(arm["features"]).encode(sequence).as_flat_vector()) == arm["values"]
    whole = KmerFrequencyEncoder(3).encode(sequence).values
    assert KmerFrequencyEncoder(3, window_size=81).encode(sequence).values == whole
    windows = KmerFrequencyEncoder(3, window_size=17, step=8).encode(sequence).values
    assert windows[64:128] == KmerFrequencyEncoder(3).encode(sequence[8:25]).values
    with pytest.raises(ValueError, match="cover"):
        KmerFrequencyEncoder(3, window_size=17, step=9).encode(sequence)


def _write(root: Path, name: str, rows: list[tuple[str, int, int]]) -> dict[str, str]:
    train, folds = root / f"{name}-train.csv", root / f"{name}.folds.csv"
    with train.open("w", newline="") as t, folds.open("w", newline="") as f:
        tw, fw = csv.writer(t), csv.writer(f)
        tw.writerow(["record_id", "sequence", "label"])
        fw.writerow(["row_id", "label", "fold"])
        for i, (sequence, label, fold) in enumerate(rows, start=1):
            tw.writerow([i, sequence, label])
            fw.writerow([f"row-{i:09d}", label, fold])
    return {"identity": name, "train_path": train.name, "train_sha256": _sha(train),
            "fold_manifest": folds.name, "fold_manifest_sha256": _sha(folds)}  # fmt: skip


def _pilot(root: Path) -> pf.Pilot:
    """Same base composition in both classes; only the position of an A-tract differs."""

    rng = random.Random(1)

    def row(label: int) -> str:
        noise = "".join(rng.choice("CGT") for _ in range(57))
        at = 10 if label else 40
        return noise[:at] + "AAAAAA" + "".join(rng.choice("ACGT") for _ in range(18)) + noise[at:]

    datasets = {}
    for d in ("d1", "d2", "d3"):
        positives = [(row(1), 1, i % 5) for i in range(40)]
        datasets[d] = {
            pf.ORIG: _write(root, f"{d}.orig", [*positives, *((row(0), 0, i % 5) for i in range(40))]),
            pf.RECON: _write(root, f"{d}.recon", [*positives[:35], *((row(0), 0, i % 5) for i in range(35))]),
        }
    models = {"logistic_regression": {"grid": {"C": [0.01, 1]}},
              "xgboost": {"grid": {"max_depth": [2], "n_estimators": [10], "learning_rate": [0.1]}}}  # fmt: skip
    fixed = {**{f: CONTRACT["models"][f]["fixed"] for f in pf.FAMILIES}}
    return pf.Pilot(
        contract_sha256="c" * 64, datasets=datasets, arms={a: v["features"] for a, v in CONTRACT["arms"].items()},
        reference_arm="PF0", contrasts=(("P1_P2", "PF1", "PF0"),), delta=0.01, minimum_gap=0.01,
        configs=tuple(pf.grid_configurations(models)),
        fixed={**fixed, "xgboost": {**fixed["xgboost"], "n_jobs": 1}}, output_root=root / "out", root=root,
    )  # fmt: skip


def test_grid_resumes_and_the_report_reads_position(tmp_path):
    pilot = _pilot(tmp_path)
    assert pf.run_grid(pilot, max_fits=7)["fits_completed"] == 7
    with pytest.raises(ValueError, match="not complete"):
        pf.report(pilot, {}, {})
    ledger = pf.run_grid(dataclasses.replace(pilot, _cache={}))
    assert ledger["fits_completed"] == 3 * 2 * 4 * 3 * 5
    reference = {"trials": [{**t, "dataset": pilot.datasets[t["dataset"]][pf.ORIG]["identity"]}
                            for t in ledger["trials"] if t["arm"] == "PF0" and t["condition"] == pf.ORIG]}  # fmt: skip
    references = dict.fromkeys(pf.FAMILIES, reference)
    jobs = [{"dataset": f"{d}.orig", "seed": s, "fold": k, "stage": "inner_fold", "status": "completed",
             "best_validation_mcc": 1.0} for d in pilot.datasets for s in (1, 2, 3) for k in range(5)]  # fmt: skip
    network = {"N": {"jobs": [*jobs, {"stage": "final_fit", "status": "completed"}]}}
    result = pf.report(pilot, references, network)
    assert result["reference_trials_reproduced"] == 3 * 3
    contrast = next(c for c in result["contrasts"] if c["family"] == "logistic_regression" and c["condition"] == pf.RECON)
    assert contrast["helps"] and all(v["mcc_gain"] > 0.1 for v in contrast["datasets"].values())
    assert len(result["transfer"]) == 2 * 3 * 4 and all(0 <= g["share"] for g in result["gap_share"] if g["share"])
    changed = json.loads(json.dumps(reference))
    changed["trials"][0]["folds"]["0"]["mcc"] += 1e-9
    with pytest.raises(ValueError, match="does not reproduce"):
        pf.report(pilot, dict.fromkeys(pf.FAMILIES, changed), network)


def test_the_reference_check_skips_configurations_the_g0_grid_never_ran(tmp_path):
    """A grid wider than the G0 one still reproduces every G0 trial it shares (stage 3)."""

    pilot = _pilot(tmp_path)
    ledger = pf.run_grid(pilot)
    mine = [{**t, "dataset": pilot.datasets[t["dataset"]][pf.ORIG]["identity"]}
            for t in ledger["trials"] if t["arm"] == "PF0" and t["condition"] == pf.ORIG]  # fmt: skip
    assert len({t["config"] for t in mine}) == 3  # the stub grid: two penalties and one xgboost cell

    narrower = [t for t in mine if t["params"].get("C") != 1]  # as if G0 had never run C=1
    references = dict.fromkeys(pf.FAMILIES, {"trials": narrower})
    assert pf.check_reference(pilot, ledger, references) == len(narrower) == 3 * 2

    wider = [*mine, {**mine[0], "params": {"C": 7}, "config": "99-logistic_regression-C=7"}]
    with pytest.raises(ValueError, match="unevenly"):  # one dataset carrying a configuration the others lack
        pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": wider}))

    short = {"trials": [t for t in ledger["trials"]  # the grid itself missing a trial the reference holds
                        if not (t["arm"] == "PF0" and t["condition"] == pf.ORIG and t["params"].get("C") == 1)]}
    with pytest.raises(ValueError, match="covers"):
        pf.check_reference(pilot, short, dict.fromkeys(pf.FAMILIES, {"trials": mine}))

    changed = json.loads(json.dumps(narrower))
    changed[0]["folds"]["0"]["mcc"] += 1e-9  # a shared configuration still has to match exactly
    with pytest.raises(ValueError, match="does not reproduce"):
        pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": changed}))


def test_the_reference_check_refuses_a_reference_that_does_not_cover_the_pilot(tmp_path):
    """The obligation is this pilot's own datasets and families, not whatever the ledgers hold."""

    pilot = _pilot(tmp_path)
    ledger = pf.run_grid(pilot)
    mine = [{**t, "dataset": pilot.datasets[t["dataset"]][pf.ORIG]["identity"]}
            for t in ledger["trials"] if t["arm"] == "PF0" and t["condition"] == pf.ORIG]  # fmt: skip
    assert pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": mine})) == 3 * 3

    without_one = [t for t in mine if not t["dataset"].startswith("d3")]
    with pytest.raises(ValueError, match="do not cover"):  # a pilot dataset the G0 grid never ran
        pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": without_one}))

    with pytest.raises(ValueError, match="do not cover"):  # a family missing from report_inputs
        pf.check_reference(pilot, ledger, {"logistic_regression": {"trials": mine}})

    one_family = [t for t in mine if not (t["dataset"].startswith("d3") and t["family"] == "xgboost")]
    with pytest.raises(ValueError, match="do not cover"):  # covered for one family of one dataset only
        pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": one_family}))

    one_trial = [t for t in mine if not (t["dataset"].startswith("d3") and t["params"].get("C") == 1)]
    with pytest.raises(ValueError, match="unevenly"):  # a single reference trial absent shrinks nothing
        pf.check_reference(pilot, ledger, dict.fromkeys(pf.FAMILIES, {"trials": one_trial}))


def test_shared_rows_refuses_a_fold_mismatch_and_a_training_row():
    def panel(*rows):
        return pf.Panel(tuple(r[0] for r in rows), np.asarray([r[1] for r in rows]), np.asarray([r[2] for r in rows]))

    orig = panel(("AA", 1, 0), ("AC", 1, 1), ("GG", 0, 0))
    assert pf.shared_rows(orig, panel(("AA", 1, 0), ("TT", 0, 0))).tolist() == [True, False, True]
    with pytest.raises(ValueError, match="another fold"):
        pf.shared_rows(orig, panel(("AA", 1, 1)))
    with pytest.raises(ValueError, match="training row"):
        pf.shared_rows(orig, panel(("AA", 1, 0), ("GG", 0, 1)))


def test_the_configuration_is_chosen_without_the_fold_it_is_read_on():
    def trial(c, index, scores):
        return {"family": "logistic_regression", "config": f"C={c}", "params": {"C": c}, "index": index,
                "folds": {str(k): {"mcc": s} for k, s in enumerate(scores)}}  # fmt: skip

    low, high = trial(0.1, 0, [0.5] * 5), trial(1, 1, [1.0, 0.4, 0.4, 0.4, 0.4])
    picked = pf.cross_fitted([high, low])
    assert picked[0]["mcc"] == 0.5  # the best fold-0 score is not what chooses on fold 0
    assert picked[1]["config"] == "C=1"
    assert {p["config"] for p in pf.cross_fitted([trial(1, 1, [0.5] * 5), low])} == {"C=0.1"}


def test_pilot_rule():
    assert pf.pilot_rule([0.02, 0.01, -0.01], 0.01)
    assert not pf.pilot_rule([0.02, 0.02, -0.02], 0.01)
    assert not pf.pilot_rule([0.5, 0.0, 0.0], 0.01)


def test_the_stage_2_contract_covers_the_36_datasets_in_24_primary_clusters():
    pilot = pf.load_pilot(PATH_V2, ROOT)  # checks every inherited pin
    assert pilot.rule == "clusters" and len(pilot.datasets) == 36
    assert CONTRACT_V2["arms"] == CONTRACT["arms"] and CONTRACT_V2["models"] == CONTRACT["models"]
    primary = {c for d, c in pilot.clusters.items() if pilot.scopes[d] == "primary"}
    assert len(primary) == 24 and sum(s == "primary" for s in pilot.scopes.values()) == 30
    for dataset in CONTRACT["datasets"]:  # the trio stays in, with the same identities
        assert dataset["identities"] == next(e for e in CONTRACT_V2["datasets"] if e["name"] == dataset["name"])["identities"]
    assert len(pf._new_ledger(pilot, None)["trials"]) * 5 == CONTRACT_V2["cost"]["fits"] == 25920
    assert not any("test.csv" in f for c in pilot.datasets.values() for files in c.values() for f in files.values())
    assert CONTRACT_V2["execution_gates"]["full_grid_enabled"] is False
    with pytest.raises(ValueError, match="closed"):
        pf.gate(PATH_V2, None)  # the contract names its own gate, so v1's release cannot open it


def test_the_stage_2_grid_release_pins_the_contract_and_opens_only_its_grid(tmp_path):
    path = ROOT / "configs/positional_classical_features_pilot_v2_grid_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("pilot_contract", "orig_materialization_record", "recon_materialization_record"):
        assert _sha(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    assert list(release["execution_gates"]) == ["full_grid_enabled"]
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            pf.gate(PATH_V2, path)
    release["execution_gates"]["full_grid_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert pf.gate(PATH_V2, opened)
    with pytest.raises(ValueError, match="different contract"):
        pf.gate(PATH, opened)  # the stage 1 contract is not in this release's scope


def test_the_stage_3_contract_only_widens_the_grid():
    pilot = pf.load_pilot(PATH_V3, ROOT)  # checks every inherited pin
    for key in ("inherits", "conditions", "source_negatives", "datasets", "partitions", "arms",
                "selection", "readings", "report_inputs"):  # fmt: skip
        assert CONTRACT_V3[key] == CONTRACT_V2[key], key  # stage 3 changes the grid and nothing else
    for family in pf.FAMILIES:  # what is fitted, as opposed to what is searched, is untouched
        for key in ("fixed", "preprocessing"):
            assert CONTRACT_V3["models"][family][key] == CONTRACT_V2["models"][family][key], (family, key)
    for key in ("output_root", "tracking_uri"):  # a new contract needs a new state path
        assert "_v3/" in CONTRACT_V3["execution"][key]
        assert CONTRACT_V3["execution"][key] != CONTRACT_V2["execution"][key], key
    assert CONTRACT_V3["execution"]["gate"] == CONTRACT_V2["execution"]["gate"] == "full_grid_enabled"
    v2_lr = CONTRACT_V2["models"]["logistic_regression"]["grid"]["C"]
    v3_lr = CONTRACT_V3["models"]["logistic_regression"]["grid"]["C"]
    assert set(v2_lr) < set(v3_lr) and sorted(set(v3_lr) - set(v2_lr)) == [1e-06, 1e-05]
    v2_x, v3_x = (c["models"]["xgboost"]["grid"] for c in (CONTRACT_V2, CONTRACT_V3))
    assert set(v2_x["max_depth"]) < set(v3_x["max_depth"]) and sorted(set(v3_x["max_depth"]) - set(v2_x["max_depth"])) == [8]
    assert set(v2_x["n_estimators"]) < set(v3_x["n_estimators"]) and sorted(set(v3_x["n_estimators"]) - set(v2_x["n_estimators"])) == [1000]
    assert v3_x["learning_rate"] == v2_x["learning_rate"]
    assert {c.family for c in pilot.configs} == {"logistic_regression", "xgboost"}
    assert len(pilot.configs) == len(v3_lr) + len(v3_x["max_depth"]) * len(v3_x["n_estimators"]) * len(v3_x["learning_rate"]) == 32
    shared = {(c.family, tuple(sorted(c.params.items()))) for c in pf.grid_configurations(CONTRACT_V2["models"])}
    assert shared < {(c.family, tuple(sorted(c.params.items()))) for c in pilot.configs}  # every stage 2 configuration is still in
    assert len(pf._new_ledger(pilot, None)["trials"]) * 5 == CONTRACT_V3["cost"]["fits"] == 46080
    assert not any("test.csv" in f for c in pilot.datasets.values() for files in c.values() for f in files.values())
    assert CONTRACT_V3["study"]["confirmatory_use_enabled"] is False
    assert CONTRACT_V3["study"]["approved_on"] == '2026-12-16' and CONTRACT_V3["execution_gates"] == {
        "owner_study_approval": True, "full_grid_enabled": False}  # approved, and still closed
    assert CONTRACT_V3["study"]["predecessor"]["contract_sha256"] == _sha(PATH_V2)
    with pytest.raises(ValueError, match="closed"):
        pf.gate(PATH_V3, None)  # the approval does not open the gate; only a release does


def test_the_stage_3_grid_release_is_authorized_and_pins_the_contract(tmp_path):
    path = ROOT / "configs/positional_classical_features_pilot_v3_grid_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("pilot_contract", "orig_materialization_record", "recon_materialization_record"):
        assert _sha(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    assert scope["pilot_contract"] == "configs/positional_classical_features_pilot_v3.yaml"
    assert scope["maximum_fits"].startswith(f"{CONTRACT_V3['cost']['fits']} ")  # the bound follows the contract
    assert list(release["execution_gates"]) == ["full_grid_enabled"]
    assert release["release"]["status"] == "authorized"
    assert release["release"]["authorized_on"] == "2026-12-17"
    assert release["execution_gates"]["full_grid_enabled"] is True
    assert re.search(r"commit [0-9a-f]{40}", scope["code"])  # the code pin is filled, not the placeholder
    assert pf.gate(PATH_V3, path)
    for other in (PATH, PATH_V2):
        with pytest.raises(ValueError, match="different contract"):
            pf.gate(other, path)  # stages 1 and 2 are not in this release's scope
    release["execution_gates"]["full_grid_enabled"] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        pf.gate(PATH_V3, closed)  # a closed release opens nothing, authorized or not


def test_the_cluster_rule_aggregates_within_clusters_and_leaves_the_sensitivity_ones_out():
    names = [f"d{i}" for i in range(13)]
    bare = pf.Pilot(contract_sha256="c" * 64, datasets={}, arms={}, reference_arm="PF0", contrasts=(),
                    delta=0.01, minimum_gap=0.01, configs=(), fixed={}, output_root=ROOT, root=ROOT)  # fmt: skip
    pilot = dataclasses.replace(
        bare, rule="clusters",
        clusters={**{n: f"c{i}" for i, n in enumerate(names[:12])}, "d12": "c0"},
        scopes={**dict.fromkeys(names[:12], "primary"), "d12": "sensitivity"},
        uncertainty={"confidence": 0.95, "resamples": 2000, "seed": 1, "minimum_clusters": 10},
    )
    gains = {**{n: 0.05 for n in names[:12]}, "d12": -0.9}
    verdict = pf.cluster_rule(pilot, gains)
    assert verdict["helps"] and verdict["cluster_count"] == 12  # the sensitivity dataset joins no cluster
    assert verdict["median_effect"] == 0.05 and verdict["sensitivity_median"] == -0.9
    assert not pf.cluster_rule(pilot, {**gains, **dict.fromkeys(names[:7], 0.0)})["helps"]
    with pytest.raises(ValueError, match="minimum"):
        pf.cluster_rule(dataclasses.replace(pilot, scopes=dict.fromkeys(names, "sensitivity")), gains)


@pytest.mark.skipif(
    not all((ROOT / p["path"]).exists() for k in ("g0_ledgers", "networks") for p in CONTRACT["report_inputs"][k].values()),
    reason="the returned ledgers are not on this machine",
)
def test_report_inputs_match_their_pins_and_cover_the_trio():
    ledgers, networks = pf.read_inputs(PATH, ROOT)
    identities = {d["identities"][pf.ORIG] for d in CONTRACT["datasets"]}
    for family, ledger in ledgers.items():
        assert identities <= {t["dataset"] for t in ledger["trials"] if t["family"] == family}
    for plan in networks.values():
        assert identities <= set(pf.network_scores(plan))
