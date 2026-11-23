import yaml

from capsprom.models.cnnprom import CnnPromLayeredConfig
from scripts.generate_cnn_global_screening_sample import AXES, SEED, sample
from tests.test_cnn_global_recon_study import STUDY, _load


def test_sample_follows_the_contract_seed_and_size():
    stage = _load(STUDY)["stage_1_screening"]["sample"]
    configurations = sample()
    assert (SEED, len(AXES)) == (stage["seed"], stage["dimensions"])
    assert len(configurations) == stage["points"] == 64
    assert len({yaml.safe_dump(c["layers"]) for c in configurations}) == 64
    assert configurations == sample()


def test_every_point_lies_inside_the_space():
    space = _load(STUDY)["space"]
    for configuration in sample():
        assert len(configuration["layers"]) in space["layers"]
        for filters, kernel, pool, stride in configuration["layers"]:
            assert 32 <= filters <= 512 and kernel % 2 == 1 and 5 <= kernel <= 21
            assert pool in space["per_layer"]["pool"] and stride in space["per_layer"]["stride"]
        assert 16 <= configuration["dense_units"] <= 256
        assert 1e-5 <= configuration["learning_rate"] <= 1e-3
        assert configuration["batch_size"] in space["batch_size"]


def test_both_depths_occur_and_every_point_is_valid():
    configurations = sample()
    depths = {len(c["layers"]) for c in configurations}
    assert depths == {1, 2}
    invalid = 0
    for configuration in configurations:
        try:
            CnnPromLayeredConfig(layers=tuple(tuple(layer) for layer in configuration["layers"]), dense_units=configuration["dense_units"])
        except ValueError:
            invalid += 1
    assert invalid == 0
