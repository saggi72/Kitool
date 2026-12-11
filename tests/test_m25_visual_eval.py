"""M25 addendum tests: OpenCV-assisted candidate evaluation."""
import sys
from pathlib import Path

import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.models import PlacementCandidate  # noqa: E402
from phase1.pcb.placement_feedback.visual_eval import (  # noqa: E402
    PX_PER_MM,
    VisualComparison,
    VisualEvaluation,
    compare_visual,
    evaluate_visual,
    render_layout,
    visual_objective,
)

BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 60.0}


def _fp(reference, x, y, w=3.0, h=2.0):
    return {
        "reference": reference, "x_mm": x, "y_mm": y,
        "courtyard_local_w_mm": w, "courtyard_local_h_mm": h,
    }


def _footprints():
    return [
        _fp("U1", 20.0, 20.0, w=8.0, h=6.0),
        _fp("C1", 32.0, 20.0),
        _fp("R1", 80.0, 45.0),
    ]


def _candidate(ref="R1", x=45.0, y=20.0):
    return PlacementCandidate(
        candidate_id="C1", component_reference=ref,
        original_x_mm=80.0, original_y_mm=45.0,
        candidate_x_mm=x, candidate_y_mm=y,
    )


# --- rendering ------------------------------------------------------------

def test_render_shape():
    image = render_layout(_footprints(), BOARD)
    assert image.ndim == 3
    assert image.shape[2] == 3
    # Board 100x60 mm plus a 5 mm margin on each side.
    assert image.shape[1] == int(110 * PX_PER_MM)
    assert image.shape[0] == int(70 * PX_PER_MM)


def test_render_moves_component():
    baseline = render_layout(_footprints(), BOARD)
    moved = render_layout(_footprints(), BOARD, _candidate())
    assert not np.array_equal(baseline, moved)


def test_render_skips_missing_reference():
    footprints = [_fp("", 10.0, 10.0)]
    image = render_layout(footprints, BOARD)
    assert image.shape[0] > 0


def test_render_default_board_size():
    image = render_layout([], {})
    assert image.shape[0] >= 50


# --- evaluation -----------------------------------------------------------

def test_evaluate_baseline():
    evaluation = evaluate_visual(_footprints(), BOARD, None)
    assert evaluation.status == "COMPLETED"
    assert evaluation.candidate_id == "BASELINE"
    assert evaluation.region_count >= 2


def test_evaluate_candidate():
    evaluation = evaluate_visual(_footprints(), BOARD, _candidate())
    assert evaluation.status == "COMPLETED"
    assert evaluation.candidate_id == "C1"


def test_evaluate_cost_bounded():
    evaluation = evaluate_visual(_footprints(), BOARD, None)
    assert 0.0 <= evaluation.visual_cost <= 1.0


def test_evaluate_to_dict():
    data = evaluate_visual(_footprints(), BOARD, None).to_dict()
    assert data["candidate_id"] == "BASELINE"
    assert "visual_cost" in data


# --- comparison -----------------------------------------------------------

def test_compare_improved():
    """Moving a far component next to the group lowers the visual cost."""
    comparison = compare_visual(_footprints(), BOARD, _candidate())
    assert comparison.status == "COMPLETED"
    assert comparison.baseline is not None
    assert comparison.candidate is not None
    assert comparison.improved


def test_compare_worsened():
    """Moving a component away from the group raises the visual cost."""
    candidate = _candidate(x=95.0, y=55.0)
    comparison = compare_visual(_footprints(), BOARD, candidate)
    assert comparison.status == "COMPLETED"
    assert not comparison.improved


def test_compare_to_dict():
    data = compare_visual(_footprints(), BOARD, _candidate()).to_dict()
    assert data["schema_version"] == 1
    assert data["baseline"] is not None
    assert data["candidate"] is not None


# --- objective ------------------------------------------------------------

def test_visual_objective_returns_cost():
    cost = visual_objective(_footprints(), BOARD, _candidate())
    assert cost is not None
    assert 0.0 <= cost <= 1.0


def test_visual_objective_not_verified():
    """An empty board gives no region: the objective is None."""
    cost = visual_objective([], {}, _candidate())
    assert cost is None


# --- dataclasses ----------------------------------------------------------

def test_evaluation_to_dict_fields():
    evaluation = VisualEvaluation(candidate_id="X", visual_cost=0.5)
    data = evaluation.to_dict()
    assert data["candidate_id"] == "X"
    assert data["visual_cost"] == 0.5


def test_comparison_empty_to_dict():
    data = VisualComparison().to_dict()
    assert data["baseline"] is None
    assert data["candidate"] is None
