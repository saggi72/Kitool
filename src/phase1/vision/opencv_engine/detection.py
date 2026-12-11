"""OpenCV board and component region detection (M25 addendum).

Detects the board boundary and the component regions with classical
OpenCV algorithms: Canny edges, contours, polygon approximation and
morphological closing.

The image-derived boundary is visual evidence only. KiCad Edge.Cuts stays
authoritative: a low-confidence boundary is reported as NOT_VERIFIED and
must not be used for coordinate association.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..models import NOT_VERIFIED
from .preprocessing import to_gray

# Minimum board area as a fraction of the image area.
MIN_BOARD_FRACTION = 0.05

# A board boundary needs at least this confidence to be usable.
MIN_BOUNDARY_CONFIDENCE = 0.5


@dataclass
class ContourRegion:
    """One contour region in image pixels."""

    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    area: float = 0.0
    aspect_ratio: float = 0.0
    rotation_deg: float = 0.0
    confidence: float = 0.0

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def to_dict(self) -> dict:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "area": round(self.area, 1),
            "aspect_ratio": round(self.aspect_ratio, 3),
            "rotation_deg": round(self.rotation_deg, 2),
            "confidence": round(self.confidence, 3),
        }


@dataclass
class BoardDetection:
    """The board boundary found by OpenCV."""

    contour: list[tuple[int, int]] = field(default_factory=list)
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    area: float = 0.0
    aspect_ratio: float = 0.0
    rotation_deg: float = 0.0
    confidence: float = 0.0
    method: str = ""
    status: str = NOT_VERIFIED

    @property
    def usable(self) -> bool:
        return (
            self.status != NOT_VERIFIED
            and self.confidence >= MIN_BOUNDARY_CONFIDENCE
        )

    def to_dict(self) -> dict:
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "area": round(self.area, 1),
            "aspect_ratio": round(self.aspect_ratio, 3),
            "rotation_deg": round(self.rotation_deg, 2),
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "status": self.status,
            "usable": self.usable,
        }


@dataclass
class RegionDetection:
    """Component region detection result."""

    regions: list[ContourRegion] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "region_count": len(self.regions),
            "regions": [r.to_dict() for r in self.regions],
        }


def _largest_contour(binary: np.ndarray) -> np.ndarray | None:
    contours, _ = cv2.findContours(
        binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def detect_board_boundary(image: np.ndarray,
                          min_fraction: float = MIN_BOARD_FRACTION
                          ) -> BoardDetection:
    """Detect the board outline with Canny edges and contours.

    The largest contour that covers a meaningful part of the image is the
    board. A contour that is too small or too uncertain is NOT_VERIFIED.
    """
    detection = BoardDetection(method="canny_contour")
    gray = to_gray(image)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    # Close the edge gaps so the outline forms one contour.
    kernel = np.ones((5, 5), np.uint8)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)

    contour = _largest_contour(closed)
    if contour is None:
        detection.status = NOT_VERIFIED
        return detection

    image_area = float(image.shape[0] * image.shape[1])
    area = float(cv2.contourArea(contour))
    if image_area <= 0 or area / image_area < min_fraction:
        detection.status = NOT_VERIFIED
        return detection

    x, y, width, height = cv2.boundingRect(contour)
    rect = cv2.minAreaRect(contour)
    rotation = float(rect[2])
    # minAreaRect returns an angle in [-90, 0); normalize to [0, 180).
    if rotation < -45.0:
        rotation += 90.0
    aspect = width / height if height else 0.0

    # Confidence: how well the contour fills its bounding box and how much
    # of the image it covers.
    fill = area / float(width * height) if width and height else 0.0
    coverage = area / image_area
    confidence = min(0.95, 0.4 + 0.3 * fill + 0.25 * min(1.0, coverage))

    detection.contour = [
        (int(point[0][0]), int(point[0][1])) for point in contour
    ]
    detection.x = x
    detection.y = y
    detection.width = width
    detection.height = height
    detection.area = area
    detection.aspect_ratio = aspect
    detection.rotation_deg = rotation
    detection.confidence = confidence
    detection.status = "SUGGESTED"
    return detection


def detect_component_regions(
    image: np.ndarray,
    board: BoardDetection | None = None,
    min_area_px: int = 50,
    max_regions: int = 500,
) -> RegionDetection:
    """Detect component-like regions inside the board area.

    The board area is cropped first, then the bright regions inside the
    crop are found with Otsu thresholding and a morphological close. The
    threshold runs on the crop, not the whole image: on the whole image
    Otsu separates the board from the background, not the components from
    the board. A region that covers most of the board is the copper pour,
    not a component, and is dropped.
    """
    result = RegionDetection()
    gray = to_gray(image)

    # Crop to the board area when the boundary is known.
    if board is not None and board.status != NOT_VERIFIED:
        x0 = max(0, board.x)
        y0 = max(0, board.y)
        x1 = min(gray.shape[1], board.x + board.width)
        y1 = min(gray.shape[0], board.y + board.height)
        if x1 <= x0 or y1 <= y0:
            result.status = NOT_VERIFIED
            return result
        crop = gray[y0:y1, x0:x1]
    else:
        x0 = y0 = 0
        crop = gray

    binary = cv2.threshold(
        crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]

    kernel = np.ones((3, 3), np.uint8)
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(
        closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    crop_area = float(crop.shape[0] * crop.shape[1])
    regions: list[ContourRegion] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area_px:
            continue
        if crop_area > 0 and area / crop_area > 0.5:
            continue  # copper pour, not a component
        x, y, width, height = cv2.boundingRect(contour)
        rect = cv2.minAreaRect(contour)
        rotation = float(rect[2])
        if rotation < -45.0:
            rotation += 90.0
        fill = area / float(width * height) if width and height else 0.0
        regions.append(ContourRegion(
            x=x + x0, y=y + y0, width=width, height=height,
            area=area,
            aspect_ratio=width / height if height else 0.0,
            rotation_deg=rotation,
            confidence=min(0.9, 0.3 + 0.5 * fill),
        ))
        if len(regions) >= max_regions:
            break

    regions.sort(key=lambda r: r.area, reverse=True)
    result.regions = regions
    if not regions:
        result.status = NOT_VERIFIED
    return result


def draw_detections(
    image: np.ndarray,
    board: BoardDetection | None = None,
    regions: list[ContourRegion] | None = None,
) -> np.ndarray:
    """Draw the board boundary and the regions on a copy of the image."""
    canvas = image.copy()
    if canvas.ndim == 2:
        canvas = cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)
    if board is not None and board.status != NOT_VERIFIED:
        cv2.rectangle(
            canvas, (board.x, board.y),
            (board.x + board.width, board.y + board.height), (0, 0, 255), 2,
        )
    for region in regions or []:
        cv2.rectangle(
            canvas, (region.x, region.y),
            (region.x + region.width, region.y + region.height),
            (0, 200, 0), 1,
        )
    return canvas
