"""M25 Phase 3-4 tests: candidate generation and constraint validation."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.candidate_generator import (  # noqa: E402
    GenerationConfig,
    deduplicate_candidates,
    generate_candidates,
    generate_group_candidates,
    generate_local_candidates,
    generate_region_candidates,
    generate_rotation_candidates,
)
from phase1.pcb.placement_feedback.constraint_validator import (  # noqa: E402
    ValidationConfig,
    validate_candidate,
    validate_candidates,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    ACTIONABLE,
    CANDIDATE_REJECTED,
    CANDIDATE_VALID,
    INFORMATIONAL,
    KIND_GROUP_TRANSLATION,
    KIND_LOCAL_TRANSLATION,
    KIND_REGION_ASSIGNMENT,
    KIND_ROTATION,
    PlacementCandidate,
    PlacementFeedback,
)


def _feedback(components=None, category="functional_region",
              classification=ACTIONABLE, confidence=0.7):
    return PlacementFeedback(
        feedback_id="FB-1", classification=classification,
        affected_components=components or ["U1"],
        failure_category=category, confidence=confidence,
    )


def _fp(reference="U1", x=10.0, y=10.0, rotation=0.0, locked=False,
        w=5.0, h=5.0):
    return {
        "reference": reference, "x_mm": x, "y_mm": y,
        "rotation": rotation, "locked": locked,
        "courtyard_local_w_mm": w, "courtyard_local_h_mm": h,
    }


BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 100.0}


# --- local generation -----------------------------------------------------

def test_local_candidates_generated():
    result = generate_local_candidates(
        _feedback(), [_fp()], GenerationConfig(max_candidates_per_component=4)
    )
    assert len(result) == 4
    assert all(c.kind == KIND_LOCAL_TRANSLATION for c in result)


def test_local_candidates_bounded_radius():
    config = GenerationConfig(max_search_radius_mm=4.0, step_mm=2.0,
                              max_candidates_per_component=100)
    result = generate_local_candidates(_feedback(), [_fp()], config)
    assert all(c.delta_mm <= 4.0 * 2 ** 0.5 for c in result)


def test_local_candidates_skip_locked():
    result = generate_local_candidates(
        _feedback(), [_fp(locked=True)], GenerationConfig()
    )
    assert result == []


def test_local_candidates_skip_missing():
    result = generate_local_candidates(
        _feedback(components=["U9"]), [_fp()], GenerationConfig()
    )
    assert result == []


def test_local_candidates_keep_rotation():
    result = generate_local_candidates(
        _feedback(), [_fp(rotation=90.0)],
        GenerationConfig(max_candidates_per_component=2),
    )
    assert all(c.candidate_rotation == 90.0 for c in result)


# --- group generation -----------------------------------------------------

def test_group_candidates_generated():
    footprints = [_fp("U1"), _fp("C1", x=15.0)]
    result = generate_group_candidates(
        _feedback(components=["U1", "C1"]), footprints, ["U1", "C1"],
        GenerationConfig(max_candidates_per_group=3),
    )
    assert len(result) == 3
    assert all(c.kind == KIND_GROUP_TRANSLATION for c in result)
    assert all(set(c.affected_components) == {"U1", "C1"} for c in result)


def test_group_candidates_skip_locked_member():
    footprints = [_fp("U1"), _fp("C1", locked=True)]
    result = generate_group_candidates(
        _feedback(components=["U1", "C1"]), footprints, ["U1", "C1"],
        GenerationConfig(),
    )
    assert result == []


# --- rotation generation --------------------------------------------------

def test_rotation_candidates_generated():
    result = generate_rotation_candidates(
        _feedback(), [_fp()],
        GenerationConfig(max_rotation_alternatives=3),
    )
    assert len(result) == 3
    rotations = [c.candidate_rotation for c in result]
    assert rotations == [90.0, 180.0, 270.0]


def test_rotation_candidates_wrap():
    result = generate_rotation_candidates(
        _feedback(), [_fp(rotation=270.0)],
        GenerationConfig(max_rotation_alternatives=2),
    )
    assert result[0].candidate_rotation == 0.0


# --- region generation ----------------------------------------------------

def test_region_candidates_towards_centre():
    result = generate_region_candidates(
        _feedback(), [_fp(x=0.0, y=0.0)], (10.0, 0.0),
        GenerationConfig(max_candidates_per_component=5, step_mm=2.0),
    )
    assert result
    assert all(c.kind == KIND_REGION_ASSIGNMENT for c in result)
    # The last candidate sits at the region centre.
    assert result[-1].candidate_x_mm == pytest.approx(10.0)


def test_region_candidates_same_point():
    result = generate_region_candidates(
        _feedback(), [_fp(x=10.0, y=10.0)], (10.0, 10.0), GenerationConfig()
    )
    assert result == []


# --- dispatcher -----------------------------------------------------------

def test_generate_candidates_skips_non_actionable():
    feedback = _feedback(classification=INFORMATIONAL)
    result = generate_candidates([feedback], [_fp()])
    assert result.candidates == []
    assert result.status == "NOT_VERIFIED"


def test_generate_candidates_region_category():
    feedback = _feedback(category="functional_region")
    feedback.target_region = "POWER"
    result = generate_candidates(
        [feedback], [_fp(x=0.0, y=0.0)],
        GenerationConfig(max_candidates_per_component=3),
        region_centres={"POWER": (10.0, 0.0)},
    )
    assert result.candidates
    assert result.candidates[0].kind == KIND_REGION_ASSIGNMENT


def test_generate_candidates_default_kind():
    feedback = _feedback(category="PLACEMENT")
    result = generate_candidates(
        [feedback], [_fp()], GenerationConfig(max_candidates_per_component=2)
    )
    kinds = {c.kind for c in result.candidates}
    assert KIND_LOCAL_TRANSLATION in kinds
    assert KIND_ROTATION in kinds


def test_generate_candidates_respects_total_limit():
    config = GenerationConfig(max_total_candidates=5)
    result = generate_candidates([_feedback()], [_fp()], config)
    assert len(result.candidates) <= 5


def test_generate_candidates_no_components():
    feedback = PlacementFeedback(
        feedback_id="FB-1", classification=ACTIONABLE,
        affected_components=[], failure_category="functional_region",
    )
    result = generate_candidates([feedback], [_fp()])
    assert result.skipped_components


# --- deduplication --------------------------------------------------------

def test_deduplicate_identical():
    candidates = [
        PlacementCandidate(
            candidate_id="C1", component_reference="U1",
            candidate_x_mm=10.0, candidate_y_mm=10.0,
        ),
        PlacementCandidate(
            candidate_id="C2", component_reference="U1",
            candidate_x_mm=10.0, candidate_y_mm=10.0,
        ),
    ]
    assert len(deduplicate_candidates(candidates)) == 1


def test_deduplicate_keeps_distinct():
    candidates = [
        PlacementCandidate(
            candidate_id="C1", component_reference="U1",
            candidate_x_mm=10.0, candidate_y_mm=10.0,
        ),
        PlacementCandidate(
            candidate_id="C2", component_reference="U1",
            candidate_x_mm=12.0, candidate_y_mm=10.0,
        ),
    ]
    assert len(deduplicate_candidates(candidates)) == 2


# --- validation -----------------------------------------------------------

def _candidate(ref="U1", x=12.0, y=10.0, rotation=0.0):
    return PlacementCandidate(
        candidate_id="C1", component_reference=ref,
        original_x_mm=10.0, original_y_mm=10.0,
        candidate_x_mm=x, candidate_y_mm=y,
        candidate_rotation=rotation,
    )


def test_validate_valid_candidate():
    validation = validate_candidate(_candidate(), [_fp()], BOARD)
    assert validation.valid
    assert validation.status == CANDIDATE_VALID


def test_validate_unknown_component():
    validation = validate_candidate(_candidate(ref="U9"), [_fp()], BOARD)
    assert not validation.valid
    assert validation.violations[0]["kind"] == "UNKNOWN_COMPONENT"


def test_validate_locked_component():
    validation = validate_candidate(_candidate(), [_fp(locked=True)], BOARD)
    assert not validation.valid
    assert validation.violations[0]["kind"] == "LOCKED"


def test_validate_collision():
    footprints = [_fp("U1"), _fp("U2", x=12.0)]
    validation = validate_candidate(_candidate(x=12.0), footprints, BOARD)
    assert not validation.valid
    assert any(v["kind"] == "COLLISION" for v in validation.violations)


def test_validate_outside_board():
    validation = validate_candidate(_candidate(x=200.0), [_fp()], BOARD)
    assert not validation.valid
    assert any(v["kind"] == "BOARD_BOUNDARY" for v in validation.violations)


def test_validate_move_too_large():
    validation = validate_candidate(
        _candidate(x=90.0), [_fp()], BOARD,
        ValidationConfig(max_move_mm=10.0),
    )
    assert any(v["kind"] == "MOVE_TOO_LARGE" for v in validation.violations)


def test_validate_no_geometry_warns():
    fp = {"reference": "U1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 0.0}
    validation = validate_candidate(_candidate(), [fp], BOARD)
    assert validation.valid
    assert validation.warnings


def test_validate_set_stamps_status():
    candidates = [_candidate(), _candidate(x=200.0)]
    result = validate_candidates(candidates, [_fp()], BOARD)
    assert result.valid_count == 1
    assert result.rejected_count == 1
    assert candidates[0].status == CANDIDATE_VALID
    assert candidates[1].status == CANDIDATE_REJECTED
    assert candidates[1].rejection_reason


def test_validate_empty_set():
    result = validate_candidates([], [_fp()], BOARD)
    assert result.status == "NOT_VERIFIED"


def test_validate_result_to_dict():
    result = validate_candidates([_candidate()], [_fp()], BOARD)
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["valid_count"] == 1
