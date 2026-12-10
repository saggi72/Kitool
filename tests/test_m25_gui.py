"""M25 Phase 8 tests: placement feedback GUI panel (headless with pytest-qt)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.gui.panels.placement_feedback import (  # noqa: E402
    PlacementFeedbackPanel,
)
from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    ControllerConfig,
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    CANDIDATE_REJECTED,
    CANDIDATE_VALID,
    MODE_PREVIEW,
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


def _result():
    finding = VisualInspectionFinding(
        rule_id="VIS-004", category="functional_region", severity="MINOR",
        status="WARNING", description="Block fragmented",
        components=["U1"], confidence=0.7,
    )
    footprints = [
        _fp("U1", 10.0, 10.0, nets=["SPI_CLK"]),
        _fp("C1", 15.0, 10.0, w=3.0, h=2.0, nets=["SPI_CLK"]),
    ]
    return run_placement_feedback(
        [finding], footprints, BOARD,
        groups={"U1": ["U1", "C1"]},
        config=ControllerConfig(mode=MODE_PREVIEW),
    )


# --- panel ----------------------------------------------------------------

def test_panel_creates(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    assert panel.summary.text() == "No placement feedback data."


def test_panel_load_result(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    result = _result()
    panel.load_result(result)
    assert panel.feedback_table.rowCount() == len(result.feedbacks)
    assert "Status:" in panel.summary.text()


def test_panel_candidates_listed(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    result = _result()
    panel.load_result(result)
    total = len(result.generated_candidates) + len(
        result.rejected_candidates
    )
    assert panel.candidate_table.rowCount() == total


def test_panel_status_filter(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    result = _result()
    panel.load_result(result)
    total = panel.candidate_table.rowCount()
    panel.status_filter.setCurrentText(CANDIDATE_REJECTED)
    filtered = panel.candidate_table.rowCount()
    assert filtered <= total
    panel.status_filter.setCurrentText("All statuses")
    assert panel.candidate_table.rowCount() == total


def test_panel_class_filter(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    panel.load_result(_result())
    total = panel.feedback_table.rowCount()
    panel.class_filter.setCurrentText("INFORMATIONAL")
    assert panel.feedback_table.rowCount() <= total


def test_panel_selection_shows_detail(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    panel.load_result(_result())
    if panel.candidate_table.rowCount():
        panel.candidate_table.selectRow(0)
        assert panel.detail.toPlainText()


def test_panel_selection_emits_signal(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    panel.load_result(_result())
    if panel.candidate_table.rowCount():
        with qtbot.waitSignal(panel.candidate_selected, timeout=1000):
            panel.candidate_table.selectRow(0)


def test_panel_preview_drawn(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    result = _result()
    panel.load_result(result)
    if result.selected_candidate is not None:
        assert panel.scene.items()


def test_panel_valid_candidate_color(qtbot):
    panel = PlacementFeedbackPanel()
    qtbot.addWidget(panel)
    panel.load_result(_result())
    for row in range(panel.candidate_table.rowCount()):
        if panel.candidate_table.item(row, 5).text() == CANDIDATE_VALID:
            assert panel.candidate_table.item(row, 5).foreground()
            break
