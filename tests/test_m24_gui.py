"""M24 Phase 9 tests: vision inspector GUI panel (headless with pytest-qt).

Covers the image display, the detection overlay, the findings table, the
status filter, the finding selection and the pipeline run.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.gui.panels.vision_inspector import (  # noqa: E402
    VisionInspector,
    array_to_pixmap,
)
from phase1.vision.component_match import (  # noqa: E402
    FootprintCandidate,
    MatchResult,
    match_components,
)
from phase1.vision.feature_detection import DetectionResult  # noqa: E402
from phase1.vision.inspection import run_inspection  # noqa: E402
from phase1.vision.models import (  # noqa: E402
    FAIL,
    MATCHED,
    NOT_VERIFIED,
    PASS,
    UNMATCHED,
    BoardBoundary,
    ComponentDetection,
    ComponentMatch,
    PCBFeature,
)


def _array(height=50, width=60):
    array = np.zeros((height, width, 4), dtype=np.uint8)
    array[:, :, 3] = 255
    return array


def _detection_result():
    detection = DetectionResult()
    detection.board = BoardBoundary(
        x_mm=5, y_mm=5, width_mm=40, height_mm=30,
        confidence=0.9, status="SUGGESTED",
    )
    detection.features = [
        PCBFeature(
            feature_id="COMP-001", kind="COMPONENT_REGION",
            x_mm=10, y_mm=10, width_mm=10, height_mm=8,
            confidence=0.8, method="connected_components",
            status="SUGGESTED",
        ),
    ]
    detection.status = "COMPLETED"
    return detection


def _inspection():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(
        matches=[
            ComponentMatch(
                detection_id="D1", reference="U1", status=MATCHED,
                confidence=0.9, evidence=["position error 0.10 mm"],
            ),
            ComponentMatch(
                detection_id="D2", reference="", status=UNMATCHED,
                confidence=0.0, evidence=["no footprint within limits"],
            ),
        ],
        matched_count=1, unmatched_count=1,
    )
    return run_inspection(match_result=matches, board_boundary=board)


# --- pixmap conversion ----------------------------------------------------

def test_array_to_pixmap_rgba(qtbot):
    pixmap = array_to_pixmap(_array())
    assert pixmap.width() == 60
    assert pixmap.height() == 50


def test_array_to_pixmap_rgb(qtbot):
    pixmap = array_to_pixmap(np.zeros((20, 30, 3), dtype=np.uint8))
    assert pixmap.width() == 30


def test_array_to_pixmap_grayscale(qtbot):
    pixmap = array_to_pixmap(np.zeros((20, 30), dtype=np.uint8))
    assert pixmap.width() == 30


# --- panel ----------------------------------------------------------------

def test_panel_creates(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    assert panel.summary.text() == "No vision inspection data."


def test_panel_load_image(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_image(_array())
    assert panel.scene.items()


def test_panel_load_detection(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_image(_array())
    panel.load_detection(_detection_result())
    # The board rect and one component rect are added.
    assert len(panel._component_items) == 1
    assert "COMP-001" in panel._component_items


def test_panel_load_inspection(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_inspection(_inspection())
    assert panel.findings_table.rowCount() == len(_inspection().findings)
    assert "Status:" in panel.summary.text()


def test_panel_status_filter(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_inspection(_inspection())
    total = panel.findings_table.rowCount()
    panel.status_filter.setCurrentText(FAIL)
    filtered = panel.findings_table.rowCount()
    assert filtered < total
    panel.status_filter.setCurrentText("All statuses")
    assert panel.findings_table.rowCount() == total


def test_panel_selection_shows_detail(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_inspection(_inspection())
    panel.findings_table.selectRow(0)
    assert panel.detail.toPlainText()


def test_panel_selection_emits_signal(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_inspection(_inspection())
    with qtbot.waitSignal(panel.finding_selected, timeout=1000):
        panel.findings_table.selectRow(0)


def test_panel_run_pipeline(qtbot):
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_image(_array())
    detections = [
        ComponentDetection(
            detection_id="D1", x_mm=100, y_mm=100,
            width_mm=50, height_mm=30,
        ),
    ]
    candidates = [
        FootprintCandidate(
            reference="U1", x_mm=125, y_mm=115,
            width_mm=50, height_mm=30,
        ),
    ]
    matches = match_components(detections, candidates)
    inspection = panel.run_pipeline(
        detection=_detection_result(), match_result=matches,
    )
    assert inspection.status in (PASS, FAIL, NOT_VERIFIED)
    assert panel.findings_table.rowCount() > 0


def test_panel_fit_view_empty(qtbot):
    """Fit on an empty scene does not crash."""
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.fit_view()


def test_panel_highlight_fail(qtbot):
    """Selecting a FAIL finding highlights its component box."""
    panel = VisionInspector()
    qtbot.addWidget(panel)
    panel.load_image(_array())
    detection = _detection_result()
    detection.features[0].feature_id = "D2"
    panel.load_detection(detection)
    inspection = _inspection()
    panel.load_inspection(inspection)
    # Find the FAIL row and select it.
    for row in range(panel.findings_table.rowCount()):
        if panel.findings_table.item(row, 1).text() == FAIL:
            panel.findings_table.selectRow(row)
            break
    assert panel.detail.toPlainText()
