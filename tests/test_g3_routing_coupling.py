"""Routing coupling diagnostic (R-461): the replay must match the model's own forward pass."""

import dataclasses

import torch

from capsprom.g3_routing_coupling import measure, primary_capsules, routing_trace
from capsprom.models.capsprom import CapsProm, CapsPromConfig


def _model(**routing) -> CapsProm:
    torch.manual_seed(0)
    config = CapsPromConfig(convolution_filters=8, primary_channels=3, primary_dim=4, output_dim=5,
                            decoder_mode="disabled", **routing)  # fmt: skip
    return CapsProm(config).eval()


def _inputs(rows: int = 6) -> torch.Tensor:
    torch.manual_seed(1)
    return torch.nn.functional.one_hot(torch.randint(0, 4, (rows, 81)), 4).float()


def test_replay_matches_dynamic_and_uniform_forward():
    x = _inputs()
    model = _model(routing_iterations=3, routing_gradient_mode="final_iteration")
    with torch.no_grad():
        trace = routing_trace(model.digit_capsules, primary_capsules(model, x))
        assert torch.allclose(trace["dynamic"], model(x).capsules, atol=1e-6)
        uniform = CapsProm(dataclasses.replace(model.config, routing_mode="uniform")).eval()
        uniform.load_state_dict(model.state_dict())
        assert torch.allclose(trace["uniform"], uniform(x).capsules, atol=1e-6)
    assert torch.allclose(
        trace["coupling"].sum(dim=-1), torch.ones(6, model.config.primary_capsules)
    )


def test_one_iteration_is_uniform_and_measures_say_so():
    model = _model(routing_iterations=1)
    row = measure(model, _inputs(8), [0, 1] * 4, batch_size=3)
    assert row["mean_abs_c_minus_half"] == 0.0 and row["decision_agreement"] == 1.0
    assert (
        abs(row["mean_normalized_entropy"] - 1.0) < 1e-6
        and abs(row["median_output_cosine"] - 1.0) < 1e-6
    )
