"""M25 Phase 1-2 tests: data model and finding interpretation."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.models import (  # noqa: E402
    ACTIONABLE,
    CANDIDATE_VALID,
    EXEC_NOT_VERIFIED,
    INFORMATIONAL,
    KIND_LOCAL_TRANSLATION,
    MANUAL_REVIEW,
    MODE_RECOMMEND_ONLY,
    NOT_ACTIONABLE,
    PlacementCandidate,
    PlacementChangeSet,
    PlacementFeedback,
    PlacementOptimizationResult,
)
from phase1.pcb.placement_feedback.finding_interpreter import (  # noqa: E402
    MIN_ACTIONABLE_CONFIDENCE,
    classify_finding,
    dependency_groups,
    interpret_findings,
)
from phase1.vision.models import VisualInspectionFinding  # noqa: E402


def _visual(rule_id="VIS-004", category="functional_region",
            status="WARNING", confidence=0.6, components=None):
    return VisualInspectionFinding(
        rule_id=rule_id, category=category, severity="MINOR",
        status=status, description="test finding",
        components=components or [], confidence=confidence,
    )


# --- models ---------------------------------------------------------------

def test_feedback_validates_classification():
    with pytest.raises(ValueError, match="classification"):
        PlacementFeedback(feedback_id="FB-1", classification="BOGUS")


def test_feedback_actionable_property():
    feedback = PlacementFeedback(feedback_id="FB-1", classification=ACTIONABLE)
    assert feedback.actionable
    other = PlacementFeedback(feedback_id="FB-2", classification=INFORMATIONAL)
    assert not other.actionable


def test_candidate_delta():
    candidate = PlacementCandidate(
        candidate_id="C1", component_reference="U1",
        original_x_mm=10, original_y_mm=10,
        candidate_x_mm=13, candidate_y_mm=14,
    )
    assert candidate.delta_mm == pytest.approx(5.0)


def test_candidate_validates_kind():
    with pytest.raises(ValueError, match="kind"):
        PlacementCandidate(
            candidate_id="C1", component_reference="U1", kind="BOGUS"
        )


def test_candidate_validates_status():
    with pytest.raises(ValueError, match="status"):
        PlacementCandidate(
            candidate_id="C1", component_reference="U1", status="BOGUS"
        )


def test_candidate_to_dict():
    candidate = PlacementCandidate(
        candidate_id="C1", component_reference="U1",
        kind=KIND_LOCAL_TRANSLATION, status=CANDIDATE_VALID,
    )
    data = candidate.to_dict()
    assert data["candidate_id"] == "C1"
    assert data["status"] == CANDIDATE_VALID


def test_changeset_timestamp():
    changeset = PlacementChangeSet(changeset_id="CS-1")
    assert changeset.creation_timestamp


def test_changeset_change_count():
    changeset = PlacementChangeSet(
        changeset_id="CS-1", changes=[{"reference": "U1"}]
    )
    assert changeset.change_count == 1


def test_optimization_result_validates_status():
    with pytest.raises(ValueError, match="status"):
        PlacementOptimizationResult(
            optimization_id="O1", execution_status="BOGUS"
        )


def test_optimization_result_validates_mode():
    with pytest.raises(ValueError, match="mode"):
        PlacementOptimizationResult(optimization_id="O1", mode="BOGUS")


def test_optimization_result_to_dict():
    result = PlacementOptimizationResult(optimization_id="O1")
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["mode"] == MODE_RECOMMEND_ONLY
    assert data["execution_status"] == EXEC_NOT_VERIFIED


# --- classification -------------------------------------------------------

def test_classify_pass_is_informational():
    assert classify_finding(_visual(status="PASS")) == INFORMATIONAL


def test_classify_not_verified_is_manual():
    assert classify_finding(_visual(status="NOT_VERIFIED")) == MANUAL_REVIEW


def test_classify_electrical_not_actionable():
    finding = _visual(rule_id="PWR-001", category="POWER_INTEGRITY",
                      status="FAIL", confidence=0.9)
    assert classify_finding(finding) == NOT_ACTIONABLE


def test_classify_placement_rule_actionable():
    assert classify_finding(_visual(rule_id="VIS-004")) == ACTIONABLE


def test_classify_low_confidence_manual():
    finding = _visual(rule_id="VIS-004",
                      confidence=MIN_ACTIONABLE_CONFIDENCE - 0.1)
    assert classify_finding(finding) == MANUAL_REVIEW


def test_classify_unknown_fail_manual():
    finding = _visual(rule_id="XYZ-999", category="UNKNOWN_CAT",
                      status="FAIL", confidence=0.9)
    assert classify_finding(finding) == MANUAL_REVIEW


# --- interpretation -------------------------------------------------------

def test_interpret_creates_feedback_per_finding():
    findings = [_visual(), _visual(rule_id="VIS-010", status="PASS")]
    result = interpret_findings(findings)
    assert len(result.feedbacks) == 2
    assert result.actionable_count == 1


def test_interpret_empty():
    result = interpret_findings([])
    assert result.status == "NOT_VERIFIED"


def test_interpret_components_extracted():
    finding = _visual(components=["U1", "C1"])
    result = interpret_findings([finding])
    assert result.feedbacks[0].affected_components == ["U1", "C1"]


def test_interpret_pcb_finding_duck_typed():
    """A PCBFinding-like object works without an adapter."""

    class FakeFinding:
        finding_id = "PCB-PLC-003-U1/R1"
        rule_id = "PLC-003"
        category = "PLACEMENT"
        severity = "ERROR"
        status = "FAIL"
        description = "Courtyard overlap"
        component = "U1"
        subject = "U1/R1"
        evidence = ["overlap"]
        confidence = 0.9
        recommended_action = "Separate the footprints."

    result = interpret_findings([FakeFinding()])
    feedback = result.feedbacks[0]
    assert feedback.classification == ACTIONABLE
    assert "U1" in feedback.affected_components
    assert "R1" in feedback.affected_components
    assert feedback.suggested_action == "Separate the footprints."


def test_interpret_result_to_dict():
    data = interpret_findings([_visual()]).to_dict()
    assert data["schema_version"] == 1
    assert data["feedback_count"] == 1


# --- dependency groups ----------------------------------------------------

def test_dependency_groups_shared_signal_net():
    footprints = [
        {"reference": "U1", "pads": [{"net": "SPI_CLK"}, {"net": "GND"}]},
        {"reference": "R1", "pads": [{"net": "SPI_CLK"}]},
        {"reference": "C1", "pads": [{"net": "GND"}]},
    ]
    groups = dependency_groups(["U1", "R1", "C1"], footprints)
    assert "R1" in groups["U1"]
    assert groups["C1"] == ["C1"]


def test_dependency_groups_power_net_not_dependency():
    """A shared GND net alone does not group components."""
    footprints = [
        {"reference": "U1", "pads": [{"net": "GND"}]},
        {"reference": "C1", "pads": [{"net": "GND"}]},
    ]
    groups = dependency_groups(["U1", "C1"], footprints)
    assert groups["U1"] == ["U1"]


def test_dependency_groups_missing_footprint():
    groups = dependency_groups(["U9"], [])
    assert groups["U9"] == ["U9"]
