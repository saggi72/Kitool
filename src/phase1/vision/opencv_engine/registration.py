"""OpenCV image-to-PCB registration (M25 addendum).

Maps image pixels to PCB millimetres with OpenCV. For a KiCad render the
mapping is deterministic (board box scale + translation). For a
photograph the mapping needs a homography from anchor points; without
anchors the registration is NOT_VERIFIED.

A transformation matrix alone is not accepted: the residual error is
measured against the anchors and an uncertain registration is rejected.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..models import NOT_VERIFIED
from .detection import BoardDetection

# Minimum anchors for a homography.
MIN_HOMOGRAPHY_ANCHORS = 4

# Maximum mean reprojection error, in millimetres.
MAX_REPROJECTION_ERROR_MM = 2.0


@dataclass
class OpenCVRegistration:
    """Result of an OpenCV registration."""

    matrix: list[list[float]] = field(default_factory=list)
    method: str = ""
    anchor_count: int = 0
    inlier_count: int = 0
    outlier_count: int = 0
    reprojection_error_mm: float = 0.0
    confidence: float = 0.0
    status: str = NOT_VERIFIED
    reason: str = ""

    @property
    def usable(self) -> bool:
        return self.status != NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "method": self.method,
            "anchor_count": self.anchor_count,
            "inlier_count": self.inlier_count,
            "outlier_count": self.outlier_count,
            "reprojection_error_mm": round(self.reprojection_error_mm, 4),
            "confidence": round(self.confidence, 3),
            "status": self.status,
            "reason": self.reason,
            "matrix": [[round(v, 6) for v in row] for row in self.matrix],
        }


def register_board_box(
    board: BoardDetection,
    pcb_width_mm: float,
    pcb_height_mm: float,
    pcb_x_mm: float = 0.0,
    pcb_y_mm: float = 0.0,
) -> OpenCVRegistration:
    """Register a render board box to the PCB board box.

    The transform is ``pcb = image * scale + offset``. The two scales must
    agree: a render keeps the aspect ratio.
    """
    if board.status == NOT_VERIFIED or not board.usable:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason="No usable board boundary in the image.",
        )
    if pcb_width_mm <= 0 or pcb_height_mm <= 0:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason="The PCB board box has no size.",
        )
    if board.width <= 0 or board.height <= 0:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason="The image board box has no size.",
        )

    scale_x = pcb_width_mm / board.width
    scale_y = pcb_height_mm / board.height
    scale_error = abs(scale_x - scale_y) / max(scale_x, scale_y)
    if scale_error > 0.05:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason=(
                f"Image and PCB aspect ratios differ by "
                f"{scale_error * 100:.1f} %."
            ),
            reprojection_error_mm=scale_error * pcb_width_mm,
        )

    offset_x = pcb_x_mm - board.x * scale_x
    offset_y = pcb_y_mm - board.y * scale_y
    matrix = [
        [scale_x, 0.0, offset_x],
        [0.0, scale_y, offset_y],
        [0.0, 0.0, 1.0],
    ]
    confidence = board.confidence * (1.0 - scale_error)
    status = "SUGGESTED" if confidence >= 0.5 else NOT_VERIFIED
    return OpenCVRegistration(
        matrix=matrix,
        method="board_box_affine",
        anchor_count=1,
        inlier_count=1,
        reprojection_error_mm=0.0,
        confidence=confidence,
        status=status,
        reason="" if status != NOT_VERIFIED else "Confidence too low.",
    )


def register_homography(
    image_points: list[tuple[float, float]],
    pcb_points: list[tuple[float, float]],
) -> OpenCVRegistration:
    """Register with anchor pairs through a homography.

    Four or more anchors are needed. The residual of every anchor is
    measured; a mean error above the limit rejects the registration.
    """
    if len(image_points) < MIN_HOMOGRAPHY_ANCHORS:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason=(
                f"A homography needs at least {MIN_HOMOGRAPHY_ANCHORS} "
                "anchors."
            ),
            anchor_count=len(image_points),
        )
    if len(image_points) != len(pcb_points):
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason="The image and PCB anchor lists differ in length.",
        )

    source = np.array(image_points, dtype=np.float64)
    target = np.array(pcb_points, dtype=np.float64)
    matrix, _ = cv2.findHomography(source, target, 0)
    if matrix is None:
        return OpenCVRegistration(
            status=NOT_VERIFIED,
            reason="OpenCV could not compute a homography.",
            anchor_count=len(image_points),
        )

    # Reprojection error: map every anchor and measure the distance.
    projected = cv2.perspectiveTransform(
        source.reshape(-1, 1, 2), matrix
    ).reshape(-1, 2)
    errors = np.linalg.norm(projected - target, axis=1)
    mean_error = float(errors.mean())
    inliers = int((errors <= MAX_REPROJECTION_ERROR_MM).sum())
    outliers = len(errors) - inliers

    if mean_error > MAX_REPROJECTION_ERROR_MM:
        return OpenCVRegistration(
            matrix=matrix.tolist(),
            method="homography",
            anchor_count=len(image_points),
            inlier_count=inliers,
            outlier_count=outliers,
            reprojection_error_mm=mean_error,
            status=NOT_VERIFIED,
            reason=(
                f"Mean reprojection error {mean_error:.2f} mm exceeds the "
                f"{MAX_REPROJECTION_ERROR_MM:.1f} mm limit."
            ),
        )

    confidence = min(
        0.95,
        0.5 + 0.1 * inliers - mean_error / MAX_REPROJECTION_ERROR_MM * 0.2,
    )
    return OpenCVRegistration(
        matrix=matrix.tolist(),
        method="homography",
        anchor_count=len(image_points),
        inlier_count=inliers,
        outlier_count=outliers,
        reprojection_error_mm=mean_error,
        confidence=max(0.0, confidence),
        status="SUGGESTED",
    )


def apply_transform(
    registration: OpenCVRegistration,
    x: float,
    y: float,
) -> tuple[float, float]:
    """Map one image point to PCB millimetres."""
    if not registration.matrix:
        return (x, y)
    matrix = np.array(registration.matrix, dtype=np.float64)
    point = np.array([[[x, y]]], dtype=np.float64)
    mapped = cv2.perspectiveTransform(point, matrix)
    return (float(mapped[0][0][0]), float(mapped[0][0][1]))


def warp_to_pcb(
    image: np.ndarray,
    registration: OpenCVRegistration,
    output_size: tuple[int, int],
) -> np.ndarray:
    """Warp the image into the PCB frame (perspective correction)."""
    if not registration.matrix:
        return image.copy()
    matrix = np.array(registration.matrix, dtype=np.float64)
    return cv2.warpPerspective(image, matrix, output_size)
