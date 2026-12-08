"""Training-only neural runner primitives for Phase 4 model development."""

from __future__ import annotations

import os
import random
import tempfile
import hashlib
import json
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np
import torch
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    matthews_corrcoef,
)
from sklearn.model_selection import train_test_split
from torch import Tensor, nn
from torch.utils.data import BatchSampler, DataLoader, RandomSampler, TensorDataset

from .models.capsprom import (
    CapsProm,
    CapsPromConfig,
    binary_capsule_predictions,
    capsprom_loss,
    margin_loss,
    margin_loss_rows,
)
from .models.cnnprom import (
    CnnProm,
    CnnPromConfig,
    CnnPromLayered,
    CnnPromLayeredConfig,
    cnnprom_log_probabilities,
    cnnprom_loss,
)
from .models.capsprom_variants import (
    BRANCH_MODELS,
    LOCK_BRANCH_MODELS,
    TOKEN_MODELS,
    VARIANT_MODELS,
    CapsPromVariantConfig,
    build_variant,
    check_variant,
    decision_loss,
    pack_branch_inputs,
)
from .models.capsprom_efficient import EFFICIENT_MODELS, build_efficient, check_efficient
from .models.capsprom_rc import CapsPromRC, CapsPromRCConfig, RCAugmented
from .models.content_pool import CONTENT_MODELS, ContentCapsProm
from .models.sequence_cnn import SequenceCnnControl
from .state import write_json_atomic

NEURAL_RUNNER_VERSION = 7
CNNPROM_MODELS = (CnnProm, CnnPromLayered)


class SimulatedFixedEpochInterruption(RuntimeError):
    """Test-only interruption after an atomic fixed-epoch checkpoint."""


@dataclass(frozen=True)
class ModelAdapter:
    """What the training engine needs from one model family.

    `loss` returns the scalar loss and the raw forward output, so validation reuses one
    forward pass; `decide` maps that output to class decisions. See
    `docs/extension_guide.md` for how to add a model.
    """

    build: Callable[["NeuralTrainingConfig"], nn.Module]
    loss: Callable[[nn.Module, Tensor, Tensor, "NeuralTrainingConfig"], tuple[Tensor, Any]]
    decide: Callable[[Any], Tensor]
    validation_extras: Callable[[Any, Tensor, Tensor], dict[str, float]] | None = None
    # Optional per-fold input builder: (train one-hot, validation one-hot, config) to the
    # tensors the model reads. Only `run_training_with_validation` supports it.
    encode: Callable[[Tensor, Tensor, "NeuralTrainingConfig"], tuple[Tensor, Tensor]] | None = None


MODEL_ADAPTERS: dict[str, ModelAdapter] = {}


def register_model(name: str, adapter: ModelAdapter) -> None:
    """Make `model_name=name` trainable by every runner built on this engine."""

    if name in MODEL_ADAPTERS:
        raise ValueError(f"model {name!r} is already registered")
    MODEL_ADAPTERS[name] = adapter


@dataclass(frozen=True)
class NeuralTrainingConfig:
    """Explicit training-only contract; external test data is not accepted."""

    model_name: str
    random_seed: int
    validation_fraction: float
    batch_size: int
    learning_rate: float
    maximum_epochs: int
    patience: int
    checkpoint_path: Path
    state_path: Path
    capsule: CapsPromConfig = CapsPromConfig()
    reconstruction_weight: float = 0.0005
    reconstruction_reduction: str = "sum_per_sample"
    contract_version: int = NEURAL_RUNNER_VERSION
    learning_rate_schedule: str = "fixed"
    learning_rate_decay: float = 1.0
    warmup_initial_learning_rate: float | None = None
    warmup_epochs: int = 0
    device: str = "cpu"
    cnnprom: CnnPromConfig | None = None
    cnnprom_layered: CnnPromLayeredConfig | None = None
    capsprom_variant: CapsPromVariantConfig | None = None
    # Epoch selection: validation MCC with a loss tie-break (default), or validation accuracy
    # with the earliest epoch winning a tie (the CNNProm orig-pub replay, R-348).
    selection_metric: str = "validation_mcc"
    # Decoupled weight decay (AdamW) of the weight decay pilot (R-477, R-489); 0.0 keeps Adam.
    weight_decay: float = 0.0
    # Training-loss weight of each negative row (pilot V, R-658): positives weigh 1, and the
    # margin loss of a batch is the weighted mean. Validation stays unweighted; 1.0 is off.
    negative_class_weight: float = 1.0
    # Noise-robust training loss of pilot Z (R-675, R-684); training rows only, validation unchanged.
    # Label smoothing mixes in the flipped-label margin loss with weight ε; trimming drops the
    # floor(r · n) highest-loss rows of each batch from `trim_start_epoch` on; training label 2 marks
    # an intergenic negative (y = 0) that weighs `intergenic_negative_weight`. Each is off at default.
    label_smoothing: float = 0.0
    trim_fraction: float = 0.0
    trim_start_epoch: int = 1
    intergenic_negative_weight: float = 1.0
    # F3 of the collapse proposal (R-713): patience does not count while the best validation MCC
    # is below this floor; None is off.
    patience_floor_mcc: float | None = None
    # Shift augmentation of pilot K (K3): each training row of each batch moves by a uniform shift in
    # {-s, ..., +s} nt, vacated positions zero. Validation rows unshifted; 0 is off.
    shift_augmentation: int = 0

    @property
    def robust_loss(self) -> bool:
        return self.label_smoothing != 0.0 or self.trim_fraction != 0.0 or self.intergenic_negative_weight != 1.0

    def __post_init__(self) -> None:
        if self.model_name not in MODEL_ADAPTERS:
            raise ValueError(f"model_name must be one of {sorted(MODEL_ADAPTERS)}")
        if self.selection_metric not in {"validation_mcc", "validation_accuracy"}:
            raise ValueError("selection_metric must be 'validation_mcc' or 'validation_accuracy'")
        check_variant(self.model_name, self.capsprom_variant, self.capsule)
        if self.model_name in EFFICIENT_MODELS:
            check_efficient(self.model_name, self.capsule)
        if self.model_name in CONTENT_MODELS:  # T3 with a content-pooling class layer
            check_efficient("sparsecapsprom", self.capsule)
        if (self.model_name == "cnnprom_ecoli") != (self.cnnprom is not None):
            raise ValueError("the cnnprom architecture belongs to model_name='cnnprom_ecoli' only")
        if (self.model_name == "cnnprom_layered") != (self.cnnprom_layered is not None):
            raise ValueError("the layered architecture belongs to model_name='cnnprom_layered' only")
        for architecture in (self.cnnprom, self.cnnprom_layered):
            if architecture is not None and architecture.sequence_length != self.capsule.sequence_length:
                raise ValueError("cnnprom and encoding sequence lengths must match")
        if not 0.0 < self.validation_fraction < 0.5:
            raise ValueError("validation_fraction must be between 0 and 0.5")
        if min(self.batch_size, self.maximum_epochs, self.patience) < 1:
            raise ValueError("batch_size, maximum_epochs, and patience must be positive")
        if self.learning_rate <= 0.0:
            raise ValueError("learning_rate must be positive")
        if self.weight_decay < 0.0:
            raise ValueError("weight_decay must be non-negative")
        if self.negative_class_weight <= 0.0:
            raise ValueError("negative_class_weight must be positive")
        if self.negative_class_weight != 1.0 and self.reconstruction_weight != 0.0:
            raise ValueError("negative_class_weight needs reconstruction_weight=0.0")
        if not (0.0 <= self.label_smoothing < 0.5 and 0.0 <= self.trim_fraction < 1.0):
            raise ValueError("label_smoothing must be in [0, 0.5) and trim_fraction in [0, 1)")
        if self.trim_start_epoch < 1 or self.intergenic_negative_weight <= 0.0:
            raise ValueError("trim_start_epoch must be positive and intergenic_negative_weight positive")
        if self.robust_loss and (self.reconstruction_weight != 0.0 or self.negative_class_weight != 1.0):
            raise ValueError("the pilot Z loss needs reconstruction_weight=0.0 and no negative_class_weight")
        if self.shift_augmentation < 0:
            raise ValueError("shift_augmentation must be non-negative")
        if self.shift_augmentation and MODEL_ADAPTERS[self.model_name].encode is not None:
            raise ValueError("shift_augmentation needs a model that reads the one-hot tensor")
        if self.patience_floor_mcc is not None:
            if self.selection_metric != "validation_mcc":
                raise ValueError("patience_floor_mcc needs selection_metric='validation_mcc'")
            if not -1.0 < self.patience_floor_mcc < 1.0:
                raise ValueError("patience_floor_mcc must be in (-1, 1)")
        if self.reconstruction_reduction not in {"mean", "sum_per_sample"}:
            raise ValueError(
                "reconstruction_reduction must be 'mean' or 'sum_per_sample'"
            )
        if self.contract_version not in {2, 3, 4, 5, 6, NEURAL_RUNNER_VERSION}:
            raise ValueError("contract_version must identify runner version 2 through 7")
        if self.device not in {"cpu", "cuda", "auto"}:
            raise ValueError("device must be 'cpu', 'cuda', or 'auto'")
        if self.contract_version < 7 and self.device != "cpu":
            raise ValueError("accelerator selection requires runner contract version 7")
        if self.learning_rate_schedule not in {"fixed", "exponential", "linear_warmup", "onecycle"}:
            raise ValueError(
                "learning_rate_schedule must be 'fixed', 'exponential', 'linear_warmup', or 'onecycle'"
            )
        if self.learning_rate_schedule == "onecycle":
            if self.contract_version != NEURAL_RUNNER_VERSION:
                raise ValueError("the one-cycle schedule requires runner contract version 7")
            if self.learning_rate_decay != 1.0:
                raise ValueError("the one-cycle schedule requires learning_rate_decay=1.0")
        if not 0.0 < self.learning_rate_decay <= 1.0:
            raise ValueError("learning_rate_decay must be in the interval (0, 1]")
        if self.learning_rate_schedule == "fixed" and self.learning_rate_decay != 1.0:
            raise ValueError("fixed learning rate requires learning_rate_decay=1.0")
        if self.learning_rate_schedule == "linear_warmup":
            if self.contract_version not in {6, NEURAL_RUNNER_VERSION}:
                raise ValueError("linear warm-up requires runner contract version 6 or 7")
            if self.warmup_initial_learning_rate is None:
                raise ValueError("linear warm-up requires warmup_initial_learning_rate")
            if not 0.0 < self.warmup_initial_learning_rate < self.learning_rate:
                raise ValueError(
                    "warmup_initial_learning_rate must be positive and below learning_rate"
                )
            if self.warmup_epochs < 2:
                raise ValueError("linear warm-up requires warmup_epochs >= 2")
            if self.learning_rate_decay != 1.0:
                raise ValueError("linear warm-up requires learning_rate_decay=1.0")
        elif self.warmup_initial_learning_rate is not None or self.warmup_epochs != 0:
            raise ValueError("warm-up fields require learning_rate_schedule='linear_warmup'")
        if self.capsule.decoder_mode == "disabled" and self.reconstruction_weight != 0.0:
            raise ValueError("disabled decoder requires reconstruction_weight=0.0")
        expected_capsules = 1 if self.model_name == "capsprom_original_1c" else 2
        if self.model_name.startswith("capsprom") and self.capsule.output_capsules != expected_capsules:
            raise ValueError(
                f"{self.model_name} requires capsule.output_capsules={expected_capsules}"
            )


@dataclass(frozen=True)
class NeuralTrainingResult:
    best_epoch: int
    best_validation_mcc: float
    epochs_completed: int
    checkpoint_path: Path


@dataclass(frozen=True)
class NeuralPredictionResult:
    """Raw, relative, and discrete outputs from a frozen CapsProm checkpoint."""

    capsule_lengths: np.ndarray
    positive_scores: np.ndarray
    predictions: np.ndarray
    first_convolution_activations: np.ndarray


def encode_one_hot(sequences: Sequence[str], sequence_length: int) -> Tensor:
    """Encode strict ACGT sequences in the canonical A,C,G,T channel order."""

    cleaned = []
    for row, raw in enumerate(sequences):
        sequence = raw.strip().upper()
        if len(sequence) != sequence_length:
            raise ValueError(f"sequence {row} has length {len(sequence)}; expected {sequence_length}")
        cleaned.append(sequence)
    # One byte per symbol; anything outside ASCII becomes "?" and fails the alphabet check.
    symbols = np.frombuffer(
        "".join(cleaned).encode("ascii", "replace"), dtype=np.uint8
    ).reshape(len(cleaned), sequence_length)
    codes = np.full(256, -1, dtype=np.int64)
    codes[np.frombuffer(b"ACGT", dtype=np.uint8)] = np.arange(4)
    indices = codes[symbols]
    invalid = (indices < 0).any(axis=1)
    if invalid.any():
        raise ValueError(f"sequence {int(invalid.argmax())} contains a non-ACGT symbol")
    return torch.from_numpy((indices[..., None] == np.arange(4)).astype(np.float32))


def build_neural_model(config: NeuralTrainingConfig) -> nn.Module:
    return MODEL_ADAPTERS[config.model_name].build(config)


def run_training_only(
    sequences: Sequence[str], labels: Sequence[int], config: NeuralTrainingConfig
) -> NeuralTrainingResult:
    """Fit using a fixed inner split and never accept or inspect external test data."""

    if len(sequences) != len(labels) or not sequences:
        raise ValueError("sequences and labels must be non-empty and have equal length")
    contract = _serializable_contract(config)
    contract_hash = hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if config.state_path.exists():
        existing = json.loads(config.state_path.read_text(encoding="utf-8"))
        if existing.get("contract_sha256") != contract_hash:
            raise ValueError(
                "neural training contract changed after state creation; use new state and checkpoint paths"
            )
    _require_one_hot_input(config)
    _seed_everything(config.random_seed)
    features = encode_one_hot(sequences, config.capsule.sequence_length)
    targets = torch.as_tensor(labels, dtype=torch.long)
    positions = np.arange(len(labels))
    train_positions, validation_positions = train_test_split(
        positions,
        test_size=config.validation_fraction,
        random_state=config.random_seed,
        stratify=np.asarray(labels),
    )
    return _run_training_tensors(
        features[train_positions],
        targets[train_positions],
        features[validation_positions],
        targets[validation_positions],
        config,
        contract,
    )


def run_training_with_validation(
    train_sequences: Sequence[str],
    train_labels: Sequence[int],
    validation_sequences: Sequence[str],
    validation_labels: Sequence[int],
    config: NeuralTrainingConfig,
    selection_manifest_sha256: str,
    validation_fold: int,
) -> NeuralTrainingResult:
    """Fit one manifest-defined inner fold without accepting test data."""

    if not train_sequences or len(train_sequences) != len(train_labels):
        raise ValueError("training sequences and labels must be non-empty and aligned")
    if not validation_sequences or len(validation_sequences) != len(validation_labels):
        raise ValueError("validation sequences and labels must be non-empty and aligned")
    if not selection_manifest_sha256 or validation_fold < 0:
        raise ValueError("a manifest hash and non-negative validation fold are required")
    contract = _serializable_contract(config)
    contract["selection_manifest_sha256"] = selection_manifest_sha256
    contract["validation_fold"] = validation_fold
    _seed_everything(config.random_seed)
    train_features = encode_one_hot(train_sequences, config.capsule.sequence_length)
    validation_features = encode_one_hot(validation_sequences, config.capsule.sequence_length)
    encode = MODEL_ADAPTERS[config.model_name].encode
    if encode is not None:
        train_features, validation_features = encode(train_features, validation_features, config)
    return _run_training_tensors(
        train_features,
        torch.as_tensor(train_labels, dtype=torch.long),
        validation_features,
        torch.as_tensor(validation_labels, dtype=torch.long),
        config,
        contract,
    )


def run_fixed_epoch_training(
    sequences: Sequence[str],
    labels: Sequence[int],
    config: NeuralTrainingConfig,
    *,
    epochs: int,
    selection_provenance: dict[str, object],
    interrupt_after_epoch: int | None = None,
) -> Path:
    """Fit all supplied training rows for an already selected epoch count.

    This primitive deliberately accepts no evaluation data. Its atomic state is
    sufficient to resume after training but before downstream tracking.
    """

    if not sequences or len(sequences) != len(labels):
        raise ValueError("training sequences and labels must be non-empty and aligned")
    if epochs < 1 or epochs > config.maximum_epochs:
        raise ValueError("selected epochs must be within the configured maximum")
    if interrupt_after_epoch is not None and not 1 <= interrupt_after_epoch < epochs:
        raise ValueError("interrupt_after_epoch must precede the selected final epoch")
    contract = _serializable_contract(config)
    contract.update(
        {
            "stage": "final_fit",
            "selected_epochs": epochs,
            "selection_provenance": selection_provenance,
        }
    )
    contract_hash = hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if config.state_path.exists():
        state = json.loads(config.state_path.read_text(encoding="utf-8"))
        if state.get("contract_sha256") != contract_hash:
            raise ValueError("final-fit contract changed; use new state and checkpoint paths")
        if state.get("status") == "completed":
            if not config.checkpoint_path.is_file():
                raise ValueError("completed final-fit state has no checkpoint")
            return config.checkpoint_path

    _require_one_hot_input(config)
    _seed_everything(config.random_seed)
    device = _resolve_device(config.device)
    features = encode_one_hot(sequences, config.capsule.sequence_length)
    targets = torch.as_tensor(labels, dtype=torch.long)
    generator = torch.Generator().manual_seed(config.random_seed)
    loader = _shuffled_batches(features, targets, config.batch_size, generator, device)
    adapter = MODEL_ADAPTERS[config.model_name]
    model = build_neural_model(config).to(device)
    optimizer = _build_optimizer(model, config)
    scheduler = _build_learning_rate_scheduler(optimizer, config, epochs * len(loader))
    history: list[dict[str, float | int]] = []
    latest_path = _latest_checkpoint_path(config.checkpoint_path)
    start_epoch = 1
    if config.state_path.exists():
        state = json.loads(config.state_path.read_text(encoding="utf-8"))
        history = list(state.get("history", []))
        if not latest_path.is_file():
            raise ValueError("final-fit state exists but latest checkpoint is missing")
        latest = torch.load(latest_path, map_location=device, weights_only=False)
        model.load_state_dict(latest["model_state"])
        optimizer.load_state_dict(latest["optimizer_state"])
        if scheduler is not None:
            scheduler.load_state_dict(latest["scheduler_state"])
        generator.set_state(latest["data_loader_generator_state"].cpu())
        torch.set_rng_state(latest["torch_rng_state"].cpu())
        start_epoch = int(latest["epoch"]) + 1

    for epoch in range(start_epoch, epochs + 1):
        total_loss = _train_epoch(model, adapter, loader, optimizer, _epoch_config(config, epoch), _per_batch(scheduler))
        history.append({"epoch": epoch, "training_loss": total_loss / len(targets)})
        if scheduler is not None and _per_batch(scheduler) is None:
            scheduler.step()
        _save_checkpoint_atomic(
            latest_path, model, optimizer, epoch, generator, scheduler=scheduler
        )
        write_json_atomic(
            config.state_path,
            {
                "status": "running",
                "contract": contract,
                "contract_sha256": contract_hash,
                "epochs_completed": epoch,
                "history": history,
            },
        )
        if epoch == interrupt_after_epoch:
            raise SimulatedFixedEpochInterruption(f"interrupted after epoch {epoch}")
    _save_checkpoint_atomic(config.checkpoint_path, model, optimizer, epochs, scheduler=scheduler)
    write_json_atomic(
        config.state_path,
        {
            "status": "completed",
            "contract": contract,
            "contract_sha256": contract_hash,
            "epochs_completed": epochs,
            "history": history,
        },
    )
    return config.checkpoint_path


def predict_capsprom_checkpoint(
    sequences: Sequence[str], config: NeuralTrainingConfig
) -> NeuralPredictionResult:
    """Run deterministic inference and retain first-layer activations."""

    if not sequences:
        raise ValueError("prediction requires at least one sequence")
    if not config.checkpoint_path.is_file():
        raise ValueError("prediction checkpoint is missing")
    device = _resolve_device(config.device)
    model = build_neural_model(config).to(device)
    if not isinstance(model, CapsProm):
        raise ValueError("capsule row artifacts require a CapsProm model")
    checkpoint = torch.load(config.checkpoint_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state"])
    features = encode_one_hot(sequences, config.capsule.sequence_length).to(device)
    model.eval()
    with torch.no_grad():
        convolution = model.stem_activation(model.convolution(model._channels_first(features)))
        output = model(features)
        positive_scores, predictions = binary_capsule_predictions(output.scores)
    return NeuralPredictionResult(
        capsule_lengths=output.scores.detach().cpu().numpy(),
        positive_scores=positive_scores.detach().cpu().numpy(),
        predictions=predictions.detach().cpu().numpy(),
        first_convolution_activations=convolution.squeeze(2).detach().cpu().numpy(),
    )


def predict_cnnprom_checkpoint(
    sequences: Sequence[str], config: NeuralTrainingConfig
) -> tuple[np.ndarray, np.ndarray]:
    """Return the normalized promoter score and the argmax decision."""

    if not sequences:
        raise ValueError("prediction requires at least one sequence")
    if not config.checkpoint_path.is_file():
        raise ValueError("prediction checkpoint is missing")
    device = _resolve_device(config.device)
    model = build_neural_model(config).to(device)
    if not isinstance(model, CNNPROM_MODELS):
        raise ValueError("this prediction path requires the CNNProm model")
    checkpoint = torch.load(config.checkpoint_path, map_location=device, weights_only=False)
    model.load_state_dict(checkpoint["model_state"])
    features = encode_one_hot(sequences, config.capsule.sequence_length).to(device)
    model.eval()
    with torch.no_grad():
        outputs = model(features)
        scores = cnnprom_log_probabilities(outputs)[:, 1].exp()
        predictions = outputs.argmax(dim=1)
    return scores.cpu().numpy(), predictions.cpu().numpy()


# An object with attach(model) and epoch() -> dict, set only by a pilot that instruments its fits
# (capsprom.dynamic_dimension_pilot, R-746); epoch() adds its keys to the epoch's history row.
EPOCH_PROBE: ContextVar[Any] = ContextVar("EPOCH_PROBE", default=None)


def _run_training_tensors(
    train_features: Tensor,
    train_targets: Tensor,
    validation_features: Tensor,
    validation_targets: Tensor,
    config: NeuralTrainingConfig,
    contract: dict[str, object],
) -> NeuralTrainingResult:
    contract_hash = hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if config.state_path.exists():
        existing = json.loads(config.state_path.read_text(encoding="utf-8"))
        if existing.get("contract_sha256") != contract_hash:
            raise ValueError(
                "neural training contract changed after state creation; use new state and checkpoint paths"
            )
    device = _resolve_device(config.device)
    generator = torch.Generator().manual_seed(config.random_seed)
    train_loader = _shuffled_batches(
        train_features, train_targets, config.batch_size, generator, device
    )
    validation = (validation_features.to(device), validation_targets.to(device))
    adapter = MODEL_ADAPTERS[config.model_name]
    model = build_neural_model(config).to(device)
    optimizer = _build_optimizer(model, config)
    scheduler = _build_learning_rate_scheduler(
        optimizer, config, config.maximum_epochs * len(train_loader)
    )
    best_mcc = -1.0
    best_accuracy = -1.0
    best_validation_loss = float("inf")
    best_epoch = 0
    stale_epochs = 0
    history: list[dict[str, float | int]] = []
    start_epoch = 1
    latest_path = _latest_checkpoint_path(config.checkpoint_path)
    if config.state_path.exists():
        state = json.loads(config.state_path.read_text(encoding="utf-8"))
        history = list(state.get("history", []))
        best_mcc = float(state.get("best_validation_mcc", -1.0))
        best_accuracy = float(state.get("best_validation_accuracy", -1.0))
        best_validation_loss = float(state.get("best_validation_loss", float("inf")))
        best_epoch = int(state.get("best_epoch", 0))
        stale_epochs = int(state.get("stale_epochs", 0))
        if not latest_path.is_file():
            raise ValueError("neural state exists but the latest optimizer checkpoint is missing")
        latest = torch.load(latest_path, map_location=device, weights_only=False)
        model.load_state_dict(latest["model_state"])
        optimizer.load_state_dict(latest["optimizer_state"])
        if scheduler is not None:
            scheduler.load_state_dict(latest["scheduler_state"])
        generator.set_state(latest["data_loader_generator_state"].cpu())
        torch.set_rng_state(latest["torch_rng_state"].cpu())
        start_epoch = int(latest["epoch"]) + 1

    probe = EPOCH_PROBE.get()
    if probe is not None:
        probe.attach(model)
    for epoch in range(start_epoch, config.maximum_epochs + 1):
        epoch_learning_rate = float(optimizer.param_groups[0]["lr"])
        training_loss = _train_epoch(
            model, adapter, train_loader, optimizer, _epoch_config(config, epoch), _per_batch(scheduler)
        )
        validation_metrics = _validate(model, validation, config)
        validation_mcc = validation_metrics["validation_mcc"]
        history.append(
            {
                "epoch": epoch,
                "learning_rate": epoch_learning_rate,
                "training_loss": training_loss / len(train_targets),
                **validation_metrics,
                **(probe.epoch() if probe is not None else {}),
            }
        )
        validation_loss = float(validation_metrics["validation_loss"])
        validation_accuracy = float(validation_metrics["validation_accuracy"])
        if config.selection_metric == "validation_accuracy":
            improved = validation_accuracy > best_accuracy  # the earliest epoch wins a tie
        else:
            improved = validation_mcc > best_mcc or (
                validation_mcc == best_mcc and validation_loss < best_validation_loss
            )
        if improved:
            best_mcc = validation_mcc
            best_accuracy = validation_accuracy
            best_validation_loss = validation_loss
            best_epoch = epoch
            stale_epochs = 0
            _save_checkpoint_atomic(config.checkpoint_path, model, optimizer, epoch, scheduler=scheduler)
        elif config.patience_floor_mcc is None or best_mcc >= config.patience_floor_mcc:
            stale_epochs += 1
        if scheduler is not None and _per_batch(scheduler) is None:
            scheduler.step()
        _save_checkpoint_atomic(
            latest_path, model, optimizer, epoch, generator, scheduler=scheduler
        )
        write_json_atomic(
            config.state_path,
            {
                "contract": contract,
                "contract_sha256": contract_hash,
                "best_epoch": best_epoch,
                "best_validation_mcc": best_mcc,
                "best_validation_loss": best_validation_loss,
                "epochs_completed": epoch,
                "stale_epochs": stale_epochs,
                "history": history,
                **({"best_validation_accuracy": best_accuracy}
                   if config.selection_metric == "validation_accuracy" else {}),
            },
        )
        if stale_epochs >= config.patience:
            break
    return NeuralTrainingResult(best_epoch, best_mcc, len(history), config.checkpoint_path)


def _build_optimizer(model: torch.nn.Module, config: NeuralTrainingConfig) -> torch.optim.Optimizer:
    if config.weight_decay == 0.0:
        return torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    return torch.optim.AdamW(
        model.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )


def _build_learning_rate_scheduler(
    optimizer: torch.optim.Optimizer, config: NeuralTrainingConfig, total_steps: int = 0
) -> torch.optim.lr_scheduler.LRScheduler | None:
    if config.learning_rate_schedule == "onecycle":
        # One-cycle pilot (R-488): torch defaults, stepped after every batch over all epochs;
        # cycle_momentum off so Adam's betas stay fixed and only the rate changes.
        return torch.optim.lr_scheduler.OneCycleLR(
            optimizer, max_lr=config.learning_rate, total_steps=total_steps,
            pct_start=0.3, anneal_strategy="cos", div_factor=25.0,
            final_div_factor=1e4, cycle_momentum=False,
        )  # fmt: skip
    if config.learning_rate_schedule == "exponential":
        return torch.optim.lr_scheduler.ExponentialLR(
            optimizer, gamma=config.learning_rate_decay
        )
    if config.learning_rate_schedule == "linear_warmup":
        assert config.warmup_initial_learning_rate is not None
        return torch.optim.lr_scheduler.LinearLR(
            optimizer,
            start_factor=config.warmup_initial_learning_rate / config.learning_rate,
            end_factor=1.0,
            total_iters=config.warmup_epochs - 1,
        )
    return None


def _per_batch(
    scheduler: torch.optim.lr_scheduler.LRScheduler | None,
) -> torch.optim.lr_scheduler.LRScheduler | None:
    return scheduler if isinstance(scheduler, torch.optim.lr_scheduler.OneCycleLR) else None


def _shuffled_batches(
    features: Tensor,
    targets: Tensor,
    batch_size: int,
    generator: torch.Generator,
    device: torch.device,
) -> DataLoader:
    """Shuffled batches in the index order of `DataLoader(shuffle=True, generator=...)`.

    The tensors go to the device once and each batch is one indexed read, instead of
    one read per row, a stack, and a host-to-device copy. The sampler and the generator
    draws are those of the default loader, so the batch sequence is unchanged.
    """

    dataset = TensorDataset(features.to(device), targets.to(device))
    sampler = BatchSampler(
        RandomSampler(dataset, generator=generator), batch_size, drop_last=False
    )
    return DataLoader(dataset, sampler=sampler, batch_size=None, generator=generator)


def shift_windows(features: Tensor, shifts: Tensor) -> Tensor:
    """Row i of `[batch, length, channels]` moved by `shifts[i]` positions (positive: downstream);
    positions shifted in from outside the window are zero."""

    length = features.shape[1]
    source = torch.arange(length, device=features.device) - shifts.to(features.device)[:, None]
    inside = (source >= 0) & (source < length)
    moved = features.gather(1, source.clamp(0, length - 1)[..., None].expand_as(features))
    return moved * inside[..., None].to(features.dtype)


def _epoch_config(config: NeuralTrainingConfig, epoch: int) -> NeuralTrainingConfig:
    """The config of one training epoch: trimming is off before `trim_start_epoch` (pilot Z)."""

    if config.trim_fraction == 0.0 or epoch >= config.trim_start_epoch:
        return config
    return replace(config, trim_fraction=0.0)


def _train_epoch(
    model: nn.Module,
    adapter: ModelAdapter,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    config: NeuralTrainingConfig,
    batch_scheduler: torch.optim.lr_scheduler.LRScheduler | None = None,
) -> float:
    """Run one epoch and return the sum of per-batch mean losses weighted by batch size."""

    model.train()
    losses: list[tuple[Tensor, int]] = []
    for batch_features, batch_labels in loader:
        if config.shift_augmentation:  # pilot K (K3); draws from the global stream the checkpoint keeps
            shifts = torch.randint(-config.shift_augmentation, config.shift_augmentation + 1, (len(batch_labels),))
            batch_features = shift_windows(batch_features, shifts)
        optimizer.zero_grad(set_to_none=True)
        loss, _ = adapter.loss(model, batch_features, batch_labels, config)
        loss.backward()
        optimizer.step()
        if batch_scheduler is not None:
            batch_scheduler.step()
        losses.append((loss.detach(), len(batch_labels)))
    # Read the losses after the epoch so an accelerator is not synchronized every step.
    total = 0.0
    for loss, size in losses:
        total += float(loss) * size
    return total


def _capsule_loss(
    model: nn.Module, features: Tensor, labels: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Any]:
    if model.training and config.robust_loss:
        return _robust_capsule_loss(model, features, labels, config)
    output = model(features, labels=labels)
    if model.training and config.negative_class_weight != 1.0:  # pilot V; reconstruction is off
        positive = labels.to(output.scores.device) == 1
        weights = torch.where(positive, 1.0, config.negative_class_weight).to(output.scores.dtype)
        return margin_loss(labels, output.scores, sample_weights=weights), output
    loss = capsprom_loss(
        output, labels, features, config.reconstruction_weight, config.reconstruction_reduction
    )
    return loss, output


def _robust_capsule_loss(
    model: nn.Module, features: Tensor, labels: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Any]:
    """Pilot Z training loss: weighted mean of the smoothed per-row margin loss over kept rows."""

    intergenic = labels == 2
    target = torch.where(intergenic, 0, labels)
    output = model(features, labels=target)
    scores = output.scores
    target = target.to(scores.device)
    rows = margin_loss_rows(target, scores)
    if config.label_smoothing:
        rows = (1.0 - config.label_smoothing) * rows + config.label_smoothing * margin_loss_rows(1 - target, scores)
    weights = torch.where(intergenic.to(scores.device), config.intergenic_negative_weight, 1.0).to(scores.dtype)
    dropped = int(config.trim_fraction * len(rows))
    if dropped:
        weights = weights.clone()
        weights[torch.topk(rows.detach(), dropped).indices] = 0.0
    return (weights * rows).sum() / weights.sum(), output


def _capsule_decide(output: Any) -> Tensor:
    scores = output.scores
    return (scores[:, 0] >= 0.5).long() if scores.shape[1] == 1 else scores.argmax(1)


def _capsule_extras(output: Any, labels: Tensor, predictions: Tensor) -> dict[str, float]:
    if output.scores.shape[1] != 2:
        return {}
    return _capsule_score_metrics(output.scores, labels, predictions)


def _cnnprom_loss(
    model: nn.Module, features: Tensor, labels: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Any]:
    outputs = model(features)
    return cnnprom_loss(outputs, labels), outputs


def _logit_loss(
    model: nn.Module, features: Tensor, labels: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Any]:
    logits = model(features)
    return torch.nn.functional.binary_cross_entropy_with_logits(logits, labels.float()), logits


_CAPSULE_ADAPTER = ModelAdapter(
    build=lambda config: CapsProm(config.capsule),
    loss=_capsule_loss,
    decide=_capsule_decide,
    validation_extras=_capsule_extras,
)
for _name in ("capsprom_original_1c", "capsprom_2c", "capsprom_basic"):
    register_model(_name, _CAPSULE_ADAPTER)
register_model(
    "cnn_control",
    ModelAdapter(
        build=lambda config: SequenceCnnControl(
            sequence_length=config.capsule.sequence_length,
            input_channels=config.capsule.input_channels,
            filters=config.capsule.convolution_filters,
            kernel_size=config.capsule.convolution_kernel,
        ),
        loss=_logit_loss,
        decide=lambda logits: (torch.sigmoid(logits) >= 0.5).long(),
    ),
)
register_model(
    "cnnprom_ecoli",
    ModelAdapter(
        build=lambda config: CnnProm(config.cnnprom),
        loss=_cnnprom_loss,
        decide=lambda outputs: outputs.argmax(1),
    ),
)
register_model(
    "cnnprom_layered",
    ModelAdapter(
        build=lambda config: CnnPromLayered(config.cnnprom_layered),
        loss=_cnnprom_loss,
        decide=lambda outputs: outputs.argmax(1),
    ),
)


def _variant_build(config: NeuralTrainingConfig) -> nn.Module:
    assert config.capsprom_variant is not None
    return build_variant(config.model_name, config.capsule, config.capsprom_variant)


def _decision_loss(
    model: nn.Module, features: Tensor, labels: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Any]:
    output = model(features)
    return decision_loss(output, labels), output


def _branch_encode(
    train: Tensor, validation: Tensor, config: NeuralTrainingConfig
) -> tuple[Tensor, Tensor]:
    assert config.capsprom_variant is not None
    return pack_branch_inputs(train, validation, permutation_seed=config.capsprom_variant.permutation_seed)


def _require_one_hot_input(config: NeuralTrainingConfig) -> None:
    if MODEL_ADAPTERS[config.model_name].encode is not None:
        raise ValueError(f"{config.model_name} trains only through run_training_with_validation")


for _name in TOKEN_MODELS:
    register_model(
        _name,
        ModelAdapter(build=_variant_build, loss=_capsule_loss, decide=_capsule_decide,
                     validation_extras=_capsule_extras),
    )
for _name in BRANCH_MODELS:
    _decision = _name == "capsprom_branch_decision"
    register_model(
        _name,
        ModelAdapter(
            build=_variant_build,
            loss=_decision_loss if _decision else _capsule_loss,
            decide=(lambda output: output.logits.argmax(1)) if _decision else _capsule_decide,
            validation_extras=None if _decision else _capsule_extras,
            encode=_branch_encode,
        ),
    )
assert set(VARIANT_MODELS) <= set(MODEL_ADAPTERS)

# Pilot K (K1, K2): the A4 branch on a G3 lock (LockBranchCapsProm), on the capsule loss.
for _name in LOCK_BRANCH_MODELS:
    register_model(
        _name,
        ModelAdapter(build=_variant_build, loss=_capsule_loss, decide=_capsule_decide,
                     validation_extras=_capsule_extras, encode=_branch_encode),
    )

# Pilot Q: Efficient-CapsNet arms on the stem of a G3 lock (capsprom_efficient.py).
for _name in EFFICIENT_MODELS:
    register_model(
        _name,
        ModelAdapter(build=lambda config: build_efficient(config.model_name, config.capsule),
                     loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
    )


# Content-pooling stage 2: T3 with the class layer of content_pool.py (proposal section 9a).
for _name in CONTENT_MODELS:
    register_model(
        _name,
        ModelAdapter(build=lambda config: ContentCapsProm(config.capsule, **CONTENT_MODELS[config.model_name]),
                     loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
    )


def _validate(
    model: nn.Module, validation: tuple[Tensor, Tensor], config: NeuralTrainingConfig
) -> dict[str, float | int]:
    features, labels = validation
    adapter = MODEL_ADAPTERS[config.model_name]
    model.eval()
    with torch.no_grad():
        loss, output = adapter.loss(model, features, labels, config)
        predictions = adapter.decide(output)
    true = labels.detach().cpu().numpy()
    predicted = predictions.detach().cpu().numpy()
    tn, fp, fn, tp = confusion_matrix(true, predicted, labels=[0, 1]).ravel()
    metrics: dict[str, float | int] = {
        "validation_loss": float(loss),
        "validation_mcc": float(matthews_corrcoef(true, predicted)),
        "validation_accuracy": float(accuracy_score(true, predicted)),
        "validation_balanced_accuracy": float(balanced_accuracy_score(true, predicted)),
        "validation_true_negative": int(tn),
        "validation_false_positive": int(fp),
        "validation_false_negative": int(fn),
        "validation_true_positive": int(tp),
    }
    if adapter.validation_extras is not None:
        metrics.update(adapter.validation_extras(output, labels, predictions))
    return metrics


def _capsule_score_metrics(
    scores: Tensor, labels: Tensor, predictions: Tensor
) -> dict[str, float]:
    rows = torch.arange(len(labels), device=scores.device)
    correct = scores[rows, labels]
    incorrect = scores[rows, 1 - labels]
    metrics = {
        "validation_capsule_0_norm_mean": float(scores[:, 0].mean()),
        "validation_capsule_1_norm_mean": float(scores[:, 1].mean()),
        "validation_correct_capsule_norm_mean": float(correct.mean()),
        "validation_incorrect_capsule_norm_mean": float(incorrect.mean()),
        "validation_correct_minus_incorrect_mean": float((correct - incorrect).mean()),
        "validation_predicted_positive_fraction": float(predictions.float().mean()),
    }
    for true_class in (0, 1):
        subset = labels == true_class
        metrics[f"validation_true_{true_class}_capsule_0_norm_mean"] = float(
            scores[subset, 0].mean()
        )
        metrics[f"validation_true_{true_class}_capsule_1_norm_mean"] = float(
            scores[subset, 1].mean()
        )
    return metrics


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
    torch.use_deterministic_algorithms(True)


def _resolve_device(requested: str) -> torch.device:
    if requested == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if requested == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA was requested but is not available")
    return torch.device(requested)


def _save_checkpoint_atomic(
    path: Path,
    model: nn.Module,
    optimizer: torch.optim.Optimizer,
    epoch: int,
    generator: torch.Generator | None = None,
    scheduler: torch.optim.lr_scheduler.LRScheduler | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        payload = {
            "epoch": epoch,
            "model_state": model.state_dict(),
            "optimizer_state": optimizer.state_dict(),
        }
        if generator is not None:
            payload["data_loader_generator_state"] = generator.get_state()
            payload["torch_rng_state"] = torch.get_rng_state()
        if scheduler is not None:
            payload["scheduler_state"] = scheduler.state_dict()
        torch.save(payload, temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _serializable_contract(config: NeuralTrainingConfig) -> dict[str, object]:
    payload = asdict(config)
    # Absent for every other model, so existing state hashes stay valid.
    if config.cnnprom is None:
        payload.pop("cnnprom")
    if config.cnnprom_layered is None:
        payload.pop("cnnprom_layered")
    if config.capsprom_variant is None:
        payload.pop("capsprom_variant")
    # The residual stem axis (R-416) is absent at B = 0, so earlier state hashes stay valid.
    for block in ("capsule", "cnnprom_layered"):
        if isinstance(payload.get(block), dict) and payload[block]["stem_residual_blocks"] == 0:
            payload[block].pop("stem_residual_blocks")
        if isinstance(payload.get(block), dict) and payload[block]["stem_residual_variant"] == "post_add":
            payload[block].pop("stem_residual_variant")  # R-486; the default block, as before
    # N0 and F1 (R-444) are absent when off, so earlier state hashes stay valid.
    if isinstance(payload.get("capsule"), dict):
        for field in ("stem_normalization", "vote_scaling"):
            if payload["capsule"].get(field) == "none":
                payload["capsule"].pop(field)
        if payload["capsule"].get("stem_dropout") == 0.0:  # R-525; absent when off, as above
            payload["capsule"].pop("stem_dropout")
        if payload["capsule"].get("vote_init_gain") == 1.0:  # R-578; absent when off, as above
            payload["capsule"].pop("vote_init_gain")
        if payload["capsule"].get("class_bias") == "none":
            payload["capsule"].pop("class_bias")
        if payload["capsule"].get("primary_normalization") == "none":  # R-706; absent when off, as above
            payload["capsule"].pop("primary_normalization")
        if payload["capsule"].get("stem_activation") == "relu":  # pilot K (K4); absent when off, as above
            payload["capsule"].pop("stem_activation")
    if config.selection_metric == "validation_mcc":
        payload.pop("selection_metric")
    if config.weight_decay == 0.0:  # absent for Adam, so earlier state hashes stay valid
        payload.pop("weight_decay")
    if config.negative_class_weight == 1.0:  # absent when off, as above
        payload.pop("negative_class_weight")
    for name, off in (("label_smoothing", 0.0), ("trim_fraction", 0.0), ("intergenic_negative_weight", 1.0)):
        if getattr(config, name) == off:  # pilot Z; absent when off, as above
            payload.pop(name)
    if config.trim_fraction == 0.0:
        payload.pop("trim_start_epoch")
    if config.patience_floor_mcc is None:  # F3 (R-713); absent when off, as above
        payload.pop("patience_floor_mcc")
    if config.shift_augmentation == 0:  # pilot K (K3); absent when off, as above
        payload.pop("shift_augmentation")
    if config.contract_version == 2:
        payload.pop("contract_version")
        payload.pop("reconstruction_reduction")
        capsule = payload["capsule"]
        if isinstance(capsule, dict):
            capsule.pop("decoder_mode")
            if capsule.get("routing_gradient_mode") == "full":
                capsule.pop("routing_gradient_mode")
        payload["neural_runner_version"] = 2
        payload.pop("learning_rate_schedule")
        payload.pop("learning_rate_decay")
        payload.pop("warmup_initial_learning_rate")
        payload.pop("warmup_epochs")
        payload.pop("device")
    elif config.contract_version == 3:
        payload["neural_runner_version"] = 3
        payload.pop("learning_rate_schedule")
        payload.pop("learning_rate_decay")
        payload.pop("warmup_initial_learning_rate")
        payload.pop("warmup_epochs")
        payload.pop("device")
    elif config.contract_version == 4:
        payload["neural_runner_version"] = 4
        payload.pop("warmup_initial_learning_rate")
        payload.pop("warmup_epochs")
        payload.pop("device")
    elif config.contract_version == 5:
        payload["neural_runner_version"] = 5
        payload.pop("warmup_initial_learning_rate")
        payload.pop("warmup_epochs")
        payload.pop("device")
    elif config.contract_version == 6:
        payload["neural_runner_version"] = 6
        payload.pop("device")
    else:
        payload["neural_runner_version"] = NEURAL_RUNNER_VERSION
    payload["checkpoint_path"] = config.checkpoint_path.as_posix()
    payload["state_path"] = config.state_path.as_posix()
    return payload


def _latest_checkpoint_path(best_path: Path) -> Path:
    return best_path.with_name(f"{best_path.stem}.latest{best_path.suffix}")

# Pilot R: RC-equivariant CapsProm and RC augmentation of the locked CapsProm (capsprom_rc.py).
RC_MODELS = {"capsprom_rc": "oriented", "capsprom_rc_invariant": "invariant"}
for _name, _head in RC_MODELS.items():
    register_model(
        _name,
        ModelAdapter(build=lambda config, head=_head: CapsPromRC(CapsPromRCConfig(**asdict(config.capsule), head=head)),
                     loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
    )
# Pilot U (R-535, R-553): the signed tied head, b = 8 of 16 class-pose components of type "-1",
# with the oriented readout bias (U2) or without it (U3).
SIGNED_MINUS_DIMS = 8
for _name, _bias in (("capsprom_rc_signed", True), ("capsprom_rc_signed_unbiased", False)):
    register_model(
        _name,
        ModelAdapter(build=lambda config, bias=_bias: CapsPromRC(CapsPromRCConfig(
            **asdict(config.capsule), head="signed", rc_minus_dims=SIGNED_MINUS_DIMS, oriented_bias=bias)),
                     loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
    )  # fmt: skip
register_model(
    "capsprom_basic_rcaug",
    ModelAdapter(build=lambda config: RCAugmented(MODEL_ADAPTERS["capsprom_basic"].build(config)),
                 loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
)
# Pilot W (R-560 to R-568): OrthCaps pruning, orthogonal votes with a class gain, and the full head.
from .models.capsprom_orth import ORTH_MODELS, ORTHCAPS_MODEL, build_orth  # noqa: E402

for _name in (*ORTH_MODELS, ORTHCAPS_MODEL):
    register_model(
        _name,
        ModelAdapter(build=lambda config, name=_name: build_orth(name, config.capsule),
                     loss=_capsule_loss, decide=_capsule_decide, validation_extras=_capsule_extras),
    )  # fmt: skip
