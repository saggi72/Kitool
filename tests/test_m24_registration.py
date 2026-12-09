"""M24 Phase 3 tests: image-to-PCB registration.

Covers the board-box registration (scale + translation), the anchor-based
least squares registration, the residual measurement, the photograph
rejection and the confidence thresholds.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.models import (  # noqa: E402
    KIND_PHOTOGRAPH,
    NOT_VERIFIED,
    BoardBoundary,
    CoordinateTransform,
)
from phase1.vision.registration import (  # noqa: E402
    MIN_CONFIDENCE,
    PCBBoardBox,
    register_board,
    register_with_anchors,
)


def _image_board(x=100, y=50, w=1000, h=500, confidence=0.9):
    return BoardBoundary(
        x_mm=x, y_mm=y, width_mm=w, height_mm=h,
        confidence=confidence, status="SUGGESTED",
    )


def _pcb_board(x=25.95, y=25.95, w=96.1, h=48.05):
    return PCBBoardBox(x_mm=x, y_mm=y, width_mm=w, height_mm=h)


# --- coordinate transform -------------------------------------------------

def test_transform_identity():
    transform = CoordinateTransform()
    assert transform.image_to_pcb(10, 20) == (10, 20)


def test_transform_scale():
    transform = CoordinateTransform(scale_x=2.0, scale_y=3.0)
    assert transform.image_to_pcb(10, 10) == (20, 30)


def test_transform_offset():
    transform = CoordinateTransform(offset_x_mm=5.0, offset_y_mm=-5.0)
    assert transform.image_to_pcb(10, 10) == (15, 5)


def test_transform_rotation():
    transform = CoordinateTransform(rotation_deg=90.0)
    x, y = transform.image_to_pcb(10, 0)
    assert x == pytest.approx(0.0, abs=1e-9)
    assert y == pytest.approx(10.0, abs=1e-9)


def test_transform_to_dict():
    transform = CoordinateTransform(scale_x=0.1, scale_y=0.1)
    data = transform.to_dict()
    assert data["scale_x"] == 0.1


# --- board box registration -----------------------------------------------

def test_register_board_success():
    result = register_board(_image_board(), _pcb_board())
    assert result.status == "SUGGESTED"
    assert result.transform is not None
    assert result.confidence >= MIN_CONFIDENCE


def test_register_board_scale():
    result = register_board(_image_board(), _pcb_board())
    # 96.1 mm / 1000 px = 0.0961 mm/px
    assert result.transform.scale_x == pytest.approx(0.0961, rel=1e-3)


def test_register_board_maps_origin():
    result = register_board(_image_board(), _pcb_board())
    x, y = result.transform.image_to_pcb(100, 50)
    assert x == pytest.approx(25.95, abs=0.01)
    assert y == pytest.approx(25.95, abs=0.01)


def test_register_board_maps_center():
    image = _image_board()
    result = register_board(image, _pcb_board())
    cx = image.x_mm + image.width_mm / 2
    cy = image.y_mm + image.height_mm / 2
    x, y = result.transform.image_to_pcb(cx, cy)
    # The centre maps to the PCB centre.
    assert x == pytest.approx(25.95 + 96.1 / 2, abs=0.01)
    assert y == pytest.approx(25.95 + 48.05 / 2, abs=0.01)


def test_register_board_aspect_mismatch():
    """A different aspect ratio is rejected: the boundary may be wrong."""
    image = _image_board(w=1000, h=300)  # 3.33 ratio
    pcb = _pcb_board(w=96.1, h=48.05)  # 2.0 ratio
    result = register_board(image, pcb)
    assert result.status == NOT_VERIFIED
    assert "aspect" in result.reason


def test_register_board_no_boundary():
    image = BoardBoundary(status=NOT_VERIFIED)
    result = register_board(image, _pcb_board())
    assert result.status == NOT_VERIFIED
    assert "boundary" in result.reason


def test_register_board_too_small():
    image = _image_board(w=10, h=5)
    result = register_board(image, _pcb_board())
    assert result.status == NOT_VERIFIED
    assert "small" in result.reason


def test_register_board_no_pcb_size():
    result = register_board(_image_board(), PCBBoardBox())
    assert result.status == NOT_VERIFIED
    assert "size" in result.reason


def test_register_photograph_rejected():
    """A photograph needs perspective correction: NOT_VERIFIED."""
    result = register_board(
        _image_board(), _pcb_board(), image_kind=KIND_PHOTOGRAPH
    )
    assert result.status == NOT_VERIFIED
    assert "photograph" in result.reason.lower()


def test_register_low_confidence():
    image = _image_board(confidence=0.3)
    result = register_board(image, _pcb_board())
    assert result.status == NOT_VERIFIED


def test_register_result_to_dict():
    result = register_board(_image_board(), _pcb_board())
    data = result.to_dict()
    assert data["status"] == "SUGGESTED"
    assert data["transform"] is not None


# --- anchor registration --------------------------------------------------

def test_anchors_two_points():
    anchors = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 550.0), (122.05, 73.99)),
    ]
    result = register_with_anchors(anchors)
    assert result.status == "SUGGESTED"
    assert result.anchor_count == 2
    assert result.transform.scale_x == pytest.approx(0.0961, rel=1e-2)


def test_anchors_three_points():
    anchors = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 50.0), (122.05, 25.95)),
        ((100.0, 550.0), (25.95, 73.99)),
    ]
    result = register_with_anchors(anchors)
    assert result.status == "SUGGESTED"
    assert result.position_error_mm < 0.01


def test_anchors_one_point_rejected():
    result = register_with_anchors([((100.0, 50.0), (25.95, 25.95))])
    assert result.status == NOT_VERIFIED
    assert "two anchors" in result.reason


def test_anchors_no_points():
    result = register_with_anchors([])
    assert result.status == NOT_VERIFIED


def test_anchors_photograph_rejected():
    anchors = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 550.0), (122.05, 73.99)),
    ]
    result = register_with_anchors(anchors, image_kind=KIND_PHOTOGRAPH)
    assert result.status == NOT_VERIFIED


def test_anchors_residual_measured():
    """A noisy anchor raises the residual and lowers the confidence.

    Two anchors always fit exactly, so the residual needs three anchors.
    """
    clean = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 50.0), (122.05, 25.95)),
        ((100.0, 550.0), (25.95, 73.99)),
    ]
    noisy = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 50.0), (122.05, 25.95)),
        ((100.0, 550.0), (35.0, 85.0)),  # off by several mm
    ]
    clean_result = register_with_anchors(clean)
    noisy_result = register_with_anchors(noisy)
    assert noisy_result.position_error_mm > clean_result.position_error_mm
    assert noisy_result.confidence < clean_result.confidence


def test_anchors_same_image_point_rejected():
    """Two anchors on the same image point give no scale."""
    anchors = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((100.0, 50.0), (30.0, 30.0)),
    ]
    result = register_with_anchors(anchors)
    assert result.status == NOT_VERIFIED


def test_anchor_result_to_dict():
    anchors = [
        ((100.0, 50.0), (25.95, 25.95)),
        ((1100.0, 550.0), (122.05, 73.99)),
    ]
    data = register_with_anchors(anchors).to_dict()
    assert data["anchor_count"] == 2
    assert data["transform"] is not None
