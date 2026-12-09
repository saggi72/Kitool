"""M24 Phase 4 tests: component recognition and KiCad correlation.

Covers the matching limits (position, size, rotation), the statuses
(MATCHED, AMBIGUOUS, UNMATCHED), the duplicate reference conflict, the
confidence and the candidate extraction from the PCB model.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.component_match import (  # noqa: E402
    AMBIGUITY_MARGIN,
    MAX_POSITION_ERROR_MM,
    MAX_ROTATION_ERROR_DEG,
    MAX_SIZE_ERROR,
    FootprintCandidate,
    candidates_from_model,
    match_components,
)
from phase1.vision.models import (  # noqa: E402
    AMBIGUOUS,
    MATCHED,
    NOT_VERIFIED,
    UNMATCHED,
    ComponentDetection,
    CoordinateTransform,
)


def _detection(det_id="D1", x=100, y=100, w=50, h=30, rot=0.0):
    return ComponentDetection(
        detection_id=det_id, x_mm=x, y_mm=y,
        width_mm=w, height_mm=h, rotation_deg=rot,
    )


def _candidate(ref="U1", x=125, y=115, w=50, h=30, rot=0.0):
    return FootprintCandidate(
        reference=ref, footprint=f"Package:{ref}",
        x_mm=x, y_mm=y, width_mm=w, height_mm=h, rotation_deg=rot,
    )


# --- matching -------------------------------------------------------------

def test_match_exact():
    result = match_components([_detection()], [_candidate()])
    assert result.status == "COMPLETED"
    assert result.matched_count == 1
    assert result.matches[0].reference == "U1"
    assert result.matches[0].status == MATCHED


def test_match_position_error():
    """A detection 2 mm from the footprint still matches."""
    result = match_components(
        [_detection(x=100, y=100)], [_candidate(x=127, y=115)]
    )
    assert result.matches[0].status == MATCHED
    assert result.matches[0].position_error_mm == pytest.approx(2.0)


def test_match_position_too_far():
    """A detection beyond the position limit is UNMATCHED."""
    result = match_components(
        [_detection(x=100, y=100)], [_candidate(x=140, y=115)]
    )
    assert result.matches[0].status == UNMATCHED
    assert result.unmatched_count == 1


def test_match_size_too_different():
    """A detection twice the footprint size is UNMATCHED."""
    result = match_components(
        [_detection(w=100, h=60)], [_candidate(w=50, h=30)]
    )
    assert result.matches[0].status == UNMATCHED


def test_match_rotation_too_different():
    result = match_components(
        [_detection(rot=90)], [_candidate(rot=0)]
    )
    assert result.matches[0].status == UNMATCHED


def test_match_rotation_within_limit():
    result = match_components(
        [_detection(rot=20)], [_candidate(rot=0)]
    )
    assert result.matches[0].status == MATCHED


def test_match_rotation_wraps():
    """A rotation of 350 vs 10 is a 20 degree difference, not 340."""
    result = match_components(
        [_detection(rot=350)], [_candidate(rot=10)]
    )
    assert result.matches[0].status == MATCHED


def test_match_ambiguous_two_candidates():
    """Two candidates at the same place make the match AMBIGUOUS."""
    result = match_components(
        [_detection()],
        [_candidate(ref="U1"), _candidate(ref="U2")],
    )
    assert result.matches[0].status == AMBIGUOUS
    assert result.ambiguous_count == 1


def test_match_duplicate_reference():
    """Two detections on one footprint: the second is AMBIGUOUS."""
    result = match_components(
        [_detection("D1"), _detection("D2", x=101)],
        [_candidate()],
    )
    statuses = [m.status for m in result.matches]
    assert MATCHED in statuses
    assert AMBIGUOUS in statuses


def test_match_no_candidates():
    result = match_components([_detection()], [])
    assert result.status == NOT_VERIFIED


def test_match_no_detections():
    result = match_components([], [_candidate()])
    assert result.status == NOT_VERIFIED


def test_match_multiple_detections():
    detections = [
        _detection("D1", x=100, y=100),
        _detection("D2", x=300, y=100),
    ]
    candidates = [
        _candidate("U1", x=125, y=115),
        _candidate("R1", x=325, y=115),
    ]
    result = match_components(detections, candidates)
    assert result.matched_count == 2
    refs = {m.reference for m in result.matches}
    assert refs == {"U1", "R1"}


def test_match_with_transform():
    """The transform maps the detection centre to PCB millimetres."""
    transform = CoordinateTransform(scale_x=0.1, scale_y=0.1)
    # Detection at (1000, 1000) px, size 500x300 px -> PCB (100, 100) mm,
    # size 50x30 mm. The candidate sits at (125, 115) mm.
    detection = _detection(x=1000, y=1000, w=500, h=300)
    candidate = _candidate(x=125, y=115, w=50, h=30)
    result = match_components([detection], [candidate], transform)
    assert result.matches[0].status == MATCHED


def test_match_confidence_drops_with_error():
    close = match_components([_detection()], [_candidate(x=125, y=115)])
    far = match_components([_detection()], [_candidate(x=127, y=115)])
    assert far.matches[0].confidence < close.matches[0].confidence


def test_match_result_to_dict():
    result = match_components([_detection()], [_candidate()])
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["matched_count"] == 1
    assert data["matches"]


def test_match_evidence_present():
    result = match_components([_detection()], [_candidate()])
    assert result.matches[0].evidence
    assert any("position" in e for e in result.matches[0].evidence)


# --- candidates from model ------------------------------------------------

class _FakeModel:
    def __init__(self, footprints):
        self.footprints = footprints


def test_candidates_from_model():
    model = _FakeModel([
        {"reference": "U1", "footprint": "Package:DIP-8",
         "x_mm": 10.0, "y_mm": 20.0,
         "courtyard_w_mm": 10.0, "courtyard_h_mm": 8.0},
        {"reference": "R1", "footprint": "Resistor:R_0603",
         "x_mm": 30.0, "y_mm": 20.0,
         "courtyard_w_mm": 2.0, "courtyard_h_mm": 1.0},
    ])
    candidates = candidates_from_model(model)
    assert len(candidates) == 2
    assert candidates[0].reference == "U1"
    assert candidates[0].width_mm == 10.0


def test_candidates_skip_missing_reference():
    model = _FakeModel([
        {"reference": "", "x_mm": 10.0, "y_mm": 20.0},
        {"reference": "U1", "x_mm": 10.0, "y_mm": 20.0},
    ])
    candidates = candidates_from_model(model)
    assert len(candidates) == 1


def test_candidates_skip_missing_position():
    model = _FakeModel([
        {"reference": "U1"},
        {"reference": "R1", "x_mm": 10.0, "y_mm": 20.0},
    ])
    candidates = candidates_from_model(model)
    assert len(candidates) == 1


def test_candidate_to_dict():
    data = _candidate().to_dict()
    assert data["reference"] == "U1"
    assert data["width_mm"] == 50.0


# --- limits ---------------------------------------------------------------

def test_limits_are_sane():
    assert MAX_POSITION_ERROR_MM > 0
    assert 0 < MAX_SIZE_ERROR < 1
    assert MAX_ROTATION_ERROR_DEG > 0
    assert 0 < AMBIGUITY_MARGIN < 1
