"""M25 Phase 9 tests: integration on real demo boards.

Runs the placement feedback pipeline on the real demo PCBs through the
pcbnew bridge. The tests skip when pcbnew is not available. The source
PCB is never modified.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    EXEC_COMPLETED,
    EXEC_INFEASIBLE,
    EXEC_NO_IMPROVEMENT,
    EXEC_NOT_VERIFIED,
    MODE_RECOMMEND_ONLY,
)
from phase1.pcb.placement_feedback.report import (  # noqa: E402
    write_feedback_output,
)
from phase1.vision.models import VisualInspectionFinding  # noqa: E402

DEMO = ROOT / "tests" / "demo_circuits"
BOARDS = ["power_module", "control_module", "signal_module"]


def _pcbnew_available() -> bool:
    try:
        from phase1.pcb.pcbnew_bridge import PCBNewBridge

        return PCBNewBridge().available()
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pcbnew_available(), reason="pcbnew not available"
)


def _analyze(name: str):
    from phase1.pcb.review.data_analyzer import analyze_pcb

    return analyze_pcb(DEMO / f"{name}.kicad_pcb")


def _finding_for(model):
    """A synthetic region finding on the first movable footprint."""
    movable = [
        fp for fp in model.footprints
        if not fp.get("locked") and fp.get("courtyard_w_mm")
    ]
    if not movable:
        return None
    reference = str(movable[0].get("reference", ""))
    return VisualInspectionFinding(
        rule_id="VIS-004", category="functional_region", severity="MINOR",
        status="WARNING", description="Synthetic region finding",
        components=[reference], confidence=0.7,
    )


@pytest.mark.parametrize("name", BOARDS)
def test_pipeline_on_demo_board(name):
    """The full pipeline runs on a real board without touching the file."""
    pcb = DEMO / f"{name}.kicad_pcb"
    before = pcb.read_bytes()
    model = _analyze(name)
    finding = _finding_for(model)
    if finding is None:
        pytest.skip("no movable footprint")

    result = run_placement_feedback(
        [finding], model.footprints, model.board,
        pcb_path=pcb,
    )
    assert result.execution_status in (
        EXEC_COMPLETED, EXEC_NO_IMPROVEMENT, EXEC_INFEASIBLE,
        EXEC_NOT_VERIFIED,
    )
    assert result.mode == MODE_RECOMMEND_ONLY
    assert result.baseline_metrics["component_count"] == len(
        model.footprints
    )
    # The source PCB is unchanged.
    assert pcb.read_bytes() == before


@pytest.mark.parametrize("name", BOARDS)
def test_candidates_validated_on_demo_board(name):
    """Every generated candidate carries a validation status."""
    model = _analyze(name)
    finding = _finding_for(model)
    if finding is None:
        pytest.skip("no movable footprint")
    result = run_placement_feedback(
        [finding], model.footprints, model.board,
    )
    for candidate in result.generated_candidates:
        assert candidate.status
    for candidate in result.rejected_candidates:
        assert candidate.rejection_reason


def test_report_written_for_demo_board(tmp_path):
    model = _analyze("power_module")
    finding = _finding_for(model)
    if finding is None:
        pytest.skip("no movable footprint")
    result = run_placement_feedback(
        [finding], model.footprints, model.board,
    )
    target = write_feedback_output(tmp_path, result)
    assert (target / "placement_feedback.json").is_file()
    assert (target / "placement_feedback.md").is_file()
    assert (target / "placement_feedback_report.html").is_file()


def test_locked_footprints_never_move():
    """A candidate never targets a locked footprint."""
    model = _analyze("power_module")
    locked = {
        str(fp.get("reference", ""))
        for fp in model.footprints if fp.get("locked")
    }
    finding = _finding_for(model)
    if finding is None:
        pytest.skip("no movable footprint")
    result = run_placement_feedback(
        [finding], model.footprints, model.board,
    )
    for candidate in result.generated_candidates:
        assert candidate.component_reference not in locked
