from capsprom.modeling_pilot_v import divergent_exclusions, positive_tss


def test_positive_tss_places_single_loci_and_reports_the_rest():
    loci = {
        "a": [("c1", 100, 181, "+")],
        "b": [("c1", 100, 181, "-")],
        "amb": [("c1", 0, 81, "+"), ("c1", 500, 581, "+")],
    }
    placed, unplaced = positive_tss([("a", 60), ("b", 60), ("amb", 60), ("none", 60)], loci)
    assert placed == {"a": ("c1", 160, "+"), "b": ("c1", 120, "-")}
    assert unplaced == ["amb", "none"]


def test_divergent_exclusions_needs_opposite_strand_same_contig_within_window():
    tss = {
        "p": ("c1", 1000, "+"),
        "q": ("c1", 1018, "-"),  # opposite strand, 18 bp: divergent partner of p
        "same": ("c1", 980, "+"),  # same strand as p, 20 bp away: not a partner; q is 38 bp away
        "far": ("c1", 2000, "+"),
        "far_partner": ("c1", 2026, "-"),  # 26 bp: outside the window
        "other_contig": ("c2", 1000, "+"),
        "edge": ("c1", 5000, "+"),
        "edge_partner": ("c1", 4975, "-"),  # exactly 25 bp: inside
    }
    train = ["p", "same", "far", "other_contig", "edge", "unplaced"]
    assert divergent_exclusions(train, tss) == ["edge", "p"]
    # a partner outside the training rows still excludes; only training positives are listed
    assert divergent_exclusions(["q"], tss) == ["q"]


# ---- runner ---------------------------------------------------------------------------------------

import dataclasses  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from test_modeling_pilot_q import _release  # noqa: E402
from test_modeling_pilot_u import LOCK  # noqa: E402
from test_recon_global import _contract  # noqa: E402

from capsprom.canonical_neural import _canonical_training_config  # noqa: E402
from capsprom.final_fit_pilot import FOLDS  # noqa: E402
from capsprom.modeling_pilot_q import PilotQ, fit_config  # noqa: E402
from capsprom.modeling_pilot_u import adjust_for, reverse_complement  # noqa: E402
from capsprom.modeling_pilot_v import (  # noqa: E402
    augment_rows,
    decide,
    excluded_row_ids,
    prepare_train_for,
    run,
)
from capsprom.models.capsprom import margin_loss  # noqa: E402
from capsprom.neural_training import (  # noqa: E402
    MODEL_ADAPTERS,
    _serializable_contract,
    build_neural_model,
)
from capsprom.recon_global import (  # noqa: E402
    ReconFit,
    config_key,
    materialize_recon_training,
    materialized_files,
    model_contract,
)

RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}


def _engine(tmp_path, **changes):
    base = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, "V1", 42), RULES), 42, tmp_path)
    return dataclasses.replace(adjust_for("U0", 2.0)(base), **changes)


def test_augment_rows_adds_exact_reverse_complements_and_keeps_the_positive_share():
    rows = [("AACG", 1, "r1"), ("GGTA", 1, "r2"), ("TTTT", 0, "r3"), ("CCCC", 0, "r4"), ("ACGT", 0, "r5")]
    out, facts = augment_rows(rows, {"r2"})
    assert out[:5] == [(x, y) for x, y, _ in rows]
    assert out[5:] == [("CGTT", 0)] and reverse_complement("AACG") == "CGTT"
    assert facts == {"rows_added": 1.0, "rows_excluded": 1.0, "training_positive_share": 2 / 6,
                     "negative_class_weight": 3 / 4}  # fmt: skip
    weight = facts["negative_class_weight"]
    assert 2 / (2 + weight * 4) == pytest.approx(2 / 5)  # the loss keeps the share of the rows as given


def test_weighted_margin_loss_and_the_engine_weight_apply_to_training_only(tmp_path):
    labels, scores = torch.tensor([1, 0, 0]), torch.tensor([[0.2, 0.7], [0.1, 0.9], [0.6, 0.3]])
    per_row = [margin_loss(labels[i : i + 1], scores[i : i + 1]) for i in range(3)]
    weights = torch.tensor([1.0, 0.5, 0.5])
    expected = (per_row[0] + 0.5 * per_row[1] + 0.5 * per_row[2]) / 2.0
    assert margin_loss(labels, scores, sample_weights=weights) == pytest.approx(float(expected))
    plain, weighted = _engine(tmp_path), _engine(tmp_path, negative_class_weight=0.5)
    assert "negative_class_weight" not in _serializable_contract(plain)  # earlier state hashes stay valid
    assert _serializable_contract(weighted)["negative_class_weight"] == 0.5
    with pytest.raises(ValueError, match="reconstruction_weight"):
        dataclasses.replace(weighted, reconstruction_weight=0.1)
    torch.manual_seed(0)
    model = build_neural_model(plain)
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (6, 81)), 4).float()
    y = torch.tensor([1, 0, 0, 1, 0, 0])
    loss = MODEL_ADAPTERS[plain.model_name].loss
    model.train()
    with torch.no_grad():
        assert float(loss(model, x, y, weighted)[0]) != pytest.approx(float(loss(model, x, y, plain)[0]))
        model.eval()
        assert float(loss(model, x, y, weighted)[0]) == pytest.approx(float(loss(model, x, y, plain)[0]))


def test_prepare_train_sees_only_the_training_folds_and_is_logged(tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    files = {"d1.recon": materialized_files(yaml.safe_load(contract_path.read_text()), tmp_path, "d1.recon")}
    seen = {}

    def prepare(rows, config):
        seen["rows"] = rows
        return prepare_train_for(set())(rows, config)

    fit = ReconFit("capsprom", tmp_path, tmp_path / "out", files, RULES, seed=42, adjust=adjust_for("U0", 2.0),
                   prepare_train=prepare)  # fmt: skip
    fit(fit_config(LOCK, "V1", 42), "d1.recon", 0)
    from capsprom.canonical_neural import _read_fold_assignments

    folds = _read_fold_assignments(tmp_path / files["d1.recon"]["fold_manifest"])
    assert {folds[r] for _, _, r in seen["rows"]} == set(FOLDS) - {0}
    result = json.loads(next((tmp_path / "out").rglob("result.json")).read_text())
    positives = sum(y for _, y, _ in seen["rows"])
    assert result["rows_added"] == positives and result["rows_excluded"] == 0
    assert result["negative_class_weight"] == pytest.approx((len(seen["rows"]) - positives) / len(seen["rows"]))


def test_excluded_row_ids_names_listed_positives_by_row_number(tmp_path):
    (tmp_path / "train.csv").write_text("record_id,sequence,label\na,AAAA,1\nb,CCCC,0\nc d,GGGG,1\n")  # ids may hold spaces
    (tmp_path / "list.txt").write_text("c d\n")
    assert excluded_row_ids(tmp_path, {"train_path": "train.csv"}, Path("list.txt")) == {"row-000000003"}
    (tmp_path / "list.txt").write_text("b\n")
    with pytest.raises(ValueError, match="not a positive"):
        excluded_row_ids(tmp_path, {"train_path": "train.csv"}, Path("list.txt"))


def _unit(dataset, arm, seed, mcc):
    values = mcc if isinstance(mcc, list) else [mcc] * len(FOLDS)
    return {"key": f"{dataset}--{arm}--s{seed}", "dataset_id": dataset, "arm": arm, "seed": seed,
            "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": v} for k, v in zip(FOLDS, values)}}  # fmt: skip


def test_decide_counts_datasets_with_the_collapse_guard():
    datasets, seeds = ["a", "b", "c"], [42, 43, 44]
    # c: V1 is up by 0.144 on average but has a collapsed fold where V0 has none
    v1 = {"a": 0.62, "b": 0.62, "c": [0.9, 0.9, 0.9, 0.9, 0.02]}
    plan = {"datasets": [{"dataset_id": d} for d in datasets], "checks": [],
            "units": [_unit(d, "V1", s, v1[d]) for d in datasets for s in seeds]
                     + [_unit(d, "V2", s, 0.6) for d in datasets for s in seeds]}  # fmt: skip
    plan_u = {"units": [_unit(d, arm, s, 0.6) for d in datasets for arm in ("U0", "U1") for s in seeds]}
    config = {"decision": {"delta_mcc": 0.01}, "design": {"seeds": seeds}}
    result = decide(plan, plan_u, config)
    rule = result["v1_rule"]
    assert rule["collapse_guard_holds"] == {"a": True, "b": True, "c": False}
    assert rule["datasets_up"] == ["a", "b"] and rule["datasets_down"] == [] and rule["candidate"] is True
    plan["units"] = [u for u in plan["units"] if not (u["dataset_id"] == "b" and u["arm"] == "V1")]
    plan["units"] += [_unit("b", "V1", s, 0.58) for s in seeds]  # b now falls below -delta
    rule = decide(plan, plan_u, config)["v1_rule"]
    assert (rule["datasets_up"], rule["datasets_down"], rule["candidate"]) == (["a"], ["b"], False)
    assert result["v2_vs_v3_secondary"]["candidate"] is False
    assert result["collapses"]["V1/c"] == 3 and result["collapses"]["V0/c"] == 0


class _CheckFit:
    observed = {"best_epoch": 7, "best_validation_mcc": 0.5}

    def __init__(self, pilot, root, plan, unit, output_dir, **_):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, dataset, fold):
        job = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
        job.mkdir(parents=True)
        (job / "result.json").write_text(json.dumps(self.observed))


def test_run_stops_when_an_equivalence_check_differs(tmp_path):
    config = {"execution_gates": {"training_enabled": False}, "design": {"seeds": [42]}}
    pilot = PilotQ(tmp_path / "v.yaml", "f" * 64, config, {"d": LOCK}, tmp_path / "out")
    out = tmp_path / "out"
    out.mkdir()
    checks = [{"key": f"check--d--{arm}--s42", "dataset_id": "d", "arm": arm, "seed": 42, "fold": 0,
               "status": "pending", "expected": {"best_epoch": 7, "best_validation_mcc": 0.5 + (arm == "U1")}}
              for arm in ("U0", "U1")]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "datasets": [{"dataset_id": "d", "lock": LOCK}], "checks": checks,
            "units": [_unit("d", "V1", 42, 0.0) | {"jobs": {"fold0": {"status": "pending"}}}]}  # fmt: skip
    (out / "plan_state.json").write_text(json.dumps(plan))
    release = _release(tmp_path, pilot.sha256)
    with pytest.raises(RuntimeError, match="check--d--U1--s42 failed"):
        run(pilot, None, tmp_path, out, release_path=release, fit_factory=_CheckFit)
    state = json.loads((out / "plan_state.json").read_text())
    assert [c["status"] for c in state["checks"]] == ["passed", "failed"]
    assert state["units"][0]["jobs"]["fold0"]["status"] == "pending"  # no V fit ran
