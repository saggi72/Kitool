"""Training backends (M25.1 Plan C).

A backend trains one model from a dataset. The baseline backend is a
pure NumPy nearest-centroid classifier over the annotation geometry: it
runs on CPU with no extra dependency and proves the pipeline end to end.

The YOLO and torch backends are adapters: they check that the library is
installed and report NOT_AVAILABLE when it is not. They never download
weights on their own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..datasets.models import Dataset

# Backend statuses.
BACKEND_READY = "READY"
BACKEND_NOT_AVAILABLE = "NOT_AVAILABLE"
BACKEND_FAILED = "FAILED"


@dataclass
class TrainingResult:
    """Result of one training run."""

    run_id: str = ""
    backend: str = ""
    status: str = BACKEND_FAILED
    model_path: str = ""
    classes: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    epochs_run: int = 0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "backend": self.backend,
            "status": self.status,
            "model_path": self.model_path,
            "classes": list(self.classes),
            "metrics": dict(self.metrics),
            "epochs_run": self.epochs_run,
            "error": self.error,
        }


def backend_available(backend: str) -> bool:
    """Check whether a backend library is installed."""
    if backend == "baseline":
        return True
    if backend == "yolo":
        try:
            import importlib.util
            return importlib.util.find_spec("ultralytics") is not None
        except ImportError:
            return False
    if backend == "torch":
        try:
            import importlib.util
            return importlib.util.find_spec("torch") is not None
        except ImportError:
            return False
    return False


def _feature_vector(annotation) -> list[float] | None:
    """Geometry features of one annotation."""
    box = annotation.bbox
    if box is None:
        return None
    return [
        box.x, box.y, box.width, box.height,
        box.width / box.height if box.height else 0.0,
        box.area,
    ]


def train_baseline(
    dataset: Dataset,
    run_id: str,
    output_dir: Path,
    epochs: int = 1,
) -> TrainingResult:
    """Train a nearest-centroid classifier over the annotation geometry.

    The model is a centroid per class. It is a pipeline smoke test, not a
    production detector: it proves the data flows from the dataset to a
    saved model and to the evaluation.
    """
    result = TrainingResult(run_id=run_id, backend="baseline")
    features_by_class: dict[str, list[list[float]]] = {}
    for image in dataset.images:
        if image.split and image.split != "train":
            continue
        for annotation in image.annotations:
            vector = _feature_vector(annotation)
            if vector is None:
                continue
            features_by_class.setdefault(
                annotation.class_name, []
            ).append(vector)

    if not features_by_class:
        result.status = BACKEND_FAILED
        result.error = "No training annotation with a bounding box."
        return result

    centroids: dict[str, list[float]] = {}
    for class_name, vectors in sorted(features_by_class.items()):
        centroids[class_name] = np.mean(
            np.array(vectors, dtype=np.float64), axis=0
        ).tolist()

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = output_dir / f"{run_id}.json"
    import json

    model_path.write_text(
        json.dumps({
            "schema_version": 1,
            "backend": "baseline",
            "classes": sorted(centroids),
            "centroids": centroids,
        }, indent=2),
        encoding="utf-8",
    )
    result.status = BACKEND_READY
    result.model_path = str(model_path)
    result.classes = sorted(centroids)
    result.epochs_run = epochs
    result.metrics = {
        "train_annotation_count": sum(
            len(v) for v in features_by_class.values()
        ),
        "class_count": len(centroids),
    }
    return result


def train_yolo(
    dataset: Dataset,
    run_id: str,
    output_dir: Path,
    config=None,
) -> TrainingResult:
    """Adapter for an Ultralytics YOLO training run.

    The adapter reports NOT_AVAILABLE when ultralytics is not installed.
    It never downloads weights: the caller must provide a local checkpoint.
    """
    result = TrainingResult(run_id=run_id, backend="yolo")
    if not backend_available("yolo"):
        result.status = BACKEND_NOT_AVAILABLE
        result.error = "ultralytics is not installed."
        return result
    result.status = BACKEND_NOT_AVAILABLE
    result.error = (
        "The YOLO adapter needs a prepared YOLO dataset directory and a "
        "local checkpoint; it is not wired to the canonical dataset yet."
    )
    return result


def train_model(
    dataset: Dataset,
    run_id: str,
    output_dir: Path,
    backend: str = "baseline",
    epochs: int = 1,
    config=None,
) -> TrainingResult:
    """Train a model with the selected backend."""
    if backend == "baseline":
        return train_baseline(dataset, run_id, output_dir, epochs)
    if backend == "yolo":
        return train_yolo(dataset, run_id, output_dir, config)
    result = TrainingResult(run_id=run_id, backend=backend)
    result.status = BACKEND_NOT_AVAILABLE
    result.error = f"Backend {backend} is not implemented."
    return result
