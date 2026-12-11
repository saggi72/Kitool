"""M25.1 Plan C tests: training, evaluation, registry, anomaly baseline."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.ml.datasets import (  # noqa: E402
    Annotation,
    BoundingBox,
    Dataset,
    DatasetImage,
    split_dataset,
)
from phase1.ml.training import (  # noqa: E402
    BACKEND_FAILED,
    BACKEND_NOT_AVAILABLE,
    BACKEND_READY,
    EXPERIMENTAL,
    MIN_VALIDATED_F1,
    TRAINED,
    VALIDATED,
    AnomalyBaseline,
    ModelEntry,
    ModelRegistry,
    TrainingConfig,
    backend_available,
    box_iou,
    detect_placement_anomalies,
    evaluate_anomaly,
    evaluate_classifier,
    extract_features,
    file_sha256,
    fit_baseline,
    load_training_config,
    save_training_config,
    score_features,
    train_baseline,
    train_model,
    train_yolo,
    validation_decision,
)


def _dataset() -> Dataset:
    """A small dataset with two classes and a test split."""
    dataset = Dataset(dataset_id="D1", classes=["resistor", "capacitor"])
    for index in range(1, 5):
        dataset.images.append(DatasetImage(
            image_id=f"I{index}", file=f"{index}.png",
            board_id=f"B{index}",
            annotations=[
                Annotation(
                    class_id=0, class_name="resistor",
                    bbox=BoundingBox(x=10, y=10, width=6, height=3),
                ),
                Annotation(
                    class_id=1, class_name="capacitor",
                    bbox=BoundingBox(x=30, y=10, width=4, height=4),
                ),
            ],
        ))
    split_dataset(dataset, seed=42)
    return dataset


# --- config ---------------------------------------------------------------

def test_config_validates_backend():
    with pytest.raises(ValueError, match="backend"):
        TrainingConfig(backend="BOGUS")


def test_config_validates_task():
    with pytest.raises(ValueError, match="task"):
        TrainingConfig(task="BOGUS")


def test_config_roundtrip(tmp_path):
    config = TrainingConfig(
        run_id="R1", backend="baseline", dataset_id="D1",
        classes=["r"], epochs=5,
    )
    path = tmp_path / "config.yaml"
    save_training_config(config, path)
    loaded = load_training_config(path)
    assert loaded.run_id == "R1"
    assert loaded.epochs == 5
    assert loaded.classes == ["r"]


def test_config_to_dict():
    data = TrainingConfig(run_id="R1").to_dict()
    assert data["schema_version"] == 1
    assert data["backend"] == "baseline"


# --- backend --------------------------------------------------------------

def test_backend_baseline_available():
    assert backend_available("baseline")


def test_backend_yolo_available():
    """ultralytics is installed in this environment."""
    assert backend_available("yolo")


def test_train_baseline(tmp_path):
    dataset = _dataset()
    result = train_baseline(dataset, "R1", tmp_path)
    assert result.status == BACKEND_READY
    assert result.classes == ["capacitor", "resistor"]
    assert Path(result.model_path).is_file()
    model = json.loads(Path(result.model_path).read_text(encoding="utf-8"))
    assert "centroids" in model


def test_train_baseline_no_annotations(tmp_path):
    dataset = Dataset(dataset_id="D1")
    dataset.images.append(DatasetImage(image_id="I1", file="a.png"))
    result = train_baseline(dataset, "R1", tmp_path)
    assert result.status == BACKEND_FAILED


def test_train_yolo_not_available(tmp_path):
    result = train_yolo(_dataset(), "R1", tmp_path)
    assert result.status == BACKEND_NOT_AVAILABLE


def test_train_model_dispatch(tmp_path):
    result = train_model(_dataset(), "R1", tmp_path, backend="baseline")
    assert result.status == BACKEND_READY


def test_train_model_unknown_backend(tmp_path):
    result = train_model(_dataset(), "R1", tmp_path, backend="torch")
    assert result.status == BACKEND_NOT_AVAILABLE


# --- evaluation -----------------------------------------------------------

def test_box_iou_identical():
    box = BoundingBox(x=0, y=0, width=10, height=10)
    assert box_iou(box, box) == pytest.approx(1.0)


def test_box_iou_disjoint():
    a = BoundingBox(x=0, y=0, width=10, height=10)
    b = BoundingBox(x=20, y=20, width=10, height=10)
    assert box_iou(a, b) == 0.0


def test_box_iou_partial():
    a = BoundingBox(x=0, y=0, width=10, height=10)
    b = BoundingBox(x=5, y=0, width=10, height=10)
    # Intersection 50, union 150.
    assert box_iou(a, b) == pytest.approx(50 / 150)


def test_box_iou_none():
    assert box_iou(None, None) == 0.0


def test_evaluate_classifier(tmp_path):
    dataset = _dataset()
    result = train_baseline(dataset, "R1", tmp_path)
    model = json.loads(Path(result.model_path).read_text(encoding="utf-8"))
    metrics = evaluate_classifier(dataset, model, split="test")
    # The baseline memorises the geometry, so the test split matches.
    assert metrics.status == "COMPLETED"
    assert metrics.evaluated > 0
    assert metrics.f1 == pytest.approx(1.0)


def test_evaluate_classifier_no_test_split(tmp_path):
    dataset = _dataset()
    result = train_baseline(dataset, "R1", tmp_path)
    model = json.loads(Path(result.model_path).read_text(encoding="utf-8"))
    metrics = evaluate_classifier(dataset, model, split="val")
    if metrics.evaluated == 0:
        assert metrics.status == "NOT_VERIFIED"


def test_evaluate_anomaly():
    metrics = evaluate_anomaly(
        [True, True, False, False], [True, False, True, False]
    )
    assert metrics["true_positives"] == 1
    assert metrics["false_positives"] == 1
    assert metrics["false_negatives"] == 1
    assert metrics["precision"] == pytest.approx(0.5)


def test_evaluate_anomaly_length_mismatch():
    metrics = evaluate_anomaly([True], [True, False])
    assert metrics["status"] == "NOT_VERIFIED"


# --- registry -------------------------------------------------------------

def test_registry_register(tmp_path):
    registry = ModelRegistry(tmp_path / "models.json")
    entry = registry.register(ModelEntry(model_id="M1"))
    assert entry.training_timestamp
    assert registry.get("M1") is not None


def test_registry_persists(tmp_path):
    path = tmp_path / "models.json"
    ModelRegistry(path).register(ModelEntry(model_id="M1"))
    assert ModelRegistry(path).get("M1") is not None


def test_registry_invalid_status():
    with pytest.raises(ValueError, match="status"):
        ModelEntry(model_id="M1", status="BOGUS")


def test_registry_set_status(tmp_path):
    registry = ModelRegistry(tmp_path / "models.json")
    registry.register(ModelEntry(model_id="M1"))
    entry = registry.set_status("M1", VALIDATED)
    assert entry.status == VALIDATED


def test_registry_set_status_unknown(tmp_path):
    registry = ModelRegistry(tmp_path / "models.json")
    assert registry.set_status("M9", VALIDATED) is None


def test_validation_decision_pass():
    status, reason = validation_decision({"f1": 0.8})
    assert status == VALIDATED
    assert "threshold" in reason


def test_validation_decision_fail():
    status, reason = validation_decision({"f1": 0.2})
    assert status == TRAINED


def test_validation_decision_not_verified():
    status, _ = validation_decision({"status": "NOT_VERIFIED"})
    assert status == TRAINED


def test_min_validated_f1_sane():
    assert 0 < MIN_VALIDATED_F1 < 1


def test_file_sha256(tmp_path):
    path = tmp_path / "model.json"
    path.write_text("{}")
    assert len(file_sha256(path)) == 64


def test_model_entry_to_dict():
    data = ModelEntry(model_id="M1", status=EXPERIMENTAL).to_dict()
    assert data["model_id"] == "M1"
    assert data["status"] == EXPERIMENTAL


# --- anomaly baseline -----------------------------------------------------

def _footprints():
    return [
        {"reference": "U1", "x_mm": 20.0, "y_mm": 20.0},
        {"reference": "C1", "x_mm": 26.0, "y_mm": 20.0},
        {"reference": "C2", "x_mm": 20.0, "y_mm": 26.0},
        {"reference": "R1", "x_mm": 80.0, "y_mm": 50.0},  # isolated
    ]


BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 60.0}


def test_extract_features():
    features = extract_features(_footprints(), BOARD)
    assert len(features) == 4
    by_ref = {f.reference: f for f in features}
    assert by_ref["U1"].nearest_neighbor_mm == pytest.approx(6.0)
    assert by_ref["R1"].isolated


def test_extract_features_empty():
    assert extract_features([], BOARD) == []


def test_fit_baseline():
    features = extract_features(_footprints(), BOARD)
    baseline = fit_baseline(features)
    assert baseline.status == "FITTED"
    assert baseline.sample_count == 4
    assert len(baseline.mean) == 3


def test_fit_baseline_too_few():
    features = extract_features([{"reference": "U1", "x_mm": 1, "y_mm": 1}],
                                BOARD)
    baseline = fit_baseline(features)
    assert baseline.status == "NOT_FITTED"


def test_score_features_isolated():
    features = extract_features(_footprints(), BOARD)
    baseline = fit_baseline(features)
    findings = score_features(features, baseline)
    types = {f.anomaly_type for f in findings}
    assert "ISOLATED_COMPONENT" in types


def test_score_features_not_fitted():
    features = extract_features(_footprints(), BOARD)
    assert score_features(features, AnomalyBaseline()) == []


def test_detect_placement_anomalies():
    findings = detect_placement_anomalies(_footprints(), BOARD)
    assert findings
    assert all(f.severity == "MINOR" for f in findings)


def test_anomaly_finding_to_dict():
    findings = detect_placement_anomalies(_footprints(), BOARD)
    data = findings[0].to_dict()
    assert data["reference"]
    assert data["anomaly_type"]


# --- end to end -----------------------------------------------------------

def test_end_to_end_train_evaluate_register(tmp_path):
    """Dataset → split → train → evaluate → register."""
    dataset = _dataset()
    result = train_baseline(dataset, "R1", tmp_path / "models")
    assert result.status == BACKEND_READY

    model = json.loads(Path(result.model_path).read_text(encoding="utf-8"))
    metrics = evaluate_classifier(dataset, model, split="test")
    assert metrics.status == "COMPLETED"

    status, _ = validation_decision(metrics.to_dict())
    registry = ModelRegistry(tmp_path / "registry.json")
    entry = registry.register(ModelEntry(
        model_id="M1",
        backend="baseline",
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        metrics=metrics.to_dict(),
        model_file_hash=file_sha256(Path(result.model_path)),
        model_path=result.model_path,
        status=status,
    ))
    assert entry.status in (TRAINED, VALIDATED)
    assert registry.get("M1") is not None
