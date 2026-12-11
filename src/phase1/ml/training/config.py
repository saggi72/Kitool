"""Training configuration (M25.1 Plan C).

The configuration is externalized as YAML so a training run is
reproducible: the same config and the same dataset version give the same
run. The config never hard-codes a model architecture: the backend is a
field.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

# Training backends.
BACKEND_YOLO = "yolo"
BACKEND_TORCH = "torch"
BACKEND_BASELINE = "baseline"

BACKENDS = {BACKEND_YOLO, BACKEND_TORCH, BACKEND_BASELINE}

# Task types.
TASK_DETECTION = "detection"
TASK_SEGMENTATION = "segmentation"
TASK_CLASSIFICATION = "classification"

TASKS = {TASK_DETECTION, TASK_SEGMENTATION, TASK_CLASSIFICATION}


@dataclass
class TrainingConfig:
    """One training run configuration."""

    run_id: str = ""
    backend: str = BACKEND_BASELINE
    task: str = TASK_DETECTION
    architecture: str = ""
    pretrained: str = ""
    dataset_id: str = ""
    dataset_version: str = ""
    classes: list[str] = field(default_factory=list)
    input_size: int = 640
    batch_size: int = 8
    epochs: int = 10
    optimizer: str = "adam"
    learning_rate: float = 0.001
    augmentation: dict = field(default_factory=dict)
    device: str = "cpu"
    seed: int = 42
    output_dir: str = ""

    def __post_init__(self) -> None:
        if self.backend not in BACKENDS:
            raise ValueError(f"Unknown backend: {self.backend}")
        if self.task not in TASKS:
            raise ValueError(f"Unknown task: {self.task}")

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "backend": self.backend,
            "task": self.task,
            "architecture": self.architecture,
            "pretrained": self.pretrained,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "classes": list(self.classes),
            "input_size": self.input_size,
            "batch_size": self.batch_size,
            "epochs": self.epochs,
            "optimizer": self.optimizer,
            "learning_rate": self.learning_rate,
            "augmentation": dict(self.augmentation),
            "device": self.device,
            "seed": self.seed,
            "output_dir": self.output_dir,
        }


def load_training_config(path: Path) -> TrainingConfig:
    """Read a training config from YAML."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    known = {
        key: value for key, value in data.items()
        if key in TrainingConfig.__dataclass_fields__
    }
    return TrainingConfig(**known)


def save_training_config(config: TrainingConfig, path: Path) -> None:
    """Write a training config as YAML."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        yaml.safe_dump(config.to_dict(), sort_keys=False),
        encoding="utf-8",
    )
