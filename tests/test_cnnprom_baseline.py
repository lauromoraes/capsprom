import hashlib
import json
from pathlib import Path

import pytest
import yaml

torch = pytest.importorskip("torch")

from capsprom.canonical_neural import (  # noqa: E402
    SimulatedCanonicalInterruption,
    _canonical_training_config,
    prepare_canonical_neural_plan,
    refresh_canonical_final_fit_readiness,
    run_canonical_final_fit_job,
    run_canonical_inner_fold_job,
)
from capsprom.data.loading import sha256_file  # noqa: E402
from capsprom.data.pilot_panels import native_records, write_condition  # noqa: E402
from capsprom.models.capsprom import CapsPromConfig  # noqa: E402
from capsprom.models.cnnprom import (  # noqa: E402
    CnnProm,
    CnnPromConfig,
    cnnprom_log_probabilities,
    cnnprom_loss,
)
from capsprom.neural_training import (  # noqa: E402
    NeuralTrainingConfig,
    _serializable_contract,
    build_neural_model,
    predict_cnnprom_checkpoint,
)
from capsprom.pilot_inference import _frozen_models, summarize_panels  # noqa: E402

CONTRACTS = {
    condition: Path(f"configs/cnnprom_ecoli_pilot_cnnprom_{condition}_v1.yaml")
    for condition in ("native", "genomic")
}
DATASET = "fixture.native"
SEEDS = [13, 29]


def _sequence(index: int, label: int) -> str:
    bases = "GC" if label else "AT"
    return "".join(("ACGT"[(index * 7 + i * i) % 4] if i % 3 else bases[(index + i) % 2]) for i in range(81))


def _rows() -> list[dict[str, str]]:
    partitions = [f"train:{fold}" for fold in range(5) for _ in range(6)] + ["test"] * 4
    return [
        {
            "record_id": f"r{index}-{label}",
            "sequence": _sequence(index, label),
            "label": str(label),
            "group": f"g{index}",
            "partition": partition,
        }
        for index, partition in enumerate(partitions)
        for label in (1, 0)
    ]


def _protocol(tmp_path: Path) -> Path:
    """The real native contract, moved to fixture data, a CPU, and a short budget."""

    write_condition(native_records(_rows()), tmp_path / "data" / "fixture", DATASET)
    raw = yaml.safe_load(CONTRACTS["native"].read_text(encoding="utf-8"))
    raw["protocol"].update(
        dataset_root="data/fixture", fold_manifest_root="data/fixture", dataset_ids=[DATASET]
    )
    raw["replication"]["seeds"] = SEEDS
    raw["training"].update(device="cpu", maximum_epochs=2, patience=2)
    raw["tracking"]["tracking_uri"] = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    config = tmp_path / "configs" / "protocol.yaml"
    config.parent.mkdir()
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return config


def _release(path: Path, contract: Path, **overrides: object) -> Path:
    scope = {
        "execution_contract_sha256": sha256_file(contract),
        "dataset_id": DATASET,
        "dataset_ids": [DATASET],
        "seeds": SEEDS,
        "folds": list(range(5)),
        "maximum_new_inner_fits": 10,
        "maximum_new_final_fits": 2,
    }
    gates = {
        "authorized_inner_folds_enabled": True,
        "additional_inner_folds_enabled": False,
        "final_fits_enabled": False,
        "external_test_enabled": False,
        "embedding_jobs_enabled": False,
    }
    gates.update(overrides)
    path.write_text(yaml.safe_dump({"scope": scope, "execution_gates": gates}), encoding="utf-8")
    return path


def _config(tmp_path: Path, seed: int = 7) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(
        model_name="cnnprom_ecoli",
        random_seed=seed,
        validation_fraction=0.2,
        batch_size=16,
        learning_rate=0.001,
        maximum_epochs=2,
        patience=2,
        checkpoint_path=tmp_path / "best.pt",
        state_path=tmp_path / "state.json",
        capsule=CapsPromConfig(decoder_mode="disabled"),
        reconstruction_weight=0.0,
        cnnprom=CnnPromConfig(),
    )


def test_shapes_follow_the_escherichia_row_of_table_2() -> None:
    model = CnnProm()
    assert model(torch.zeros(3, 81, 4)).shape == (3, 2)
    assert model.config.pooled_positions == 4
    assert model.first_convolution.weight.shape == (100, 4, 7)
    assert model.second_convolution.weight.shape == (150, 100, 21)
    assert model.dense.in_features == 600 and model.dense.out_features == 128
    with pytest.raises(ValueError, match="one-hot input"):
        model(torch.zeros(3, 80, 4))


def test_parameter_count_matches_the_specification() -> None:
    model = CnnProm()
    assert [sum(p.numel() for p in layer.parameters()) for layer in model.children() if list(layer.parameters())] == [
        (7 * 4 + 1) * 100,
        (21 * 100 + 1) * 150,
        (600 + 1) * 128,
        (128 + 1) * 2,
    ]
    assert sum(p.numel() for p in model.parameters()) == 395_236


def test_loss_is_keras_scaled_sigmoid_cross_entropy() -> None:
    outputs = torch.tensor([[0.3, -1.2], [2.0, 0.5]])
    labels = torch.tensor([0, 1])
    sigmoid = torch.sigmoid(outputs)
    scaled = sigmoid / sigmoid.sum(dim=1, keepdim=True)
    expected = -scaled[torch.arange(2), labels].log().mean()
    assert cnnprom_loss(outputs, labels).item() == pytest.approx(expected.item())


def test_loss_stays_finite_where_both_sigmoids_vanish() -> None:
    outputs = torch.tensor([[-400.0, -500.0]], requires_grad=True)
    loss = cnnprom_loss(outputs, torch.tensor([1]))
    loss.backward()
    assert torch.isfinite(loss) and torch.isfinite(outputs.grad).all()
    assert cnnprom_log_probabilities(outputs.detach()).exp().sum().item() == pytest.approx(1.0)


def test_exact_tie_decides_class_zero(tmp_path: Path) -> None:
    config = _config(tmp_path)
    model = build_neural_model(config)
    for parameter in model.parameters():
        torch.nn.init.zeros_(parameter)
    torch.save({"model_state": model.state_dict()}, config.checkpoint_path)
    scores, decided = predict_cnnprom_checkpoint([_sequence(1, 1)], config)
    assert decided.tolist() == [0]
    assert scores.tolist() == pytest.approx([0.5])


def test_same_seed_gives_the_same_model(tmp_path: Path) -> None:
    from capsprom.neural_training import run_fixed_epoch_training

    sequences = [_sequence(index, label) for index in range(8) for label in (0, 1)]
    labels = [label for _ in range(8) for label in (0, 1)]
    states = []
    for name in ("a", "b"):
        folder = tmp_path / name
        folder.mkdir()
        path = run_fixed_epoch_training(
            sequences, labels, _config(folder), epochs=2, selection_provenance={"rule": "fixture"}
        )
        states.append(torch.load(path, weights_only=False)["model_state"])
    assert all(torch.equal(states[0][key], states[1][key]) for key in states[0])


def test_interrupted_training_resumes_to_the_same_tensors(tmp_path: Path) -> None:
    from capsprom.neural_training import SimulatedFixedEpochInterruption, run_fixed_epoch_training

    sequences = [_sequence(index, label) for index in range(8) for label in (0, 1)]
    labels = [label for _ in range(8) for label in (0, 1)]
    provenance = {"rule": "fixture"}
    (tmp_path / "continuous").mkdir()
    continuous = run_fixed_epoch_training(
        sequences, labels, _config(tmp_path / "continuous"), epochs=2, selection_provenance=provenance
    )
    (tmp_path / "resumed").mkdir()
    config = _config(tmp_path / "resumed")
    with pytest.raises(SimulatedFixedEpochInterruption):
        run_fixed_epoch_training(
            sequences, labels, config, epochs=2, selection_provenance=provenance, interrupt_after_epoch=1
        )
    resumed = run_fixed_epoch_training(sequences, labels, config, epochs=2, selection_provenance=provenance)
    first = torch.load(continuous, weights_only=False)["model_state"]
    second = torch.load(resumed, weights_only=False)["model_state"]
    assert all(torch.equal(first[key], second[key]) for key in first)


def test_closed_contract_blocks_training_final_fit_and_needs_an_exact_release(tmp_path: Path) -> None:
    config = _protocol(tmp_path)
    output = tmp_path / "out"
    prepare_canonical_neural_plan(config, output)
    with pytest.raises(ValueError, match="blocked by the versioned contract"):
        run_canonical_inner_fold_job(config, output, DATASET, 13, 0)
    with pytest.raises(ValueError, match="blocked by the versioned contract"):
        run_canonical_final_fit_job(config, output, DATASET, 13)

    other = tmp_path / "other.yaml"
    other.write_text("other", encoding="utf-8")
    cases = {
        "different execution contract": _release(tmp_path / "1.yaml", other),
        "does not open": _release(tmp_path / "2.yaml", config, authorized_inner_folds_enabled=False),
        "gate outside": _release(tmp_path / "3.yaml", config, final_fits_enabled=True),
    }
    for message, release in cases.items():
        with pytest.raises(ValueError, match=message):
            run_canonical_inner_fold_job(config, output, DATASET, 13, 0, release_path=release)
    scoped = _release(tmp_path / "4.yaml", config)
    with pytest.raises(ValueError, match="outside the release scope"):
        run_canonical_inner_fold_job(config, output, DATASET, 71, 0, release_path=scoped)
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    assert plan["completed_jobs"] == 0 and plan["external_test_accessed"] is False


@pytest.mark.slow
def test_fold_resumes_then_final_fit_needs_its_own_release(tmp_path: Path) -> None:
    config = _protocol(tmp_path)
    output = tmp_path / "out"
    prepare_canonical_neural_plan(config, output)
    release = _release(tmp_path / "inner.yaml", config)
    with pytest.raises(SimulatedCanonicalInterruption):
        run_canonical_inner_fold_job(
            config, output, DATASET, 13, 0, release_path=release, interrupt_after_training=True
        )
    resumed = run_canonical_inner_fold_job(config, output, DATASET, 13, 0, release_path=release)
    assert resumed["status"] == "completed" and resumed["attempts"] == 2

    continuous_output = tmp_path / "continuous"
    prepare_canonical_neural_plan(config, continuous_output)
    continuous = run_canonical_inner_fold_job(config, continuous_output, DATASET, 13, 0, release_path=release)
    assert continuous["best_epoch"] == resumed["best_epoch"]
    assert continuous["best_validation_mcc"] == resumed["best_validation_mcc"]

    for fold in range(1, 5):
        run_canonical_inner_fold_job(config, output, DATASET, 13, fold, release_path=release)
    assert refresh_canonical_final_fit_readiness(config, output)["newly_ready_count"] == 1
    with pytest.raises(ValueError, match="does not open the final-fit gate"):
        run_canonical_final_fit_job(config, output, DATASET, 13, release_path=release)

    final = _release(
        tmp_path / "final.yaml", config, authorized_inner_folds_enabled=False, final_fits_enabled=True
    )
    job = run_canonical_final_fit_job(config, output, DATASET, 13, release_path=final)
    assert job["status"] == "completed_final_fit_training"
    assert job["release_sha256"] == sha256_file(final)
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    assert plan["external_test_accessed"] is False

    evaluation = {"inputs": {"capsprom": {}, "cnnprom": {"native": {"contract": "configs/protocol.yaml", "output_dir": "out"}}}}
    condition, model, seed, score = next(_frozen_models(evaluation, tmp_path))
    assert (condition, model, seed) == ("native", "cnnprom_ecoli", 13)
    scores, decided = score([_sequence(1, 1), _sequence(2, 0)])
    assert len(scores) == 2 and set(decided) <= {0, 1}


def test_unfinished_final_fit_is_refused_for_inference(tmp_path: Path) -> None:
    config = _protocol(tmp_path)
    prepare_canonical_neural_plan(config, tmp_path / "out")
    evaluation = {"inputs": {"capsprom": {}, "cnnprom": {"native": {"contract": "configs/protocol.yaml", "output_dir": "out"}}}}
    with pytest.raises(ValueError, match="no frozen final fit"):
        list(_frozen_models(evaluation, tmp_path))


def test_panel_contract_v1_lists_no_cnnprom() -> None:
    raw = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_evaluation_v1.yaml").read_text(encoding="utf-8"))
    assert "cnnprom" not in raw["inputs"]


def _panel(prefix: str, negatives: list[int]) -> list[dict[str, object]]:
    positives = [
        {"record_id": f"p{i}", "group": f"p{i}", "negative_family": "positive", "label": 1, "y_score": 0.9, "y_pred": 1}
        for i in range(6)
    ]
    return positives + [
        {"record_id": f"{prefix}{i}", "group": f"{prefix}{i}", "negative_family": prefix, "label": 0, "y_score": 0.9 if d else 0.1, "y_pred": d}
        for i, d in enumerate(negatives)
    ]


def test_cnnprom_enters_h1_h2_and_h4_but_never_h3() -> None:
    capsprom = {"native": _panel("n", [0] * 6), "genomic_gc_matched": _panel("g", [0, 0, 0, 0, 1, 1])}
    cnnprom = {"native": _panel("n", [0] * 6), "genomic_gc_matched": _panel("g", [1, 1, 1, 1, 0, 0])}
    predictions = {
        ("native", "capsprom_basic", 13): capsprom,
        ("native", "cnnprom_ecoli", 13): cnnprom,
        ("native", "xgboost", 13): capsprom,
        ("native", "gc_only_reference", 42): capsprom,
        ("genomic_gc_matched", "capsprom_basic", 13): capsprom,
        ("genomic_gc_matched", "cnnprom_ecoli", 13): cnnprom,
        ("genomic_gc_matched", "gc_only_reference", 42): capsprom,
    }
    summary = summarize_panels(
        predictions,
        {f"g{i}": "noncoding" for i in range(6)},
        {"resamples": 20, "seed": 1, "confidence_level": 0.95},
        ["matthews_corrcoef", "roc_auc", "specificity", "recall"],
        "gc_only_reference",
    )
    rows = summary["specificity_gaps"]
    by_model = {row["hypothesis"] for row in rows if "cnnprom_ecoli" in row["contrast"]}
    assert by_model == {"H1", "H2", "H4"}
    assert not [row for row in rows if row["hypothesis"] == "H3" and "cnnprom" in row["contrast"]]
    assert [row["contrast"] for row in rows if row["hypothesis"] == "H3"] == [
        "genomic_gc_matched/gc_only_reference",
        "native/gc_only_reference",
        "native/xgboost",
    ]
    h4 = [row for row in rows if row["hypothesis"] == "H4"]
    assert [row["contrast"] for row in h4] == ["genomic_gc_matched/cnnprom_ecoli", "native/cnnprom_ecoli"]
    assert h4[0]["seed_median"] == pytest.approx(1 / 3)


def test_training_contract_v4_changes_only_what_it_declares() -> None:
    old = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_training_v3.yaml").read_text(encoding="utf-8"))
    new = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_training_v4.yaml").read_text(encoding="utf-8"))
    for section in ("data", "partitioning", "seeds", "tracking", "execution_gates"):
        assert new[section] == old[section]
    assert new["science"]["proposed"]["hypotheses"][:3] == old["science"]["proposed"]["hypotheses"]
    assert new["science"]["proposed"]["hypotheses"][3]["id"] == "H4"
    assert new["training"]["proposed"]["planned_fits"]["cnnprom_ecoli"].startswith("120")
    assert new["inherits"]["previous_training_contract_sha256"] == sha256_file(
        Path("configs/cnnprom_ecoli_pilot_training_v3.yaml")
    )
    assert not any(new["execution_gates"][name] for name in new["execution_gates"] if name not in ("group_fold_integration_fixture_validated", "owner_contract_approval"))


def test_evaluation_contract_v2_adds_cnnprom_with_the_test_gate_closed() -> None:
    assert (
        sha256_file(Path("configs/cnnprom_ecoli_pilot_evaluation_v1.yaml"))
        == "bc0fd14b9fa59fb1d8372cfc526e6b13312fac64988a848e55f844c597e48b8c"
    )
    old = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_evaluation_v1.yaml").read_text(encoding="utf-8"))
    new = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_evaluation_v2.yaml").read_text(encoding="utf-8"))
    assert new["execution_gates"] == {"test_evaluation_enabled": False}
    assert new["protocol"]["training_contract_sha256"] == sha256_file(Path(new["protocol"]["training_contract"]))
    assert new["tracking"]["experiment_name"] != old["tracking"]["experiment_name"]
    assert set(new["inputs"]["cnnprom"]) == {"native", "genomic_gc_matched"}
    assert {key: new["inputs"][key] for key in old["inputs"]} == old["inputs"]
    for field in ("reference_model", "metrics", "bootstrap"):
        assert new[field] == old[field]


def test_capsprom_state_payload_is_unchanged() -> None:
    """Pinned before this model existed; a change would stop bioserver03 resuming."""

    raw = yaml.safe_load(Path("configs/cnnprom_ecoli_pilot_capsprom_native_v1.yaml").read_text(encoding="utf-8"))
    payload = _serializable_contract(_canonical_training_config(raw, 13, Path("jobs/seed-13/fold-0")))
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert digest == "85f19170f18167744d340ce0fcdb2d3aa8925aa8163261d9d3314502453fc581"


def test_existing_pilot_contracts_keep_their_pinned_hashes() -> None:
    assert (
        sha256_file(Path("configs/cnnprom_ecoli_pilot_training_v3.yaml"))
        == "bdb1c7916cae492af169aae8852f843b388b22df7223c224e504f4c3494b586e"
    )
    for condition in CONTRACTS:
        release = yaml.safe_load(
            Path(f"configs/cnnprom_ecoli_pilot_inner_release_capsprom_{condition}_v1.yaml").read_text(encoding="utf-8")
        )
        assert sha256_file(Path(release["scope"]["execution_contract"])) == release["scope"]["execution_contract_sha256"]


@pytest.mark.parametrize("condition", ["native", "genomic"])
def test_contract_differs_from_capsprom_only_where_the_specification_says(condition: str) -> None:
    ours = yaml.safe_load(CONTRACTS[condition].read_text(encoding="utf-8"))
    theirs = yaml.safe_load(
        Path(f"configs/cnnprom_ecoli_pilot_capsprom_{condition}_v1.yaml").read_text(encoding="utf-8")
    )
    assert ours["selection"] == theirs["selection"]
    assert ours["replication"] == theirs["replication"]
    assert ours["model"]["input"] == theirs["model"]["input"]
    assert ours["prediction"]["decision"] == theirs["prediction"]["decision"]
    assert ours["prediction"]["exact_tie_class"] == theirs["prediction"]["exact_tie_class"]
    assert ours["protocol"]["training_contract_sha256"] == sha256_file(Path(ours["protocol"]["training_contract"]))
    for key in ("condition", "dataset_root", "fold_manifest_root", "dataset_ids"):
        assert ours["protocol"][key] == theirs["protocol"][key]
    differs = {k for k in ours["training"] if ours["training"][k] != theirs["training"][k]}
    assert differs == {"batch_size", "learning_rate"}
    assert ours["tracking"]["tracking_uri"] == theirs["tracking"]["tracking_uri"]
    assert ours["tracking"]["experiment_name"] != theirs["tracking"]["experiment_name"]
    config = _canonical_training_config(ours, 13, Path("job"))
    assert sum(p.numel() for p in build_neural_model(config).parameters()) == 395_236


@pytest.mark.parametrize("condition", ["native", "genomic"])
def test_contract_gates_stay_closed_and_release_opens_inner_folds_only(condition: str) -> None:
    contract = yaml.safe_load(CONTRACTS[condition].read_text(encoding="utf-8"))
    gates = contract["execution_gates"]
    assert not any(gates[name] for name in ("canonical_jobs_enabled", "final_fits_enabled", "external_test_enabled", "embedding_jobs_enabled"))

    release = yaml.safe_load(
        Path(f"configs/cnnprom_ecoli_pilot_inner_release_cnnprom_{condition}_v1.yaml").read_text(encoding="utf-8")
    )
    scope = release["scope"]
    assert [name for name, open_ in release["execution_gates"].items() if open_] == ["authorized_inner_folds_enabled"]
    assert scope["host"] == "bioserver03"
    assert scope["execution_contract_sha256"] == sha256_file(CONTRACTS[condition])
    assert scope["seeds"] == contract["replication"]["seeds"]
    assert scope["maximum_new_inner_fits"] == 50


PILOT = "configs/cnnprom_ecoli_pilot_"


def _yaml(name: str) -> dict:
    return yaml.safe_load(Path(f"{PILOT}{name}.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("model", "condition", "previous"),
    [
        ("capsprom", "native", "training_v3"),
        ("capsprom", "genomic", "training_v3"),
        ("cnnprom", "native", "training_v4"),
        ("cnnprom", "genomic", "training_v4"),
    ],
)
def test_ceiling_successors_change_only_the_budget_and_identity(model: str, condition: str, previous: str) -> None:
    old = _yaml(f"{model}_{condition}_v1")
    new = _yaml(f"{model}_{condition}_v2")
    assert old["protocol"]["training_contract"].endswith(f"{previous}.yaml")
    assert new["training"].pop("maximum_epochs") == 100
    assert old["training"].pop("maximum_epochs") == 50
    assert new["training"] == old["training"]
    for section in ("selection", "replication", "model", "prediction"):
        assert new[section] == old[section]
    for key in ("condition", "dataset_root", "fold_manifest_root", "dataset_ids"):
        assert new["protocol"][key] == old["protocol"][key]
    assert new["protocol"]["training_contract_sha256"] == sha256_file(Path(new["protocol"]["training_contract"]))
    assert new["protocol"]["mlflow_parent_tags"]["contract_sha256"] == new["protocol"]["training_contract_sha256"]
    assert new["tracking"]["experiment_name"] != old["tracking"]["experiment_name"]
    assert new["tracking"]["tracking_uri"] != old["tracking"]["tracking_uri"]
    gates = new["execution_gates"]
    assert not any(gates[name] for name in ("canonical_jobs_enabled", "final_fits_enabled", "external_test_enabled", "embedding_jobs_enabled"))

    release = _yaml(f"inner_release_{model}_{condition}_v2")
    assert not any(release["execution_gates"].values())
    assert release["scope"]["host"] == "pending_owner_decision"
    assert release["scope"]["execution_contract_sha256"] == sha256_file(Path(release["scope"]["execution_contract"]))
    assert release["scope"]["output_dir"].startswith("outputs/cnnprom_ecoli_pilot_v5/")


def test_training_contract_v5_changes_only_the_ceiling_and_identity() -> None:
    old = _yaml("training_v4")
    new = _yaml("training_v5")
    for section in ("science", "data", "partitioning", "seeds", "models", "evaluation", "execution_gates"):
        assert new[section] == old[section]
    assert new["training"]["established"]["capsprom_basic"]["maximum_epochs"] == 100
    new["training"]["established"]["capsprom_basic"]["maximum_epochs"] = 50
    assert new["training"] == old["training"]
    assert new["tracking"]["proposed"]["experiment_name"] != old["tracking"]["proposed"]["experiment_name"]


def test_evaluation_contract_v3_targets_the_new_fits_with_the_test_gate_closed() -> None:
    new = _yaml("evaluation_v3")
    assert new["execution_gates"] == {"test_evaluation_enabled": False}
    assert new["protocol"]["training_contract_sha256"] == sha256_file(Path(new["protocol"]["training_contract"]))
    for family in ("capsprom", "cnnprom"):
        for spec in new["inputs"][family].values():
            assert spec["contract"].endswith("_v2.yaml")
            assert spec["output_dir"].startswith("outputs/cnnprom_ecoli_pilot_v5/")
    assert new["inputs"]["classical"] == _yaml("evaluation_v2")["inputs"]["classical"]
    assert new["tracking"]["experiment_name"] != _yaml("evaluation_v2")["tracking"]["experiment_name"]
