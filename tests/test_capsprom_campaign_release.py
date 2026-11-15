from pathlib import Path

import pytest
import yaml


def test_v4_campaign_release_is_bounded_and_excludes_graphpro() -> None:
    root = Path(__file__).resolve().parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml").read_text()
    )
    release = yaml.safe_load(
        (root / "configs/capsprom_campaign_release_v3.yaml").read_text()
    )

    dataset_ids = contract["protocol"]["dataset_ids"]
    assert len(dataset_ids) == 18
    assert all(not dataset_id.startswith("graphpro-") for dataset_id in dataset_ids)
    assert release["scope"]["dataset_id"] in dataset_ids
    assert release["scope"]["folds"] == [0, 1, 2, 3, 4]
    assert release["scope"]["maximum_new_inner_fits"] == 5
    assert contract["execution_gates"]["canonical_jobs_enabled"] is True
    assert contract["execution_gates"]["final_fits_enabled"] is False
    assert contract["execution_gates"]["external_test_enabled"] is False
    assert contract["execution_gates"]["embedding_jobs_enabled"] is False
    assert release["execution_gates"]["additional_inner_folds_enabled"] is False


def test_release_v4_opens_only_its_folds_and_follows_the_contract_seed_order() -> None:
    root = Path(__file__).resolve().parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml").read_text()
    )
    previous = yaml.safe_load((root / "configs/capsprom_campaign_release_v3.yaml").read_text())
    draft = yaml.safe_load((root / "configs/capsprom_campaign_release_v4.yaml").read_text())

    seeds = contract["replication"]["seeds"]
    assert draft["scope"]["dataset_id"] == previous["scope"]["dataset_id"]
    assert draft["scope"]["seed"] == seeds[seeds.index(previous["scope"]["seed"]) + 1]
    assert draft["scope"]["folds"] == [0, 1, 2, 3, 4]
    assert draft["scope"]["maximum_new_inner_fits"] == 5
    assert draft["scientific_boundaries"] == previous["scientific_boundaries"]
    assert draft["release"]["status"] == "authorized_bounded_training_only_tranche"
    assert {name for name, open_ in draft["execution_gates"].items() if open_} == {
        "authorized_inner_folds_enabled"
    }


def test_dataset_releases_are_unique_and_follow_the_smallest_first_schedule() -> None:
    root = Path(__file__).resolve().parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml").read_text()
    )
    releases = {
        int(path.stem.rsplit("_v", 1)[1]): yaml.safe_load(path.read_text())
        for path in (root / "configs").glob("capsprom_campaign_release_v*.yaml")
    }
    # v3-v6 together cover the first dataset; each release from v7 covers one whole dataset.
    released = [releases[3]["scope"]["dataset_id"]] + [
        releases[version]["scope"]["dataset_id"]
        for version in sorted(releases)
        if version >= 7
    ]
    assert len(set(released)) == len(released)

    dataset_root = root / contract["protocol"]["dataset_root"]
    train_files = {
        dataset_id: sorted(dataset_root.glob(f"{dataset_id}-p-*-n-*-train.csv"))
        for dataset_id in contract["protocol"]["dataset_ids"]
    }
    if not all(len(files) == 1 for files in train_files.values()):
        pytest.skip("canonical training files are not available locally")
    rows = {
        dataset_id: sum(1 for _ in files[0].open(encoding="utf-8")) - 1
        for dataset_id, files in train_files.items()
    }
    schedule = sorted(rows, key=lambda dataset_id: (rows[dataset_id], dataset_id))
    assert released == schedule[: len(released)]


def test_releases_v3_to_v6_cover_each_contract_seed_once_in_order() -> None:
    root = Path(__file__).resolve().parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml").read_text()
    )
    released = []
    for version in (3, 4, 5, 6):
        release = yaml.safe_load(
            (root / f"configs/capsprom_campaign_release_v{version}.yaml").read_text()
        )
        scope = release["scope"]
        seeds = scope.get("seeds", [scope.get("seed")])
        assert scope["maximum_new_inner_fits"] == len(scope["folds"]) * len(seeds)
        assert release["scientific_boundaries"]["maximum_epochs"] == 50
        assert {name for name, open_ in release["execution_gates"].items() if open_} == {
            "authorized_inner_folds_enabled"
        }
        released += seeds
    assert released == contract["replication"]["seeds"]


@pytest.mark.parametrize("version", [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23])
def test_dataset_release_opens_only_its_folds_and_keeps_the_v4_budget(version: int) -> None:
    root = Path(__file__).resolve().parents[1]
    contract = yaml.safe_load(
        (root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml").read_text()
    )
    previous = yaml.safe_load(
        (root / f"configs/capsprom_campaign_release_v{version - 1}.yaml").read_text()
    )
    draft = yaml.safe_load((root / f"configs/capsprom_campaign_release_v{version}.yaml").read_text())

    assert draft["scope"]["dataset_id"] in contract["protocol"]["dataset_ids"]
    assert draft["scope"]["seeds"] == contract["replication"]["seeds"]
    assert draft["scope"]["maximum_new_inner_fits"] == 50
    assert draft["scientific_boundaries"] == previous["scientific_boundaries"]
    assert draft["release"]["status"] == "authorized_bounded_training_only_tranche"
    assert {name for name, open_ in draft["execution_gates"].items() if open_} == {
        "authorized_inner_folds_enabled"
    }


def test_tranche_runner_expands_seed_list_in_order(tmp_path, monkeypatch) -> None:
    import scripts.run_bounded_canonical_tranche as runner

    root = Path(__file__).resolve().parents[1]
    calls = []
    monkeypatch.setattr(runner.subprocess, "run", lambda command, check: calls.append(command))
    monkeypatch.setattr(
        runner.sys,
        "argv",
        [
            "runner",
            "--contract", "contract.yaml",
            "--release", str(root / "configs/capsprom_campaign_release_v6.yaml"),
            "--output-dir", str(tmp_path),
            "--exit-code-path", str(tmp_path / "job.exit"),
        ],
    )

    assert runner.main() == 0
    assert [(command[-2], command[-1]) for command in calls] == [
        (str(seed), str(fold))
        for seed in (71, 101, 137, 173, 211, 251, 293)
        for fold in range(5)
    ]
    assert (tmp_path / "job.exit").read_text() == "0\n"


def test_tranche_runner_in_process_runs_the_same_jobs_and_stops_on_failure(
    tmp_path, monkeypatch
) -> None:
    pytest.importorskip("torch")
    import capsprom.canonical_neural as canonical
    import scripts.run_bounded_canonical_tranche as runner

    root = Path(__file__).resolve().parents[1]
    release = root / "configs/capsprom_campaign_release_v6.yaml"
    calls = []

    def job(contract, output_dir, dataset_id, seed, fold, *, release_path):
        calls.append((seed, fold, release_path))
        if (seed, fold) == (101, 1):
            raise ValueError("simulated job failure")
        return {"seed": seed, "fold": fold}

    monkeypatch.setattr(canonical, "run_canonical_inner_fold_job", job)
    monkeypatch.setattr(
        runner.subprocess, "run", lambda *args, **kwargs: pytest.fail("spawned a process")
    )
    monkeypatch.setattr(
        runner.sys,
        "argv",
        [
            "runner",
            "--contract", "contract.yaml",
            "--release", str(release),
            "--output-dir", str(tmp_path),
            "--exit-code-path", str(tmp_path / "job.exit"),
            "--in-process",
        ],
    )

    assert runner.main() == 2
    assert calls == [(71, fold, release) for fold in range(5)] + [
        (101, 0, release),
        (101, 1, release),
    ]
    assert (tmp_path / "job.exit").read_text() == "2\n"


def test_final_fit_release_v1_opens_only_the_180_v4_final_fits() -> None:
    from capsprom.data.loading import sha256_file

    root = Path(__file__).resolve().parents[1]
    contract_path = root / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml"
    contract = yaml.safe_load(contract_path.read_text())
    release = yaml.safe_load((root / "configs/capsprom_final_fit_release_v1.yaml").read_text())
    scope = release["scope"]
    inner_releases = [3] + list(range(7, 24))
    schedule = [
        yaml.safe_load(
            (root / f"configs/capsprom_campaign_release_v{version}.yaml").read_text()
        )["scope"]["dataset_id"]
        for version in inner_releases
    ]

    assert scope["execution_contract_sha256"] == sha256_file(contract_path)
    assert scope["dataset_ids"] == schedule
    assert sorted(scope["dataset_ids"]) == sorted(contract["protocol"]["dataset_ids"])
    assert scope["seeds"] == contract["replication"]["seeds"]
    assert scope["maximum_new_final_fits"] == 180
    assert {name for name, open_ in release["execution_gates"].items() if open_} == {
        "final_fits_enabled"
    }


def test_final_fit_runner_expands_datasets_then_seeds(tmp_path, monkeypatch) -> None:
    import scripts.run_bounded_final_fit_tranche as runner

    root = Path(__file__).resolve().parents[1]
    release_path = root / "configs/capsprom_final_fit_release_v1.yaml"
    scope = yaml.safe_load(release_path.read_text())["scope"]
    calls = []
    monkeypatch.setattr(runner.subprocess, "run", lambda command, check: calls.append(command))
    monkeypatch.setattr(
        runner.sys,
        "argv",
        [
            "runner",
            "--contract", "contract.yaml",
            "--release", str(release_path),
            "--output-dir", str(tmp_path),
            "--exit-code-path", str(tmp_path / "job.exit"),
        ],
    )

    assert runner.main() == 0
    assert [(command[-4], command[-3]) for command in calls] == [
        (dataset_id, str(seed)) for dataset_id in scope["dataset_ids"] for seed in scope["seeds"]
    ]
    assert all(command[-2:] == ["--release", str(release_path)] for command in calls)
    assert (tmp_path / "job.exit").read_text() == "0\n"
