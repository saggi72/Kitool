"""M24 Phase 7 tests: reference layout comparison.

Covers the geometric comparison (deviation per component), the missing
and extra components, the status thresholds, the reference extraction
from the PCB model and the current layout from the matches.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.models import (  # noqa: E402
    FAIL,
    MATCHED,
    NOT_VERIFIED,
    PASS,
    UNMATCHED,
    WARNING,
    ComponentDetection,
    ComponentMatch,
    ReferenceLayout,
)
from phase1.vision.reference_compare import (  # noqa: E402
    FAIL_DEVIATION_MM,
    MAX_DEVIATION_MM,
    compare_layouts,
    current_from_matches,
    reference_from_model,
)


def _reference(components=None):
    if components is None:
        components = {
            "U1": {"x_mm": 10.0, "y_mm": 10.0},
            "R1": {"x_mm": 30.0, "y_mm": 10.0},
        }
    return ReferenceLayout(name="golden", components=components)


# --- comparison -----------------------------------------------------------

def test_compare_exact_pass():
    current = {
        "U1": {"x_mm": 10.0, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
    }
    result = compare_layouts(current, _reference())
    assert result.status == PASS
    assert result.matched_count == 2
    assert result.max_deviation_mm == 0.0


def test_compare_small_deviation_pass():
    current = {
        "U1": {"x_mm": 10.5, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
    }
    result = compare_layouts(current, _reference())
    assert result.status == PASS
    by_ref = {d.reference: d for d in result.deviations}
    assert by_ref["U1"].distance_mm == pytest.approx(0.5)


def test_compare_medium_deviation_warning():
    current = {
        "U1": {"x_mm": 10.0 + MAX_DEVIATION_MM + 1, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
    }
    result = compare_layouts(current, _reference())
    assert result.status == WARNING


def test_compare_large_deviation_fail():
    current = {
        "U1": {"x_mm": 10.0 + FAIL_DEVIATION_MM + 1, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
    }
    result = compare_layouts(current, _reference())
    assert result.status == FAIL


def test_compare_missing_component():
    current = {"U1": {"x_mm": 10.0, "y_mm": 10.0}}
    result = compare_layouts(current, _reference())
    assert result.missing == ["R1"]
    assert result.status == FAIL


def test_compare_extra_component():
    current = {
        "U1": {"x_mm": 10.0, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
        "X1": {"x_mm": 50.0, "y_mm": 10.0},
    }
    result = compare_layouts(current, _reference())
    assert result.extra == ["X1"]
    assert result.status == FAIL


def test_compare_deviation_recorded():
    current = {"U1": {"x_mm": 13.0, "y_mm": 14.0}}
    result = compare_layouts(current, _reference())
    deviation = result.deviations[0]
    assert deviation.reference == "U1"
    assert deviation.reference_x_mm == 10.0
    assert deviation.distance_mm == pytest.approx(5.0)


def test_compare_mean_deviation():
    current = {
        "U1": {"x_mm": 12.0, "y_mm": 10.0},  # 2 mm
        "R1": {"x_mm": 34.0, "y_mm": 10.0},  # 4 mm
    }
    result = compare_layouts(current, _reference())
    assert result.mean_deviation_mm == pytest.approx(3.0)


def test_compare_empty_current():
    result = compare_layouts({}, _reference())
    assert result.status == NOT_VERIFIED


def test_compare_empty_reference():
    result = compare_layouts({"U1": {"x_mm": 0, "y_mm": 0}}, ReferenceLayout())
    assert result.status == NOT_VERIFIED


def test_compare_custom_thresholds():
    current = {
        "U1": {"x_mm": 13.0, "y_mm": 10.0},
        "R1": {"x_mm": 30.0, "y_mm": 10.0},
    }
    result = compare_layouts(
        current, _reference(), max_deviation_mm=5.0, fail_deviation_mm=10.0
    )
    assert result.status == PASS


def test_compare_result_to_dict():
    current = {"U1": {"x_mm": 10.0, "y_mm": 10.0}}
    data = compare_layouts(current, _reference()).to_dict()
    assert data["schema_version"] == 1
    assert data["reference_name"] == "golden"
    assert data["deviations"]


# --- reference from model -------------------------------------------------

class _FakeBoard:
    width_mm = 100.0
    height_mm = 50.0


class _FakeModel:
    def __init__(self, footprints, board=None):
        self.footprints = footprints
        self.board = board


def test_reference_from_model():
    model = _FakeModel(
        [
            {"reference": "U1", "x_mm": 10.0, "y_mm": 20.0},
            {"reference": "R1", "x_mm": 30.0, "y_mm": 20.0},
        ],
        board=_FakeBoard(),
    )
    reference = reference_from_model(model, name="demo")
    assert reference.name == "demo"
    assert len(reference.components) == 2
    assert reference.components["U1"]["x_mm"] == 10.0
    assert reference.board_width_mm == 100.0
    assert reference.status == "SUGGESTED"


def test_reference_from_model_skip_missing():
    model = _FakeModel([
        {"reference": "", "x_mm": 10.0, "y_mm": 20.0},
        {"reference": "U1"},
        {"reference": "C1", "x_mm": 30.0, "y_mm": 20.0},
    ])
    reference = reference_from_model(model)
    assert len(reference.components) == 1


def test_reference_from_model_empty():
    reference = reference_from_model(_FakeModel([]))
    assert reference.status == NOT_VERIFIED


# --- current from matches -------------------------------------------------

def test_current_from_matches():
    detections = [
        ComponentDetection(
            detection_id="D1", x_mm=100, y_mm=100,
            width_mm=50, height_mm=30,
        ),
    ]
    matches = type("M", (), {"matches": [
        ComponentMatch(detection_id="D1", reference="U1", status=MATCHED),
    ]})()
    current = current_from_matches(matches, detections)
    assert current["U1"]["x_mm"] == 125.0
    assert current["U1"]["y_mm"] == 115.0


def test_current_from_matches_skip_unmatched():
    detections = [
        ComponentDetection(
            detection_id="D1", x_mm=100, y_mm=100,
            width_mm=50, height_mm=30,
        ),
    ]
    matches = type("M", (), {"matches": [
        ComponentMatch(detection_id="D1", reference="", status=UNMATCHED),
    ]})()
    assert current_from_matches(matches, detections) == {}


def test_current_from_matches_skip_missing_detection():
    matches = type("M", (), {"matches": [
        ComponentMatch(detection_id="D9", reference="U1", status=MATCHED),
    ]})()
    assert current_from_matches(matches, []) == {}


# --- limits ---------------------------------------------------------------

def test_limits_are_sane():
    assert 0 < MAX_DEVIATION_MM < FAIL_DEVIATION_MM
