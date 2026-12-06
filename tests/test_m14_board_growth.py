"""M14 board growth tests."""
import pytest

from phase1.pcb.autolayout import (
    BoardGrowthResult,
    BoardGrowthStep,
    board_as_dict,
    grown_board_rect,
)
from phase1.pcb.autolayout.geometry import Rect
from phase1.pcb.autolayout.models import OptimizationConfig


# --- growth geometry ------------------------------------------------------

def test_grown_board_rect_keeps_origin():
    board = Rect(10.0, 20.0, 100.0, 80.0)
    grown = grown_board_rect(board, 2, 10.0)
    assert grown.x_mm == 10.0
    assert grown.y_mm == 20.0
    assert grown.width_mm == 120.0
    assert grown.height_mm == 100.0


def test_grown_board_rect_zero_steps():
    board = Rect(0.0, 0.0, 50.0, 50.0)
    grown = grown_board_rect(board, 0, 10.0)
    assert grown.width_mm == 50.0
    assert grown.height_mm == 50.0


def test_board_as_dict_roundtrip():
    board = Rect(5.0, 6.0, 70.0, 80.0)
    data = board_as_dict(board)
    assert data == {
        "x_mm": 5.0, "y_mm": 6.0, "width_mm": 70.0, "height_mm": 80.0,
    }


# --- growth result --------------------------------------------------------

def test_growth_result_not_needed():
    result = BoardGrowthResult(
        status="NOT_NEEDED",
        original_width_mm=100.0,
        original_height_mm=80.0,
        final_width_mm=100.0,
        final_height_mm=80.0,
    )
    assert not result.grown
    data = result.to_dict()
    assert data["status"] == "NOT_NEEDED"
    assert data["step_count"] == 0


def test_growth_result_grown():
    result = BoardGrowthResult(
        status="GROWN",
        original_width_mm=100.0,
        original_height_mm=80.0,
        final_width_mm=120.0,
        final_height_mm=100.0,
        steps=[
            BoardGrowthStep(0, 100.0, 80.0, 5, "FAIL", False),
            BoardGrowthStep(1, 110.0, 90.0, 2, "FAIL", False),
            BoardGrowthStep(2, 120.0, 100.0, 0, "PASS", True),
        ],
    )
    assert result.grown
    data = result.to_dict()
    assert data["step_count"] == 3
    assert data["steps"][-1]["accepted"] is True


def test_growth_result_failed():
    result = BoardGrowthResult(status="FAILED", reason="still invalid")
    assert not result.grown
    assert result.to_dict()["reason"] == "still invalid"


# --- config ---------------------------------------------------------------

def test_growth_config_defaults():
    config = OptimizationConfig()
    assert config.grow_board is True
    assert config.grow_step_mm == 10.0
    assert config.grow_max_steps == 5


def test_growth_config_serialized():
    config = OptimizationConfig(grow_step_mm=5.0, grow_max_steps=3)
    data = config.to_dict()
    assert data["grow_board"] is True
    assert data["grow_step_mm"] == 5.0
    assert data["grow_max_steps"] == 3


# --- courtyard offset -----------------------------------------------------

def test_footprint_rect_offset_centred():
    from phase1.pcb.autolayout.geometry import footprint_rect

    rect = footprint_rect(10.0, 20.0, 4.0, 6.0, 0.0)
    assert rect.x_mm == pytest.approx(8.0)
    assert rect.y_mm == pytest.approx(17.0)
    assert rect.right == pytest.approx(12.0)
    assert rect.bottom == pytest.approx(23.0)


def test_footprint_rect_offset_applied():
    # A courtyard that is not centred on the footprint origin.
    from phase1.pcb.autolayout.geometry import footprint_rect

    rect = footprint_rect(10.0, 20.0, 4.0, 6.0, 0.0,
                          offset_x_mm=2.0, offset_y_mm=-1.0)
    assert rect.x_mm == pytest.approx(10.0)
    assert rect.y_mm == pytest.approx(16.0)


def test_footprint_rect_offset_rotates_with_footprint():
    # At 90 degrees the local offset is rotated into the board frame.
    from phase1.pcb.autolayout.geometry import footprint_rect

    rect = footprint_rect(10.0, 20.0, 4.0, 6.0, 90.0,
                          offset_x_mm=2.0, offset_y_mm=0.0)
    # Local +x becomes board -y at 90 degrees (KiCad rotation direction).
    centre_x = rect.x_mm + rect.width_mm / 2.0
    centre_y = rect.y_mm + rect.height_mm / 2.0
    assert centre_x == pytest.approx(10.0)
    assert centre_y == pytest.approx(18.0)
