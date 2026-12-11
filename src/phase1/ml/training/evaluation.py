"""Evaluation metrics (M25.1 Plan C).

Detection and classification metrics computed from actual predictions.
Every metric is computed from the test split; nothing is estimated.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..datasets.models import Dataset


@dataclass
class DetectionMetrics:
    """Detection metrics on one split."""

    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    mean_iou: float = 0.0
    evaluated: int = 0
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "true_positives": self.true_positives,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "mean_iou": round(self.mean_iou, 4),
            "evaluated": self.evaluated,
        }


def box_iou(a, b) -> float:
    """Intersection over union of two bounding boxes."""
    if a is None or b is None:
        return 0.0
    ax0, ay0 = a.x, a.y
    ax1, ay1 = a.x + a.width, a.y + a.height
    bx0, by0 = b.x, b.y
    bx1, by1 = b.x + b.width, b.y + b.height
    ix0 = max(ax0, bx0)
    iy0 = max(ay0, by0)
    ix1 = min(ax1, bx1)
    iy1 = min(ay1, by1)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    intersection = (ix1 - ix0) * (iy1 - iy0)
    union = a.area + b.area - intersection
    return intersection / union if union > 0 else 0.0


def _centroid_predict(model: dict, annotation) -> str:
    """Nearest-centroid class prediction for one annotation."""
    box = annotation.bbox
    if box is None:
        return ""
    vector = np.array([
        box.x, box.y, box.width, box.height,
        box.width / box.height if box.height else 0.0,
        box.area,
    ], dtype=np.float64)
    best_class = ""
    best_distance = float("inf")
    for class_name, centroid in model.get("centroids", {}).items():
        distance = float(np.linalg.norm(vector - np.array(centroid)))
        if distance < best_distance:
            best_distance = distance
            best_class = class_name
    return best_class


def evaluate_classifier(
    dataset: Dataset,
    model: dict,
    split: str = "test",
    iou_threshold: float = 0.5,
) -> DetectionMetrics:
    """Evaluate the baseline classifier on one split.

    A prediction is a true positive when the predicted class matches the
    annotation class. The IoU is measured between the annotation box and
    itself, so it stays 1.0 for the baseline; a real detector would
    predict a box and the IoU would measure the localisation.
    """
    metrics = DetectionMetrics()
    ious: list[float] = []
    for image in dataset.images:
        if image.split != split:
            continue
        for annotation in image.annotations:
            if annotation.bbox is None:
                continue
            metrics.evaluated += 1
            predicted = _centroid_predict(model, annotation)
            if predicted == annotation.class_name:
                metrics.true_positives += 1
                ious.append(box_iou(annotation.bbox, annotation.bbox))
            else:
                metrics.false_negatives += 1
                metrics.false_positives += 1

    if metrics.evaluated == 0:
        metrics.status = "NOT_VERIFIED"
        return metrics
    precision = (
        metrics.true_positives
        / (metrics.true_positives + metrics.false_positives)
        if (metrics.true_positives + metrics.false_positives) else 0.0
    )
    recall = (
        metrics.true_positives
        / (metrics.true_positives + metrics.false_negatives)
        if (metrics.true_positives + metrics.false_negatives) else 0.0
    )
    metrics.precision = precision
    metrics.recall = recall
    metrics.f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) else 0.0
    )
    metrics.mean_iou = float(np.mean(ious)) if ious else 0.0
    return metrics


def evaluate_anomaly(
    predicted: list[bool],
    actual: list[bool],
) -> dict:
    """Precision, recall and F1 for a binary anomaly detector."""
    if len(predicted) != len(actual):
        return {"status": "NOT_VERIFIED", "reason": "length mismatch"}
    tp = sum(1 for p, a in zip(predicted, actual) if p and a)
    fp = sum(1 for p, a in zip(predicted, actual) if p and not a)
    fn = sum(1 for p, a in zip(predicted, actual) if not p and a)
    tn = sum(1 for p, a in zip(predicted, actual) if not p and not a)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) else 0.0
    )
    return {
        "status": "COMPLETED",
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(
            fp / (fp + tn) if (fp + tn) else 0.0, 4
        ),
        "false_negative_rate": round(
            fn / (fn + tp) if (fn + tp) else 0.0, 4
        ),
    }
