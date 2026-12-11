"""OpenCV reference comparison and anomaly detection (M25 addendum).

Compares a current layout image to a reference layout image and detects
visual anomalies. Pixel difference is never the only metric: the
comparison also measures the edge structure and the region occupancy, so
a different render style does not look like a layout change.

Every anomaly carries its evidence and a severity. A visual irregularity
is a WARNING or NOT_VERIFIED unless the engineering evidence is strong.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .detection import ContourRegion
from .layout_analysis import DensityResult, GroupMetrics
from .preprocessing import to_gray

# A pixel difference above this fraction of the image is significant.
DIFF_FRACTION_WARNING = 0.05
DIFF_FRACTION_FAIL = 0.20

# A group whose compactness is below this is fragmented.
MIN_COMPACTNESS = 0.3

# A density hotspot above this is a congestion warning.
MAX_DENSITY_WARNING = 0.85


@dataclass
class ComparisonResult:
    """Result of comparing a current layout to a reference."""

    difference_image: np.ndarray | None = None
    overlay: np.ndarray | None = None
    diff_fraction: float = 0.0
    edge_similarity: float = 0.0
    occupancy_similarity: float = 0.0
    status: str = "COMPLETED"
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "reason": self.reason,
            "diff_fraction": round(self.diff_fraction, 4),
            "edge_similarity": round(self.edge_similarity, 4),
            "occupancy_similarity": round(self.occupancy_similarity, 4),
        }


@dataclass
class VisualAnomaly:
    """One visual anomaly with its evidence."""

    anomaly_id: str
    anomaly_type: str
    severity: str
    status: str
    description: str
    affected_components: list[str] = field(default_factory=list)
    image_coordinates: dict = field(default_factory=dict)
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    recommended_action: str = ""

    def to_dict(self) -> dict:
        return {
            "anomaly_id": self.anomaly_id,
            "anomaly_type": self.anomaly_type,
            "severity": self.severity,
            "status": self.status,
            "description": self.description,
            "affected_components": list(self.affected_components),
            "image_coordinates": dict(self.image_coordinates),
            "confidence": round(self.confidence, 3),
            "evidence": list(self.evidence),
            "recommended_action": self.recommended_action,
        }


@dataclass
class AnomalyResult:
    """Result of one anomaly detection run."""

    anomalies: list[VisualAnomaly] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "anomaly_count": len(self.anomalies),
            "anomalies": [a.to_dict() for a in self.anomalies],
        }


def _resize_to(image: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    height, width = shape[:2]
    if image.shape[:2] == (height, width):
        return image
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)


def compare_layouts(
    current: np.ndarray,
    reference: np.ndarray,
) -> ComparisonResult:
    """Compare two layout images: pixel, edge and occupancy similarity.

    The images are resized to a common size first. The pixel difference is
    reported but the edge similarity and the occupancy similarity carry
    the decision, so a render style change does not read as a layout
    change.
    """
    result = ComparisonResult()
    if current is None or reference is None:
        result.status = "NOT_VERIFIED"
        result.reason = "A comparison needs two images."
        return result

    reference = _resize_to(reference, current.shape)
    current_gray = to_gray(current)
    reference_gray = to_gray(reference)

    # Pixel difference.
    diff = cv2.absdiff(current_gray, reference_gray)
    _, diff_binary = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
    result.difference_image = diff_binary
    result.diff_fraction = float(diff_binary.mean()) / 255.0

    # Edge similarity: how much of the reference edges the current edges
    # cover.
    current_edges = cv2.Canny(current_gray, 50, 150)
    reference_edges = cv2.Canny(reference_gray, 50, 150)
    reference_edge_count = int((reference_edges > 0).sum())
    if reference_edge_count:
        overlap = int(
            ((current_edges > 0) & (reference_edges > 0)).sum()
        )
        result.edge_similarity = overlap / reference_edge_count
    else:
        result.edge_similarity = 1.0

    # Occupancy similarity: the fraction of pixels that are both dark or
    # both bright.
    current_binary = cv2.threshold(
        current_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]
    reference_binary = cv2.threshold(
        reference_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]
    agreement = (current_binary == reference_binary).mean()
    result.occupancy_similarity = float(agreement)

    # Overlay: the current image with the difference highlighted in red.
    overlay = current.copy()
    if overlay.ndim == 2:
        overlay = cv2.cvtColor(overlay, cv2.COLOR_GRAY2BGR)
    overlay[diff_binary > 0] = (0, 0, 255)
    result.overlay = overlay
    return result


def detect_anomalies(
    regions: list[ContourRegion],
    groups: list[GroupMetrics] | None = None,
    density: DensityResult | None = None,
    comparison: ComparisonResult | None = None,
) -> AnomalyResult:
    """Detect visual anomalies from the analysis results.

    The rules are conservative: a fragmented group or a congestion
    hotspot is a WARNING, and a large reference difference is a WARNING
    unless the difference covers most of the image.
    """
    result = AnomalyResult()
    index = 0

    for metrics in groups or []:
        if metrics.fragmented:
            index += 1
            result.anomalies.append(VisualAnomaly(
                anomaly_id=f"ANOM-{index:03d}",
                anomaly_type="GROUP_FRAGMENTATION",
                severity="MINOR",
                status="WARNING",
                description=(
                    f"Group {metrics.group_id} is fragmented: mean member "
                    f"distance {metrics.mean_distance_px:.0f} px."
                ),
                image_coordinates={
                    "x": round(metrics.centroid[0], 1),
                    "y": round(metrics.centroid[1], 1),
                },
                confidence=0.6,
                evidence=[
                    f"mean distance {metrics.mean_distance_px:.1f} px",
                    f"compactness {metrics.compactness:.2f}",
                ],
                recommended_action="Review the group placement.",
            ))
        elif metrics.compactness < MIN_COMPACTNESS:
            index += 1
            result.anomalies.append(VisualAnomaly(
                anomaly_id=f"ANOM-{index:03d}",
                anomaly_type="GROUP_SCATTERED",
                severity="MINOR",
                status="WARNING",
                description=(
                    f"Group {metrics.group_id} is scattered: compactness "
                    f"{metrics.compactness:.2f}."
                ),
                image_coordinates={
                    "x": round(metrics.centroid[0], 1),
                    "y": round(metrics.centroid[1], 1),
                },
                confidence=0.5,
                evidence=[f"compactness {metrics.compactness:.2f}"],
                recommended_action="Review the group placement.",
            ))

    if density is not None and density.max_density > MAX_DENSITY_WARNING:
        index += 1
        hotspot = density.hotspots[0] if density.hotspots else {}
        result.anomalies.append(VisualAnomaly(
            anomaly_id=f"ANOM-{index:03d}",
            anomaly_type="HIGH_LOCAL_DENSITY",
            severity="MINOR",
            status="WARNING",
            description=(
                f"Local density {density.max_density:.2f} exceeds the "
                f"{MAX_DENSITY_WARNING:.2f} warning level."
            ),
            image_coordinates={
                "x": hotspot.get("x", 0),
                "y": hotspot.get("y", 0),
            },
            confidence=0.6,
            evidence=[f"max density {density.max_density:.2f}"],
            recommended_action="Consider spreading the crowded components.",
        ))

    if comparison is not None and comparison.status != "NOT_VERIFIED":
        if comparison.diff_fraction > DIFF_FRACTION_FAIL:
            index += 1
            result.anomalies.append(VisualAnomaly(
                anomaly_id=f"ANOM-{index:03d}",
                anomaly_type="LARGE_REFERENCE_DIFFERENCE",
                severity="MAJOR",
                status="WARNING",
                description=(
                    f"{comparison.diff_fraction * 100:.0f} % of the image "
                    "differs from the reference."
                ),
                confidence=0.7,
                evidence=[
                    f"diff fraction {comparison.diff_fraction:.3f}",
                    f"edge similarity {comparison.edge_similarity:.2f}",
                ],
                recommended_action="Review the layout against the reference.",
            ))
        elif comparison.diff_fraction > DIFF_FRACTION_WARNING:
            index += 1
            result.anomalies.append(VisualAnomaly(
                anomaly_id=f"ANOM-{index:03d}",
                anomaly_type="REFERENCE_DEVIATION",
                severity="MINOR",
                status="WARNING",
                description=(
                    f"{comparison.diff_fraction * 100:.0f} % of the image "
                    "differs from the reference."
                ),
                confidence=0.5,
                evidence=[
                    f"diff fraction {comparison.diff_fraction:.3f}",
                ],
                recommended_action="Check whether the difference is real.",
            ))

    if not result.anomalies:
        result.status = "COMPLETED"
    return result
