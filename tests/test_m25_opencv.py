"""M25 addendum tests: OpenCV preprocessing, detection, registration,
layout analysis, anomaly detection and reference comparison."""
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.opencv_engine import (  # noqa: E402
    CONTRAST_CLAHE,
    CONTRAST_GAMMA,
    CONTRAST_HISTOGRAM,
    DENOISE_BILATERAL,
    DENOISE_GAUSSIAN,
    DENOISE_MEDIAN,
    DENOISE_NONE,
    THRESH_ADAPTIVE,
    THRESH_GLOBAL,
    THRESH_OTSU,
    OpenCVError,
    OpenCVRegistration,
    PreprocessConfig,
    apply_transform,
    compare_layouts,
    denoise,
    density_heatmap,
    detect_anomalies,
    detect_board_boundary,
    detect_component_regions,
    draw_detections,
    enhance_contrast,
    group_metrics,
    inter_group_distance,
    load_cv_image,
    nearest_neighbor_distances,
    preprocess,
    register_board_box,
    register_homography,
    threshold,
    to_gray,
    to_hsv,
    to_lab,
)
from phase1.vision.opencv_engine.detection import (  # noqa: E402
    BoardDetection,
    ContourRegion,
)
from phase1.vision.opencv_engine.layout_analysis import (  # noqa: E402
    DensityResult,
    GroupMetrics,
)

RENDER = ROOT / "output" / "renders" / "power_module-matched.png"


def _synthetic_board(width=400, height=300):
    """A dark board on a light background with three bright components."""
    image = np.full((height, width, 3), 240, dtype=np.uint8)
    cv2.rectangle(image, (40, 40), (360, 260), (40, 80, 40), -1)
    for x in (100, 180, 260):
        cv2.rectangle(image, (x, 120), (x + 40, 160), (220, 220, 220), -1)
    return image


def _save_png(tmp_path, image, name="board.png"):
    path = tmp_path / name
    cv2.imwrite(str(path), image)
    return path


# --- loading --------------------------------------------------------------

def test_load_png(tmp_path):
    path = _save_png(tmp_path, _synthetic_board())
    image = load_cv_image(path)
    assert image.shape == (300, 400, 3)


def test_load_missing_file(tmp_path):
    with pytest.raises(OpenCVError, match="does not exist"):
        load_cv_image(tmp_path / "missing.png")


def test_load_unsupported_format(tmp_path):
    path = tmp_path / "board.xyz"
    path.write_bytes(b"data")
    with pytest.raises(OpenCVError, match="Unsupported"):
        load_cv_image(path)


def test_load_corrupted_file(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not an image")
    with pytest.raises(OpenCVError, match="decode"):
        load_cv_image(path)


def test_load_real_render():
    if not RENDER.is_file():
        pytest.skip("render not available")
    image = load_cv_image(RENDER)
    assert image.ndim == 3
    assert image.shape[0] > 100


# --- color spaces ---------------------------------------------------------

def test_to_gray():
    image = _synthetic_board()
    gray = to_gray(image)
    assert gray.ndim == 2
    assert gray.shape == image.shape[:2]


def test_to_hsv():
    hsv = to_hsv(_synthetic_board())
    assert hsv.shape[2] == 3


def test_to_lab():
    lab = to_lab(_synthetic_board())
    assert lab.shape[2] == 3


def test_to_gray_from_gray():
    gray = np.zeros((10, 10), dtype=np.uint8)
    assert to_gray(gray).ndim == 2


# --- denoise --------------------------------------------------------------

def test_denoise_none():
    image = _synthetic_board()
    result = denoise(image, DENOISE_NONE)
    assert np.array_equal(result, image)


def test_denoise_gaussian():
    result = denoise(_synthetic_board(), DENOISE_GAUSSIAN, 5)
    assert result.shape == (300, 400, 3)


def test_denoise_median():
    result = denoise(_synthetic_board(), DENOISE_MEDIAN, 3)
    assert result.shape == (300, 400, 3)


def test_denoise_bilateral():
    result = denoise(_synthetic_board(), DENOISE_BILATERAL, 5)
    assert result.shape == (300, 400, 3)


def test_denoise_unknown():
    with pytest.raises(OpenCVError, match="Unknown denoise"):
        denoise(_synthetic_board(), "BOGUS")


# --- contrast -------------------------------------------------------------

def test_contrast_histogram():
    result = enhance_contrast(_synthetic_board(), CONTRAST_HISTOGRAM)
    assert result.ndim == 2


def test_contrast_clahe():
    result = enhance_contrast(_synthetic_board(), CONTRAST_CLAHE)
    assert result.ndim == 2


def test_contrast_gamma():
    result = enhance_contrast(_synthetic_board(), CONTRAST_GAMMA, gamma=0.5)
    assert result.ndim == 2


def test_contrast_unknown():
    with pytest.raises(OpenCVError, match="Unknown contrast"):
        enhance_contrast(_synthetic_board(), "BOGUS")


# --- threshold ------------------------------------------------------------

def test_threshold_global():
    binary = threshold(_synthetic_board(), THRESH_GLOBAL)
    assert set(np.unique(binary)) <= {0, 255}


def test_threshold_adaptive():
    binary = threshold(_synthetic_board(), THRESH_ADAPTIVE)
    assert binary.shape == (300, 400)


def test_threshold_otsu():
    binary = threshold(_synthetic_board(), THRESH_OTSU)
    assert set(np.unique(binary)) <= {0, 255}


def test_threshold_unknown():
    with pytest.raises(OpenCVError, match="Unknown threshold"):
        threshold(_synthetic_board(), "BOGUS")


# --- preprocessing --------------------------------------------------------

def test_preprocess_stages():
    result = preprocess(_synthetic_board())
    assert "load" in result.stages
    assert "gray" in result.stages
    assert any(s.startswith("threshold") for s in result.stages)
    assert result.binary is not None


def test_preprocess_resize():
    config = PreprocessConfig(max_dimension_px=200)
    result = preprocess(_synthetic_board(), config)
    assert max(result.original.shape[:2]) == 200


def test_preprocess_does_not_modify_original():
    image = _synthetic_board()
    before = image.copy()
    preprocess(image)
    assert np.array_equal(image, before)


def test_preprocess_result_to_dict():
    data = preprocess(_synthetic_board()).to_dict()
    assert data["schema_version"] == 1
    assert data["shape"]


# --- board detection ------------------------------------------------------

def test_detect_board_synthetic():
    board = detect_board_boundary(_synthetic_board())
    assert board.status == "SUGGESTED"
    assert board.confidence >= 0.5
    assert board.usable
    # The board is the dark rectangle (40,40)-(360,260).
    assert board.width == pytest.approx(320, abs=10)
    assert board.height == pytest.approx(220, abs=10)


def test_detect_board_blank_image():
    blank = np.full((100, 100, 3), 128, dtype=np.uint8)
    board = detect_board_boundary(blank)
    assert board.status == "NOT_VERIFIED"
    assert not board.usable


def test_detect_board_real_render():
    if not RENDER.is_file():
        pytest.skip("render not available")
    image = load_cv_image(RENDER)
    board = detect_board_boundary(image)
    assert board.status == "SUGGESTED"
    assert board.usable


def test_detect_board_rotated():
    image = np.full((400, 400, 3), 240, dtype=np.uint8)
    rect = ((200, 200), (200, 120), 30.0)
    box = cv2.boxPoints(rect).astype(np.int32)
    cv2.fillPoly(image, [box], (40, 80, 40))
    board = detect_board_boundary(image)
    assert board.status == "SUGGESTED"


# --- component regions ----------------------------------------------------

def test_detect_regions_synthetic():
    image = _synthetic_board()
    board = detect_board_boundary(image)
    regions = detect_component_regions(image, board)
    assert len(regions.regions) == 3
    assert all(r.area > 0 for r in regions.regions)


def test_detect_regions_no_board():
    """Without a board boundary the whole-image threshold finds the
    background, not the components: the result is NOT_VERIFIED."""
    image = _synthetic_board()
    regions = detect_component_regions(image)
    assert regions.status == "NOT_VERIFIED"
    assert regions.regions == []


def test_detect_regions_real_render():
    if not RENDER.is_file():
        pytest.skip("render not available")
    image = load_cv_image(RENDER)
    board = detect_board_boundary(image)
    regions = detect_component_regions(image, board)
    # The power_module render has 12 footprints.
    assert len(regions.regions) >= 8


def test_detect_regions_min_area():
    image = _synthetic_board()
    board = detect_board_boundary(image)
    regions = detect_component_regions(image, board, min_area_px=10000)
    assert len(regions.regions) == 0
    assert regions.status == "NOT_VERIFIED"


def test_draw_detections():
    image = _synthetic_board()
    board = detect_board_boundary(image)
    regions = detect_component_regions(image, board)
    canvas = draw_detections(image, board, regions.regions)
    assert canvas.shape == image.shape
    assert not np.array_equal(canvas, image)


# --- registration ---------------------------------------------------------

def test_register_board_box():
    board = BoardDetection(
        x=100, y=50, width=1000, height=500,
        confidence=0.9, status="SUGGESTED",
    )
    reg = register_board_box(board, 96.1, 48.05)
    assert reg.status == "SUGGESTED"
    assert reg.usable
    assert reg.matrix[0][0] == pytest.approx(0.0961, rel=1e-3)


def test_register_board_box_maps_origin():
    board = BoardDetection(
        x=100, y=50, width=1000, height=500,
        confidence=0.9, status="SUGGESTED",
    )
    reg = register_board_box(board, 96.1, 48.05, pcb_x_mm=25.95,
                             pcb_y_mm=25.95)
    x, y = apply_transform(reg, 100, 50)
    assert x == pytest.approx(25.95, abs=0.01)
    assert y == pytest.approx(25.95, abs=0.01)


def test_register_board_box_aspect_mismatch():
    board = BoardDetection(
        x=0, y=0, width=1000, height=300,
        confidence=0.9, status="SUGGESTED",
    )
    reg = register_board_box(board, 96.1, 48.05)
    assert reg.status == "NOT_VERIFIED"
    assert "aspect" in reg.reason


def test_register_board_box_no_boundary():
    board = BoardDetection(status="NOT_VERIFIED")
    reg = register_board_box(board, 96.1, 48.05)
    assert reg.status == "NOT_VERIFIED"


def test_register_board_box_no_pcb_size():
    board = BoardDetection(
        x=0, y=0, width=100, height=50,
        confidence=0.9, status="SUGGESTED",
    )
    reg = register_board_box(board, 0.0, 0.0)
    assert reg.status == "NOT_VERIFIED"


def test_register_homography():
    image_points = [(0, 0), (100, 0), (100, 100), (0, 100)]
    pcb_points = [(10, 10), (110, 10), (110, 110), (10, 110)]
    reg = register_homography(image_points, pcb_points)
    assert reg.status == "SUGGESTED"
    assert reg.reprojection_error_mm < 0.01
    assert reg.inlier_count == 4


def test_register_homography_too_few_anchors():
    reg = register_homography([(0, 0), (100, 0)], [(0, 0), (100, 0)])
    assert reg.status == "NOT_VERIFIED"
    assert "at least" in reg.reason


def test_register_homography_outlier_rejected():
    image_points = [(0, 0), (100, 0), (100, 100), (0, 100)]
    # One anchor is far off: the residual exceeds the limit.
    pcb_points = [(10, 10), (110, 10), (110, 110), (50, 50)]
    reg = register_homography(image_points, pcb_points)
    assert reg.status == "NOT_VERIFIED"
    assert "reprojection" in reg.reason


def test_register_homography_length_mismatch():
    reg = register_homography(
        [(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 0), (1, 0)]
    )
    assert reg.status == "NOT_VERIFIED"


def test_registration_to_dict():
    reg = OpenCVRegistration(status="SUGGESTED", confidence=0.9)
    data = reg.to_dict()
    assert data["schema_version"] == 1
    assert data["status"] == "SUGGESTED"


# --- layout analysis ------------------------------------------------------

def _region(x, y, w=20, h=20):
    return ContourRegion(x=x, y=y, width=w, height=h, area=w * h)


def test_group_metrics_compact():
    regions = [_region(100, 100), _region(110, 100), _region(105, 110)]
    metrics = group_metrics("G1", regions)
    assert metrics.member_count == 3
    assert metrics.compactness > 0.9
    assert not metrics.fragmented


def test_group_metrics_fragmented():
    regions = [_region(0, 0), _region(1000, 1000)]
    metrics = group_metrics("G1", regions)
    assert metrics.fragmented
    assert metrics.compactness == 0.0


def test_group_metrics_empty():
    metrics = group_metrics("G1", [])
    assert metrics.member_count == 0


def test_group_metrics_to_dict():
    data = group_metrics("G1", [_region(0, 0)]).to_dict()
    assert data["group_id"] == "G1"


def test_density_heatmap():
    regions = [_region(100, 100), _region(105, 105), _region(300, 200)]
    density = density_heatmap(regions, (300, 400))
    assert density.heatmap is not None
    assert density.max_density > 0
    assert density.hotspots


def test_density_heatmap_empty():
    density = density_heatmap([], (300, 400))
    assert density.status == "NOT_VERIFIED"


def test_nearest_neighbor_distances():
    regions = [_region(0, 0), _region(10, 0), _region(100, 0)]
    distances = nearest_neighbor_distances(regions)
    assert len(distances) == 3
    assert min(distances) == pytest.approx(10.0)


def test_nearest_neighbor_single():
    assert nearest_neighbor_distances([_region(0, 0)]) == []


def test_inter_group_distance():
    a = GroupMetrics(group_id="A", centroid=(0.0, 0.0))
    b = GroupMetrics(group_id="B", centroid=(30.0, 40.0))
    assert inter_group_distance(a, b) == pytest.approx(50.0)


# --- reference comparison -------------------------------------------------

def test_compare_identical():
    image = _synthetic_board()
    result = compare_layouts(image, image)
    assert result.diff_fraction == 0.0
    assert result.edge_similarity == 1.0
    assert result.occupancy_similarity == 1.0


def test_compare_shifted_component():
    reference = _synthetic_board()
    current = _synthetic_board()
    cv2.rectangle(current, (100, 120), (140, 160), (40, 80, 40), -1)
    cv2.rectangle(current, (110, 130), (150, 170), (220, 220, 220), -1)
    result = compare_layouts(current, reference)
    assert result.diff_fraction > 0.0
    assert result.edge_similarity < 1.0


def test_compare_different_size():
    reference = _synthetic_board()
    current = cv2.resize(reference, (200, 150))
    result = compare_layouts(current, reference)
    assert result.status == "COMPLETED"


def test_compare_missing_image():
    result = compare_layouts(None, None)
    assert result.status == "NOT_VERIFIED"


def test_compare_overlay():
    reference = _synthetic_board()
    current = _synthetic_board()
    cv2.rectangle(current, (100, 120), (140, 160), (40, 80, 40), -1)
    result = compare_layouts(current, reference)
    assert result.overlay is not None
    assert result.difference_image is not None


# --- anomaly detection ----------------------------------------------------

def test_anomaly_fragmented_group():
    metrics = GroupMetrics(
        group_id="G1", member_count=3, compactness=0.1, fragmented=True,
        mean_distance_px=500.0,
    )
    result = detect_anomalies([], [metrics])
    assert result.anomalies
    assert result.anomalies[0].anomaly_type == "GROUP_FRAGMENTATION"
    assert result.anomalies[0].status == "WARNING"


def test_anomaly_scattered_group():
    metrics = GroupMetrics(
        group_id="G1", member_count=3, compactness=0.2, fragmented=False,
    )
    result = detect_anomalies([], [metrics])
    assert result.anomalies[0].anomaly_type == "GROUP_SCATTERED"


def test_anomaly_high_density():
    density = DensityResult(max_density=0.95, hotspots=[{"x": 10, "y": 20}])
    result = detect_anomalies([], [], density)
    assert result.anomalies[0].anomaly_type == "HIGH_LOCAL_DENSITY"


def test_anomaly_reference_deviation():
    comparison = type("C", (), {
        "status": "COMPLETED", "diff_fraction": 0.10,
        "edge_similarity": 0.8,
    })()
    result = detect_anomalies([], [], None, comparison)
    assert result.anomalies[0].anomaly_type == "REFERENCE_DEVIATION"


def test_anomaly_large_difference():
    comparison = type("C", (), {
        "status": "COMPLETED", "diff_fraction": 0.30,
        "edge_similarity": 0.5,
    })()
    result = detect_anomalies([], [], None, comparison)
    assert result.anomalies[0].anomaly_type == "LARGE_REFERENCE_DIFFERENCE"
    assert result.anomalies[0].severity == "MAJOR"


def test_anomaly_none():
    metrics = GroupMetrics(
        group_id="G1", member_count=3, compactness=0.9, fragmented=False,
    )
    result = detect_anomalies([], [metrics])
    assert result.anomalies == []


def test_anomaly_to_dict():
    metrics = GroupMetrics(
        group_id="G1", compactness=0.1, fragmented=True,
        mean_distance_px=500.0,
    )
    data = detect_anomalies([], [metrics]).to_dict()
    assert data["schema_version"] == 1
    assert data["anomaly_count"] == 1
    assert data["anomalies"][0]["evidence"]


# --- full pipeline --------------------------------------------------------

def test_full_pipeline_synthetic():
    """The whole chain runs on one synthetic image."""
    image = _synthetic_board()
    pre = preprocess(image)
    board = detect_board_boundary(pre.original)
    regions = detect_component_regions(pre.original, board)
    reg = register_board_box(board, 100.0, 70.0)
    metrics = group_metrics("ALL", regions.regions)
    density = density_heatmap(regions.regions, pre.original.shape[:2])
    anomalies = detect_anomalies(regions.regions, [metrics], density)
    assert board.usable
    assert regions.regions
    assert reg.usable
    assert anomalies.status == "COMPLETED"


def test_full_pipeline_real_render():
    if not RENDER.is_file():
        pytest.skip("render not available")
    image = load_cv_image(RENDER)
    pre = preprocess(image, PreprocessConfig(max_dimension_px=800))
    board = detect_board_boundary(pre.original)
    regions = detect_component_regions(pre.original, board)
    assert board.usable
    assert len(regions.regions) >= 8
