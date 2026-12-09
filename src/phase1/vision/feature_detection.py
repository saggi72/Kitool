"""PCB feature detection from images (M24.2).

Detects the board boundary and component regions from a rendered image or a
photograph. Works on NumPy arrays with thresholding and connected component
labelling; OpenCV is not required.

The detection is a hint for the inspection: the KiCad PCB data stays the
authoritative source for component identity and coordinates. Every feature
carries its confidence and method.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from .image_io import ImageProcessingResult, _to_grayscale
from .models import (
    FEATURE_COMPONENT,
    NOT_VERIFIED,
    BoardBoundary,
    PCBFeature,
)

# A component region smaller than this (in pixels) is noise.
MIN_REGION_PX = 30

# A component region larger than this fraction of the board is the board.
MAX_COMPONENT_FRACTION = 0.5


@dataclass
class DetectionConfig:
    """Feature detection parameters."""

    threshold: int = 128
    min_region_px: int = MIN_REGION_PX
    max_regions: int = 500
    invert: bool = False

    def to_dict(self) -> dict:
        return {
            "threshold": self.threshold,
            "min_region_px": self.min_region_px,
            "max_regions": self.max_regions,
            "invert": self.invert,
        }


@dataclass
class DetectionResult:
    """Result of one feature detection run."""

    status: str = NOT_VERIFIED
    board: BoardBoundary | None = None
    features: list[PCBFeature] = field(default_factory=list)
    config: DetectionConfig = field(default_factory=DetectionConfig)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "board": self.board.to_dict() if self.board else None,
            "feature_count": len(self.features),
            "features": [f.to_dict() for f in self.features],
            "config": self.config.to_dict(),
            "warnings": list(self.warnings),
        }


@dataclass
class _Region:
    """One connected component: bounding box and pixel count."""

    x0: int
    y0: int
    x1: int
    y1: int
    pixels: int

    @property
    def width(self) -> int:
        return self.x1 - self.x0 + 1

    @property
    def height(self) -> int:
        return self.y1 - self.y0 + 1

    @property
    def area(self) -> int:
        return self.width * self.height


def label_connected_components(
    binary: np.ndarray,
    min_pixels: int = 1,
    max_regions: int = 500,
) -> list[_Region]:
    """Label 4-connected components of a binary image.

    A breadth-first scan over the foreground pixels; each component records
    its bounding box and pixel count. Regions smaller than ``min_pixels``
    are dropped as noise.
    """
    if binary.ndim != 2:
        raise ValueError("label_connected_components needs a 2D array.")
    height, width = binary.shape
    visited = np.zeros((height, width), dtype=bool)
    regions: list[_Region] = []

    for start_y in range(height):
        for start_x in range(width):
            if not binary[start_y, start_x] or visited[start_y, start_x]:
                continue
            # BFS from this pixel.
            queue = deque([(start_x, start_y)])
            visited[start_y, start_x] = True
            x0 = x1 = start_x
            y0 = y1 = start_y
            pixels = 0
            while queue:
                x, y = queue.popleft()
                pixels += 1
                if x < x0:
                    x0 = x
                if x > x1:
                    x1 = x
                if y < y0:
                    y0 = y
                if y > y1:
                    y1 = y
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < width and 0 <= ny < height:
                        if binary[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            queue.append((nx, ny))
            if pixels >= min_pixels:
                regions.append(_Region(x0, y0, x1, y1, pixels))
            if len(regions) >= max_regions:
                return regions
    return regions


def _binary_from_result(
    result: ImageProcessingResult,
    config: DetectionConfig,
) -> np.ndarray:
    """Binary image: foreground is the board, background is empty.

    A render with an alpha channel uses the alpha as the board mask: the
    transparent background is not board. Without alpha the luminance
    threshold separates the board from the background.
    """
    if result.array is None:
        raise ValueError("Detection needs a loaded image.")
    array = result.array
    if array.ndim == 3 and array.shape[2] == 4:
        alpha = array[:, :, 3]
        # A render with transparency: the board is the opaque part.
        if alpha.min() < 255:
            binary = alpha >= config.threshold
            if config.invert:
                binary = ~binary
            return binary
    if array.ndim == 3:
        gray = _to_grayscale(array)
    else:
        gray = array
    binary = gray >= config.threshold
    if config.invert:
        binary = ~binary
    return binary


def detect_board_boundary(
    result: ImageProcessingResult,
    config: DetectionConfig | None = None,
) -> BoardBoundary:
    """Detect the board outline as the largest connected region.

    The board is the biggest foreground region. Its bounding box is the
    board boundary; the confidence drops when the region fills most of the
    image, because then the image may be cropped to the board.
    """
    config = config or DetectionConfig()
    binary = _binary_from_result(result, config)
    regions = label_connected_components(binary, min_pixels=1, max_regions=1)
    if not regions:
        return BoardBoundary(
            status=NOT_VERIFIED,
            method="largest_region",
        )
    board = regions[0]
    image_area = binary.shape[0] * binary.shape[1]
    fill = board.area / image_area if image_area else 0.0
    confidence = 0.9 if fill < 0.95 else 0.6
    return BoardBoundary(
        points=[
            (float(board.x0), float(board.y0)),
            (float(board.x1), float(board.y0)),
            (float(board.x1), float(board.y1)),
            (float(board.x0), float(board.y1)),
        ],
        x_mm=float(board.x0),
        y_mm=float(board.y0),
        width_mm=float(board.width),
        height_mm=float(board.height),
        confidence=confidence,
        method="largest_region",
        status="SUGGESTED",
    )


def detect_component_regions(
    result: ImageProcessingResult,
    board: BoardBoundary | None = None,
    config: DetectionConfig | None = None,
) -> list[PCBFeature]:
    """Detect component regions inside the board.

    The board boundary comes from the alpha mask; the components are found
    by luminance inside the board, because the board copper and the
    components share the same alpha. Every foreground region smaller than
    the board is a component candidate.
    """
    config = config or DetectionConfig()
    if result.array is None:
        raise ValueError("Detection needs a loaded image.")
    array = result.array

    # Luminance inside the board region.
    if array.ndim == 3:
        gray = _to_grayscale(array)
    else:
        gray = array
    binary = gray >= config.threshold
    if config.invert:
        binary = ~binary

    # Restrict to the board bounding box.
    if board is not None:
        x0 = max(0, int(board.x_mm))
        y0 = max(0, int(board.y_mm))
        x1 = min(binary.shape[1], int(board.x_mm + board.width_mm) + 1)
        y1 = min(binary.shape[0], int(board.y_mm + board.height_mm) + 1)
        mask = np.zeros_like(binary)
        mask[y0:y1, x0:x1] = binary[y0:y1, x0:x1]
        binary = mask

    regions = label_connected_components(
        binary, min_pixels=config.min_region_px, max_regions=config.max_regions
    )
    if not regions:
        return []

    # The board area comes from the board boundary, not from the regions:
    # the board copper may be dark and never appear in the binary image.
    if board is not None:
        board_area = max(1.0, board.width_mm * board.height_mm)
    else:
        largest = max(regions, key=lambda r: r.area)
        board_area = max(1.0, float(largest.area))

    features: list[PCBFeature] = []
    for index, region in enumerate(regions, start=1):
        fraction = region.area / board_area
        if fraction > MAX_COMPONENT_FRACTION:
            continue  # too big to be a component
        # Confidence: a region of at least 100 px is a solid candidate.
        confidence = min(0.9, 0.4 + region.pixels / 500.0)
        features.append(PCBFeature(
            feature_id=f"COMP-{index:03d}",
            kind=FEATURE_COMPONENT,
            x_mm=float(region.x0),
            y_mm=float(region.y0),
            width_mm=float(region.width),
            height_mm=float(region.height),
            confidence=confidence,
            method="connected_components",
            image_region={
                "x0": region.x0, "y0": region.y0,
                "x1": region.x1, "y1": region.y1,
                "pixels": region.pixels,
            },
            status="SUGGESTED",
        ))
    return features


def detect_features(
    result: ImageProcessingResult,
    config: DetectionConfig | None = None,
) -> DetectionResult:
    """Run the full feature detection: board boundary and components."""
    config = config or DetectionConfig()
    detection = DetectionResult(config=config)
    board = detect_board_boundary(result, config)
    detection.board = board
    if board.status == NOT_VERIFIED:
        detection.status = NOT_VERIFIED
        detection.warnings.append("No board boundary found.")
        return detection
    features = detect_component_regions(result, board, config)
    detection.features = features
    detection.status = "COMPLETED" if features else "PARTIAL"
    if not features:
        detection.warnings.append("No component region found.")
    return detection


def annotate_image(
    result: ImageProcessingResult,
    detection: DetectionResult,
) -> np.ndarray:
    """Draw the board boundary and component boxes on a copy of the image.

    The original array is not modified. Boxes are drawn in red for the
    board and green for the components.
    """
    if result.array is None:
        raise ValueError("Annotation needs a loaded image.")
    array = result.array.copy()
    if array.ndim == 2:
        array = np.stack([array] * 3 + [np.full_like(array, 255)], axis=2)
    height, width = array.shape[:2]

    def draw_rect(x0: int, y0: int, x1: int, y1: int, color) -> None:
        x0 = max(0, min(x0, width - 1))
        x1 = max(0, min(x1, width - 1))
        y0 = max(0, min(y0, height - 1))
        y1 = max(0, min(y1, height - 1))
        array[y0, x0:x1 + 1, :3] = color
        array[y1, x0:x1 + 1, :3] = color
        array[y0:y1 + 1, x0, :3] = color
        array[y0:y1 + 1, x1, :3] = color

    if detection.board is not None:
        board = detection.board
        draw_rect(
            int(board.x_mm), int(board.y_mm),
            int(board.x_mm + board.width_mm),
            int(board.y_mm + board.height_mm),
            (255, 0, 0),
        )
    for feature in detection.features:
        draw_rect(
            int(feature.x_mm), int(feature.y_mm),
            int(feature.x_mm + feature.width_mm),
            int(feature.y_mm + feature.height_mm),
            (0, 200, 0),
        )
    return array
