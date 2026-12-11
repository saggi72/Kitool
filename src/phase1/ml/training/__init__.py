"""Training and evaluation framework (M25.1 Plan C).

Trains a model from a dataset version, evaluates it on the test split and
registers it. The baseline backend runs on CPU with no extra dependency;
the YOLO and torch backends are adapters that report NOT_AVAILABLE when
the library is missing.
"""
from .anomaly_baseline import (
    AnomalyBaseline,
    AnomalyFinding,
    PlacementFeatures,
    detect_placement_anomalies,
    extract_features,
    fit_baseline,
    score_features,
)
from .backend import (
    BACKEND_FAILED,
    BACKEND_NOT_AVAILABLE,
    BACKEND_READY,
    TrainingResult,
    backend_available,
    train_baseline,
    train_model,
    train_yolo,
)
from .config import (
    BACKEND_BASELINE,
    BACKEND_TORCH,
    BACKEND_YOLO,
    BACKENDS,
    TASK_CLASSIFICATION,
    TASK_DETECTION,
    TASK_SEGMENTATION,
    TASKS,
    TrainingConfig,
    load_training_config,
    save_training_config,
)
from .evaluation import (
    DetectionMetrics,
    box_iou,
    evaluate_anomaly,
    evaluate_classifier,
)
from .registry import (
    EXPERIMENTAL,
    MIN_VALIDATED_F1,
    PRODUCTION_CANDIDATE,
    REJECTED,
    STATUSES,
    TRAINED,
    VALIDATED,
    ModelEntry,
    ModelRegistry,
    file_sha256,
    validation_decision,
)

__all__ = [
    "AnomalyBaseline",
    "AnomalyFinding",
    "BACKENDS",
    "BACKEND_BASELINE",
    "BACKEND_FAILED",
    "BACKEND_NOT_AVAILABLE",
    "BACKEND_READY",
    "BACKEND_TORCH",
    "BACKEND_YOLO",
    "DetectionMetrics",
    "EXPERIMENTAL",
    "MIN_VALIDATED_F1",
    "ModelEntry",
    "ModelRegistry",
    "PRODUCTION_CANDIDATE",
    "PlacementFeatures",
    "REJECTED",
    "STATUSES",
    "TASKS",
    "TASK_CLASSIFICATION",
    "TASK_DETECTION",
    "TASK_SEGMENTATION",
    "TRAINED",
    "TrainingConfig",
    "TrainingResult",
    "VALIDATED",
    "backend_available",
    "box_iou",
    "detect_placement_anomalies",
    "evaluate_anomaly",
    "evaluate_classifier",
    "extract_features",
    "file_sha256",
    "fit_baseline",
    "load_training_config",
    "save_training_config",
    "score_features",
    "train_baseline",
    "train_model",
    "train_yolo",
    "validation_decision",
]
