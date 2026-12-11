"""OpenCV-assisted candidate evaluation (M25 addendum, phase 35).

Renders a candidate layout to an image, analyses it with the OpenCV
engine and turns the visual metrics into a candidate objective.

The visual objective never replaces the hard constraints: a candidate
must pass the geometry validation first. The visual score only ranks
candidates that are already valid.

The renderer is a simple top-down drawing of the courtyards: it is a
visual proxy, not a photorealistic render. The metrics it produces are
relative (candidate vs baseline), so the proxy is sufficient for ranking.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ...vision.opencv_engine import (
    density_heatmap,
    detect_anomalies,
    detect_board_boundary,
    detect_component_regions,
    group_metrics,
    preprocess,
)
from .models import PlacementCandidate

# Pixels per millimetre in the proxy render.
PX_PER_MM = 10

# Background and board colours of the proxy render.
_BACKGROUND = (240, 240, 240)
_BOARD = (40, 80, 40)
_COMPONENT = (220, 220, 220)


@dataclass
class VisualEvaluation:
    """Visual metrics of one candidate layout."""

    candidate_id: str
    region_count: int = 0
    compactness: float = 0.0
    max_density: float = 0.0
    mean_density: float = 0.0
    anomaly_count: int = 0
    visual_cost: float = 0.0
    status: str = "COMPLETED"
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "region_count": self.region_count,
            "compactness": round(self.compactness, 3),
            "max_density": round(self.max_density, 3),
            "mean_density": round(self.mean_density, 3),
            "anomaly_count": self.anomaly_count,
            "visual_cost": round(self.visual_cost, 3),
            "status": self.status,
            "reason": self.reason,
        }


@dataclass
class VisualComparison:
    """Baseline vs candidate visual metrics."""

    baseline: VisualEvaluation | None = None
    candidate: VisualEvaluation | None = None
    improved: bool = False
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "improved": self.improved,
            "baseline": self.baseline.to_dict() if self.baseline else None,
            "candidate": (
                self.candidate.to_dict() if self.candidate else None
            ),
        }


def render_layout(
    footprints: list[dict],
    board: dict,
    moved: PlacementCandidate | None = None,
) -> np.ndarray:
    """Draw a top-down proxy render of the courtyards.

    ``moved`` overrides the position of one component, so the same
    function renders the baseline and the candidate.
    """
    board_x = float(board.get("x_mm", 0.0))
    board_y = float(board.get("y_mm", 0.0))
    board_w = float(board.get("width_mm", 100.0) or 100.0)
    board_h = float(board.get("height_mm", 100.0) or 100.0)
    margin = 5.0

    width = int((board_w + 2 * margin) * PX_PER_MM)
    height = int((board_h + 2 * margin) * PX_PER_MM)
    width = max(width, 50)
    height = max(height, 50)
    image = np.full((height, width, 3), _BACKGROUND, dtype=np.uint8)

    def to_px(x_mm: float, y_mm: float) -> tuple[int, int]:
        return (
            int((x_mm - board_x + margin) * PX_PER_MM),
            int((y_mm - board_y + margin) * PX_PER_MM),
        )

    x0, y0 = to_px(board_x, board_y)
    x1, y1 = to_px(board_x + board_w, board_y + board_h)
    cv2.rectangle(image, (x0, y0), (x1, y1), _BOARD, -1)

    for fp in footprints:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        if moved is not None and reference == moved.component_reference:
            cx = moved.candidate_x_mm
            cy = moved.candidate_y_mm
        else:
            cx = float(fp.get("x_mm", 0.0))
            cy = float(fp.get("y_mm", 0.0))
        w = float(fp.get("courtyard_local_w_mm")
                  or fp.get("courtyard_w_mm") or 2.0)
        h = float(fp.get("courtyard_local_h_mm")
                  or fp.get("courtyard_h_mm") or 2.0)
        px0, py0 = to_px(cx - w / 2.0, cy - h / 2.0)
        px1, py1 = to_px(cx + w / 2.0, cy + h / 2.0)
        cv2.rectangle(image, (px0, py0), (px1, py1), _COMPONENT, -1)
    return image


def evaluate_visual(
    footprints: list[dict],
    board: dict,
    candidate: PlacementCandidate | None = None,
) -> VisualEvaluation:
    """Analyse one layout image and return its visual metrics.

    The visual cost combines the density and the anomaly count: a layout
    with a lower peak density and fewer anomalies is visually better.
    """
    evaluation = VisualEvaluation(
        candidate_id=candidate.candidate_id if candidate else "BASELINE"
    )
    image = render_layout(footprints, board, candidate)
    pre = preprocess(image)
    boundary = detect_board_boundary(pre.original)
    if not boundary.usable:
        evaluation.status = "NOT_VERIFIED"
        evaluation.reason = "No board boundary in the proxy render."
        return evaluation

    regions = detect_component_regions(pre.original, boundary)
    if not regions.regions:
        evaluation.status = "NOT_VERIFIED"
        evaluation.reason = "No component region in the proxy render."
        return evaluation

    metrics = group_metrics("ALL", regions.regions)
    density = density_heatmap(regions.regions, pre.original.shape[:2])
    anomalies = detect_anomalies(regions.regions, [metrics], density)

    evaluation.region_count = len(regions.regions)
    evaluation.compactness = metrics.compactness
    evaluation.max_density = density.max_density
    evaluation.mean_density = density.mean_density
    evaluation.anomaly_count = len(anomalies.anomalies)
    # Visual cost: the mean density measures how much of the board the
    # components occupy (the peak density is always 1.0 after the heatmap
    # normalisation, so it cannot rank candidates). Anomalies add,
    # compactness lowers.
    evaluation.visual_cost = max(
        0.0,
        min(
            1.0,
            evaluation.mean_density * 4.0
            + 0.1 * evaluation.anomaly_count
            - 0.3 * evaluation.compactness,
        ),
    )
    return evaluation


def compare_visual(
    footprints: list[dict],
    board: dict,
    candidate: PlacementCandidate,
) -> VisualComparison:
    """Compare the candidate layout to the baseline layout.

    The comparison is relative: both images come from the same proxy
    renderer, so the difference measures the placement change, not the
    render style.
    """
    comparison = VisualComparison()
    baseline = evaluate_visual(footprints, board, None)
    candidate_eval = evaluate_visual(footprints, board, candidate)
    comparison.baseline = baseline
    comparison.candidate = candidate_eval
    if baseline.status != "COMPLETED" or candidate_eval.status != "COMPLETED":
        comparison.status = "NOT_VERIFIED"
        return comparison
    comparison.improved = candidate_eval.visual_cost < baseline.visual_cost
    return comparison


def visual_objective(
    footprints: list[dict],
    board: dict,
    candidate: PlacementCandidate,
) -> float | None:
    """The visual cost of one candidate, for the optimizer.

    Returns None when the visual analysis is not verified, so the
    optimizer excludes the objective instead of scoring it blindly.
    """
    comparison = compare_visual(footprints, board, candidate)
    if comparison.status != "COMPLETED" or comparison.candidate is None:
        return None
    return comparison.candidate.visual_cost
