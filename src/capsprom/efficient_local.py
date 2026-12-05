"""Local search for an Efficient CapsProm (configs/efficient_capsprom_local_study_v1.yaml; R-421, R-422).

The search protocol of the local G3 study (K, S, sampler seed, fold pruning, seed 42, rule B
lock) over a space for one Efficient-CapsNet model of `capsprom.models.capsprom_efficient`.
Each fit is the G3 `ReconFit` over the contract-v2 materialized training file, with the model
swapped through `ReconFit.adjust`, so data, folds, epochs, and the ledger are those of G3.
The space has the axes of the G3 frozen space; the routing axes are fixed, because the
self-attention models do not read them, and the parameter count is that of the Efficient model.
A study that declares its break of axis parity may add the class-capsule dimension as an axis,
`output_dims` (configs/efficient_capsprom_dimension_study_v1.yaml; R-629, R-642).
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .data.common_training import materialized_dataset_id
from .data.loading import sha256_file
from .g3_local import LocalStudy
from .recon_global import ReconFit
from .search_spaces import CapsPromSearchSpace, choice, choice_point

PINS = ("g3_study_contract", "frozen_space", "training_contract", "materialization_record")


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class EfficientSearchSpace(CapsPromSearchSpace):
    """The CapsProm space with the trainable-parameter count of one Efficient model."""

    model_name: str = "capsprom_effcaps_pool_gain"
    output_dims: tuple[int, ...] = ()  # empty: output_dim stays fixed, as in the Efficient study v1

    @property
    def axes(self) -> tuple[str, ...]:
        return super().axes + (("output_dim",) if self.output_dims else ())

    def decode(self, u: Any) -> dict[str, Any]:
        config = super().decode(u)
        if self.output_dims:
            config["output_dim"] = choice(u[len(self.axes) - 1], self.output_dims)
        return config

    def encode(self, config: dict[str, Any]) -> list[float]:
        point = super().encode(config)
        if self.output_dims:
            point.append(choice_point(config["output_dim"], self.output_dims))
        return point

    def parameter_count(self, config: dict[str, Any]) -> int:
        from .models.capsprom import CapsPromConfig
        from .models.capsprom_efficient import efficient_parameter_count

        fixed = dict(self.fixed_axes)
        capsule = CapsPromConfig(
            sequence_length=self.sequence_length,
            output_capsules=fixed["output_capsules"],
            output_dim=config.get("output_dim", fixed["output_dim"]),
            routing_mode=fixed["routing_mode"],
            decoder_mode=fixed["decoder_mode"],
            **{axis: config[axis] for axis in self.base_axes[:8]},
        )
        return efficient_parameter_count(self.model_name, capsule)


@dataclass(frozen=True)
class EfficientStudy(LocalStudy):
    model_name: str = ""

    def space(self) -> EfficientSearchSpace:
        return EfficientSearchSpace(model_name=self.model_name,
                                    **{name: tuple(value) for name, value in self.frozen_space.items()})

    def fit(self, root: Path, *, device: str = "cuda", release_sha256: str | None = None) -> ReconFit:
        fit = super().fit(root, device=device, release_sha256=release_sha256)
        name = self.model_name

        def adjust(config: Any) -> Any:
            if config.model_name != "capsprom_basic":
                raise ValueError("the G3 fit must build the CapsProm engine config")
            return dataclasses.replace(config, model_name=name)

        fit.adjust = adjust
        fit.tags = {**fit.tags, "capsprom.model": name}
        return fit


def load_efficient_study(study_path: Path, root: Path) -> EfficientStudy:
    """Load the study contract, check its pins, its datasets, and its model."""

    from .models.capsprom_efficient import EFFICIENT_MODELS, SELF_ATTENTION_MODELS

    contract = _load(study_path)
    inherits = contract["inherits"]
    for key in PINS:
        if sha256_file(root / inherits[key]) != inherits[f"{key}_sha256"]:
            raise ValueError(f"inherited file hash differs from the study contract: {inherits[key]}")
    training = _load(root / inherits["training_contract"])
    record = json.loads((root / inherits["materialization_record"]).read_text(encoding="utf-8"))
    if record["training_contract_sha256"] != inherits["training_contract_sha256"]:
        raise ValueError("the materialization record belongs to another training contract")
    known = {materialized_dataset_id(training, entry) for entry in training["data"]["established"]["datasets"]}
    datasets = tuple(contract["data"]["datasets"])
    if not datasets or not set(datasets) <= known & set(record["datasets"]):
        raise ValueError("every study dataset must be a materialized identity of the training contract")
    model = contract["model"]["name"]
    if model not in EFFICIENT_MODELS or model not in SELF_ATTENTION_MODELS:
        raise ValueError("the study model must be an Efficient CapsProm with self-attention routing")
    space = contract["search"]["space"]
    if len(space["routing_iterations"]) != 1 or len(space["routing_gradient_modes"]) != 1:
        raise ValueError("self-attention models do not read the routing axes; fix them to one value")
    if "output_dims" in space and "axis_parity" not in contract["study"]:
        raise ValueError("an output_dims axis breaks the parity with the G3 space; declare study.axis_parity")
    output_root = root / "outputs" / study_path.stem
    if root / contract["execution"]["output_root"] != output_root:
        raise ValueError("execution.output_root must be outputs/<study file stem>")
    return EfficientStudy(
        path=study_path,
        sha256=sha256_file(study_path),
        contract=contract,
        training_contract=training,
        frozen_space=space,
        datasets=datasets,
        output_root=output_root,
        model_name=model,
    )
