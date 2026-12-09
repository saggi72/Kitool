"""M24 Phase 2 tests: PCB feature detection.

Covers the connected component labelling, the board boundary detection
(alpha mask for renders, luminance for photographs), the component region
detection, the annotation and the error handling.
"""
import sys
from pathlib import Path

import numpy as np
import pytest
from PyQt6.QtGui import QColor, QImage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.feature_detection import (  # noqa: E402
    DetectionConfig,
    annotate_image,
    detect_board_boundary,
    detect_component_regions,
    detect_features,
    label_connected_components,
)
from phase1.vision.image_io import (  # noqa: E402
    ImageProcessingResult,
    load_image,
)
from phase1.vision.models import (  # noqa: E402
    FEATURE_COMPONENT,
    NOT_VERIFIED,
)

RENDER_PNG = ROOT / "output" / "renders" / "power_module-matched.png"


def _synthetic_image(tmp_path, name="board.png") -> Path:
    """A board render with transparency, like a KiCad render.

    The background is transparent (alpha 0), the board is opaque dark
    green, and three bright component rectangles sit on the board.
    """
    image = QImage(200, 150, QImage.Format.Format_ARGB32)
    image.fill(QColor(0, 0, 0, 0))  # transparent background
    # Board: an opaque rectangle.
    for y in range(20, 130):
        for x in range(20, 180):
            image.setPixelColor(x, y, QColor(60, 90, 60, 255))
    # Three bright components on the board.
    for (cx, cy) in ((50, 50), (100, 50), (150, 50)):
        for y in range(cy, cy + 20):
            for x in range(cx, cx + 20):
                image.setPixelColor(x, y, QColor(220, 220, 220, 255))
    path = tmp_path / name
    assert image.save(str(path), "PNG")
    return path


def _result_from_array(array: np.ndarray) -> ImageProcessingResult:
    return ImageProcessingResult(status="COMPLETED", array=array)


# --- connected components -------------------------------------------------

def test_label_single_region():
    binary = np.zeros((10, 10), dtype=bool)
    binary[2:5, 2:5] = True
    regions = label_connected_components(binary)
    assert len(regions) == 1
    assert regions[0].pixels == 9
    assert regions[0].width == 3
    assert regions[0].height == 3


def test_label_two_regions():
    binary = np.zeros((10, 10), dtype=bool)
    binary[1:3, 1:3] = True
    binary[6:8, 6:8] = True
    regions = label_connected_components(binary)
    assert len(regions) == 2


def test_label_min_pixels_filter():
    binary = np.zeros((10, 10), dtype=bool)
    binary[1, 1] = True  # 1 pixel
    binary[5:8, 5:8] = True  # 9 pixels
    regions = label_connected_components(binary, min_pixels=5)
    assert len(regions) == 1
    assert regions[0].pixels == 9


def test_label_max_regions():
    binary = np.zeros((20, 20), dtype=bool)
    for i in range(0, 20, 4):
        binary[i:i + 2, i:i + 2] = True
    regions = label_connected_components(binary, max_regions=2)
    assert len(regions) == 2


def test_label_rejects_non_2d():
    with pytest.raises(ValueError, match="2D"):
        label_connected_components(np.zeros((5, 5, 3), dtype=bool))


def test_label_empty_image():
    assert label_connected_components(np.zeros((5, 5), dtype=bool)) == []


# --- board boundary -------------------------------------------------------

def test_board_from_alpha_render():
    """A render with transparency uses the alpha as the board mask."""
    result = load_image(RENDER_PNG)
    board = detect_board_boundary(result)
    assert board.status != NOT_VERIFIED
    assert board.width_mm > 100
    assert board.height_mm > 100
    assert board.confidence > 0


def test_board_from_luminance_photo(tmp_path):
    """A photograph without alpha uses the luminance threshold."""
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    board = detect_board_boundary(result, DetectionConfig(threshold=40))
    assert board.status != NOT_VERIFIED
    assert board.width_mm > 100


def test_board_not_found():
    array = np.zeros((50, 50, 4), dtype=np.uint8)
    array[:, :, 3] = 0  # fully transparent
    result = _result_from_array(array)
    board = detect_board_boundary(result)
    assert board.status == NOT_VERIFIED


def test_board_to_dict():
    result = load_image(RENDER_PNG)
    board = detect_board_boundary(result)
    data = board.to_dict()
    assert "points" in data
    assert data["width_mm"] > 0


# --- component regions ----------------------------------------------------

def test_components_from_synthetic(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    assert detection.status in {"COMPLETED", "PARTIAL"}
    assert detection.features
    for feature in detection.features:
        assert feature.kind == FEATURE_COMPONENT
        assert feature.confidence > 0


def test_components_from_render():
    result = load_image(RENDER_PNG)
    detection = detect_features(
        result, DetectionConfig(threshold=128, min_region_px=100)
    )
    assert detection.board is not None
    assert detection.features


def test_components_respect_board_bounds(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    board = detection.board
    for feature in detection.features:
        assert feature.x_mm >= board.x_mm - 1
        assert feature.y_mm >= board.y_mm - 1


def test_components_min_region_filter(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(
        result, DetectionConfig(threshold=150, min_region_px=500)
    )
    # The 20x20 components are 400 px, below the 500 px filter.
    assert len(detection.features) == 0


def test_components_empty_image():
    array = np.zeros((50, 50, 4), dtype=np.uint8)
    array[:, :, 3] = 0
    result = _result_from_array(array)
    features = detect_component_regions(result)
    assert features == []


def test_component_to_dict(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    data = detection.features[0].to_dict()
    assert data["kind"] == FEATURE_COMPONENT
    assert data["confidence"] > 0


# --- detection result -----------------------------------------------------

def test_detection_to_dict(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    data = detection.to_dict()
    assert data["status"] in {"COMPLETED", "PARTIAL"}
    assert data["board"] is not None
    assert data["feature_count"] >= 0


def test_detection_config_to_dict():
    config = DetectionConfig(threshold=100, min_region_px=50)
    data = config.to_dict()
    assert data["threshold"] == 100
    assert data["min_region_px"] == 50


# --- annotation -----------------------------------------------------------

def test_annotate_draws_boxes(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    annotated = annotate_image(result, detection)
    assert annotated.shape == result.array.shape
    # The annotation adds red and green pixels.
    red = (annotated[:, :, 0] > 200) & (annotated[:, :, 1] < 50)
    green = (annotated[:, :, 1] > 150) & (annotated[:, :, 0] < 50)
    assert red.any()
    assert green.any()


def test_annotate_does_not_modify_original(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    detection = detect_features(result, DetectionConfig(threshold=150))
    before = result.array.copy()
    annotate_image(result, detection)
    assert np.array_equal(result.array, before)


def test_annotate_requires_loaded_image():
    from phase1.vision.feature_detection import DetectionResult

    with pytest.raises(ValueError, match="loaded"):
        annotate_image(ImageProcessingResult(), DetectionResult())


# --- reproducibility ------------------------------------------------------

def test_detection_is_reproducible(tmp_path):
    path = _synthetic_image(tmp_path)
    result = load_image(path)
    config = DetectionConfig(threshold=150)
    first = detect_features(result, config)
    second = detect_features(result, config)
    assert len(first.features) == len(second.features)
    for a, b in zip(first.features, second.features):
        assert a.x_mm == b.x_mm
        assert a.y_mm == b.y_mm
