"""Placement anomaly baseline (M25.1 Plan C2).

A feature-based anomaly detector over the placement geometry: component
density, nearest-neighbour distance, isolation and group compactness.

The detector flags visual placement anomalies. It never classifies an
anomaly as an electrical violation: the constraint engine stays
authoritative.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# A component with no neighbour within this distance is isolated.
ISOLATION_DISTANCE_MM = 25.0

# A component closer than this to another is crowded.
CROWD_DISTANCE_MM = 2.0

# Density above this many components per 100 mm² is high.
HIGH_DENSITY_PER_100MM2 = 8.0


@dataclass
class PlacementFeatures:
    """Geometry features of one component in a placement."""

    reference: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    nearest_neighbor_mm: float = 0.0
    local_density: float = 0.0
    edge_distance_mm: float = 0.0
    isolated: bool = False
    crowded: bool = False

    def to_vector(self) -> list[float]:
        return [
            self.nearest_neighbor_mm,
            self.local_density,
            self.edge_distance_mm,
        ]

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "x_mm": round(self.x_mm, 3),
            "y_mm": round(self.y_mm, 3),
            "nearest_neighbor_mm": round(self.nearest_neighbor_mm, 3),
            "local_density": round(self.local_density, 3),
            "edge_distance_mm": round(self.edge_distance_mm, 3),
            "isolated": self.isolated,
            "crowded": self.crowded,
        }


@dataclass
class AnomalyBaseline:
    """A fitted anomaly baseline."""

    mean: list[float] = field(default_factory=list)
    std: list[float] = field(default_factory=list)
    threshold: float = 3.0
    sample_count: int = 0
    status: str = "NOT_FITTED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "mean": [round(v, 4) for v in self.mean],
            "std": [round(v, 4) for v in self.std],
            "threshold": self.threshold,
            "sample_count": self.sample_count,
        }


@dataclass
class AnomalyFinding:
    """One placement anomaly."""

    reference: str
    anomaly_type: str
    score: float = 0.0
    severity: str = "MINOR"
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "anomaly_type": self.anomaly_type,
            "score": round(self.score, 3),
            "severity": self.severity,
            "description": self.description,
        }


def extract_features(
    footprints: list[dict],
    board: dict,
) -> list[PlacementFeatures]:
    """Compute the geometry features of every footprint."""
    points = [
        (
            str(fp.get("reference", "")),
            float(fp.get("x_mm", 0.0)),
            float(fp.get("y_mm", 0.0)),
        )
        for fp in footprints
        if fp.get("reference")
    ]
    if not points:
        return []

    board_x = float(board.get("x_mm", 0.0))
    board_y = float(board.get("y_mm", 0.0))
    board_w = float(board.get("width_mm", 0.0) or 0.0)
    board_h = float(board.get("height_mm", 0.0) or 0.0)

    features: list[PlacementFeatures] = []
    for reference, x, y in points:
        distances = [
            math.hypot(x - ox, y - oy)
            for other, ox, oy in points if other != reference
        ]
        nearest = min(distances) if distances else 0.0
        # Local density: neighbours within 10 mm per 100 mm².
        neighbours = sum(1 for d in distances if d <= 10.0)
        density = neighbours / (math.pi * 10.0 ** 2 / 100.0)
        edge = min(
            x - board_x, y - board_y,
            board_x + board_w - x, board_y + board_h - y,
        ) if board_w and board_h else 0.0
        features.append(PlacementFeatures(
            reference=reference,
            x_mm=x, y_mm=y,
            nearest_neighbor_mm=nearest,
            local_density=density,
            edge_distance_mm=edge,
            isolated=nearest > ISOLATION_DISTANCE_MM,
            crowded=nearest < CROWD_DISTANCE_MM,
        ))
    return features


def fit_baseline(features: list[PlacementFeatures]) -> AnomalyBaseline:
    """Fit the mean and standard deviation of the feature vectors."""
    baseline = AnomalyBaseline()
    if len(features) < 2:
        return baseline
    matrix = np.array([f.to_vector() for f in features], dtype=np.float64)
    baseline.mean = matrix.mean(axis=0).tolist()
    baseline.std = matrix.std(axis=0).tolist()
    baseline.sample_count = len(features)
    baseline.status = "FITTED"
    return baseline


def score_features(
    features: list[PlacementFeatures],
    baseline: AnomalyBaseline,
) -> list[AnomalyFinding]:
    """Score every component against the fitted baseline.

    The score is the maximum z-score over the features. A component above
    the threshold is an anomaly.
    """
    findings: list[AnomalyFinding] = []
    if baseline.status != "FITTED":
        return findings
    mean = np.array(baseline.mean)
    std = np.array(baseline.std)
    std = np.where(std < 1e-9, 1.0, std)

    for feature in features:
        vector = np.array(feature.to_vector())
        z_scores = np.abs((vector - mean) / std)
        score = float(z_scores.max())
        if feature.isolated:
            findings.append(AnomalyFinding(
                reference=feature.reference,
                anomaly_type="ISOLATED_COMPONENT",
                score=score,
                severity="MINOR",
                description=(
                    f"No neighbour within {ISOLATION_DISTANCE_MM:.0f} mm."
                ),
            ))
        elif feature.crowded:
            findings.append(AnomalyFinding(
                reference=feature.reference,
                anomaly_type="CROWDED_COMPONENT",
                score=score,
                severity="MINOR",
                description=(
                    f"Neighbour closer than {CROWD_DISTANCE_MM:.0f} mm."
                ),
            ))
        elif score > baseline.threshold:
            findings.append(AnomalyFinding(
                reference=feature.reference,
                anomaly_type="FEATURE_OUTLIER",
                score=score,
                severity="MINOR",
                description=f"Feature z-score {score:.2f}.",
            ))
    return findings


def detect_placement_anomalies(
    footprints: list[dict],
    board: dict,
) -> list[AnomalyFinding]:
    """Fit the baseline on the placement and score it."""
    features = extract_features(footprints, board)
    baseline = fit_baseline(features)
    return score_features(features, baseline)
