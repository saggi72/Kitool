"""M25 Phase 6 tests: placement feedback controller."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    ControllerConfig,
    preview_payload,
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    EXEC_COMPLETED,
    EXEC_INFEASIBLE,
    EXEC_NO_IMPROVEMENT,
    EXEC_NOT_VERIFIED,
    MODE_APPLY_TO_WORKING_COPY,
    MODE_PREVIEW,
    MODE_RECOMMEND_ONLY,
    MODE_VALIDATE_ONLY,
)
from phase1.vision.models import VisualInspectionFinding  # noqa: E402

BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 100.0}


def _fp(reference, x, y, w=5.0, h=5.0, locked=False, nets=None):
    return {
        "reference": reference, "x_mm": x, "y_mm": y,
        "rotation": 0.0, "locked": locked,
        "courtyard_local_w_mm": w, "courtyard_local_h_mm": h,
        "pads": [{"net": n} for n in (nets or [])],
    }


def _finding(components=None, confidence=0.7):
    return VisualInspectionFinding(
        rule_id="VIS-004", category="functional_region", severity="MINOR",
        status="WARNING", description="Block fragmented",
        components=components or ["U1"], confidence=confidence,
    )


def _footprints():
    return [
        _fp("U1", 10.0, 10.0, nets=["SPI_CLK"]),
        _fp("C1", 15.0, 10.0, w=3.0, h=2.0, nets=["SPI_CLK"]),
        _fp("U2", 60.0, 60.0),
    ]


# --- modes ----------------------------------------------------------------

def test_recommend_only_default():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
    )
    assert result.mode == MODE_RECOMMEND_ONLY
    assert result.execution_status in (
        EXEC_COMPLETED, EXEC_NO_IMPROVEMENT
    )


def test_validate_only_no_candidates():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        config=ControllerConfig(mode=MODE_VALIDATE_ONLY),
    )
    assert result.execution_status == EXEC_COMPLETED
    assert result.generated_candidates == []
    assert "Validate-only" in result.stopping_reason


def test_preview_mode_payload():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
        config=ControllerConfig(mode=MODE_PREVIEW),
    )
    payload = preview_payload(result)
    if result.selected_candidate is not None:
        assert payload["status"] == "READY"
        assert payload["markers"]
    else:
        assert payload["status"] == "NOT_VERIFIED"


def test_apply_to_working_copy_changeset():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
        config=ControllerConfig(mode=MODE_APPLY_TO_WORKING_COPY),
    )
    if result.changeset is not None:
        assert result.changeset.change_count == 1
        assert "source PCB is unchanged" in result.stopping_reason


def test_invalid_mode_rejected():
    with pytest.raises(ValueError, match="mode"):
        ControllerConfig(mode="BOGUS")


# --- workflow -------------------------------------------------------------

def test_no_findings():
    result = run_placement_feedback([], _footprints(), BOARD)
    assert result.execution_status == EXEC_NOT_VERIFIED
    assert "No findings" in result.stopping_reason


def test_non_actionable_findings():
    finding = VisualInspectionFinding(
        rule_id="VIS-010", category="board_boundary", severity="INFO",
        status="PASS", description="ok", confidence=0.9,
    )
    result = run_placement_feedback([finding], _footprints(), BOARD)
    assert result.execution_status == EXEC_INFEASIBLE


def test_all_candidates_rejected():
    """A locked component cannot move: no candidate is generated."""
    footprints = [_fp("U1", 10.0, 10.0, locked=True)]
    result = run_placement_feedback([_finding()], footprints, BOARD)
    assert result.execution_status == EXEC_INFEASIBLE
    assert "No candidate" in result.stopping_reason


def test_baseline_metrics_measured():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
    )
    baseline = result.baseline_metrics
    assert baseline["component_count"] == 3
    assert baseline["group_count"] == 1
    # U1 (10,10) and C1 (15,10): centroid (12.5,10), mean 2.5 mm.
    assert baseline["mean_dispersion_mm"] == pytest.approx(2.5)


def test_improvement_summary_measured():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
    )
    summary = result.improvement_summary
    assert "mean_dispersion_before_mm" in summary
    assert "improved" in summary


def test_no_false_improvement_claim():
    """When no candidate improves the metric, the status says so."""
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
    )
    if not result.improvement_summary.get("improved"):
        assert result.execution_status == EXEC_NO_IMPROVEMENT


def test_result_to_dict():
    result = run_placement_feedback(
        [_finding()], _footprints(), BOARD,
        groups={"U1": ["U1", "C1"]},
    )
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["mode"] == MODE_RECOMMEND_ONLY
    assert data["feedback_count"] == 1


def test_elapsed_recorded():
    result = run_placement_feedback([_finding()], _footprints(), BOARD)
    assert result.elapsed_s >= 0.0


def test_preview_payload_empty():
    result = run_placement_feedback([], _footprints(), BOARD)
    payload = preview_payload(result)
    assert payload["status"] == "NOT_VERIFIED"
    assert payload["markers"] == []
