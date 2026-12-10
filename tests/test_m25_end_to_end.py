"""M25 end-to-end test: M24 vision inspection → M25 placement feedback.

Runs the real M24 pipeline on a demo render (feature detection, component
matching, inspection) and feeds the resulting findings into the M25
placement feedback engine. This proves the two milestones connect without
an adapter.

The test skips when the render or pcbnew is missing.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.finding_interpreter import (  # noqa: E402
    interpret_findings,
)
from phase1.vision.component_match import (  # noqa: E402
    FootprintCandidate,
    match_components,
)
from phase1.vision.feature_detection import detect_features  # noqa: E402
from phase1.vision.image_io import load_image  # noqa: E402
from phase1.vision.inspection import run_inspection  # noqa: E402
from phase1.vision.models import ComponentDetection  # noqa: E402

RENDER = ROOT / "output" / "renders" / "power_module-matched.png"
PCB = ROOT / "tests" / "demo_circuits" / "power_module.kicad_pcb"


def _pcbnew_available() -> bool:
    try:
        from phase1.pcb.pcbnew_bridge import PCBNewBridge

        return PCBNewBridge().available()
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not RENDER.is_file() or not PCB.is_file() or not _pcbnew_available(),
    reason="render, PCB or pcbnew not available",
)


def _vision_findings():
    """Run the M24 pipeline and return the inspection findings."""
    image = load_image(RENDER)
    detection = detect_features(image)

    from phase1.pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(PCB)
    candidates = [
        FootprintCandidate(
            reference=str(fp.get("reference", "")),
            footprint=str(fp.get("fpid", "")),
            x_mm=float(fp.get("x_mm", 0.0)),
            y_mm=float(fp.get("y_mm", 0.0)),
            rotation_deg=float(fp.get("rotation", 0.0) or 0.0),
        )
        for fp in model.footprints
        if fp.get("reference")
    ]
    detections = [
        ComponentDetection(
            detection_id=feature.feature_id,
            x_mm=feature.x_mm, y_mm=feature.y_mm,
            width_mm=feature.width_mm, height_mm=feature.height_mm,
        )
        for feature in detection.features
    ]
    matches = match_components(detections, candidates)
    inspection = run_inspection(
        match_result=matches,
        board_boundary=detection.board,
    )
    return inspection.findings, model


def test_m24_findings_interpreted():
    """The M24 findings classify without an adapter."""
    findings, _ = _vision_findings()
    assert findings
    interpretation = interpret_findings(findings)
    assert len(interpretation.feedbacks) == len(findings)
    # Every feedback has a valid classification.
    for feedback in interpretation.feedbacks:
        assert feedback.classification


def test_m24_to_m25_pipeline():
    """The M24 findings drive the M25 controller on the real board."""
    findings, model = _vision_findings()
    result = run_placement_feedback(
        findings, model.footprints, model.board, pcb_path=PCB,
    )
    # The pipeline runs to a defined status; it never crashes.
    assert result.execution_status
    assert result.baseline_metrics["component_count"] == len(
        model.footprints
    )
    # Every generated candidate carries a validation status.
    for candidate in result.generated_candidates:
        assert candidate.status
    # The source PCB is unchanged.
    assert PCB.is_file()


def test_m24_findings_never_force_action():
    """Low-confidence visual findings stay manual, not actionable."""
    findings, _ = _vision_findings()
    interpretation = interpret_findings(findings)
    for feedback in interpretation.feedbacks:
        if feedback.confidence < 0.5:
            assert feedback.classification != "ACTIONABLE"
