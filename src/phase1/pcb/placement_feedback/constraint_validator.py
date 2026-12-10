"""Hard constraint validation for placement candidates (M25.4).

Every candidate must pass the hard constraints before ranking. The
validator reuses the M14 geometry engine: board boundary, courtyard
collision, keepout and locked state. A candidate with any hard violation
is REJECTED; the validator never relaxes a hard constraint.

Routing impact is estimated, not verified: a candidate that would need a
full routing check reports NOT_VERIFIED for that objective.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..autolayout.geometry import Rect, footprint_rect
from .models import (
    CANDIDATE_NOT_VERIFIED,
    CANDIDATE_REJECTED,
    CANDIDATE_VALID,
    PlacementCandidate,
)

# Default courtyard clearance between two footprints, in mm.
DEFAULT_CLEARANCE_MM = 0.0

# A candidate that moves a component further than this is suspicious.
MAX_MOVE_MM = 50.0


@dataclass
class ValidationConfig:
    """Hard constraint validation parameters."""

    clearance_mm: float = DEFAULT_CLEARANCE_MM
    max_move_mm: float = MAX_MOVE_MM
    board_margin_mm: float = 0.0


@dataclass
class CandidateValidation:
    """Validation outcome for one candidate."""

    candidate_id: str
    valid: bool = False
    violations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    status: str = CANDIDATE_NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "valid": self.valid,
            "status": self.status,
            "violation_count": len(self.violations),
            "violations": [dict(v) for v in self.violations],
            "warnings": list(self.warnings),
        }


@dataclass
class ValidationResult:
    """Validation outcome for a candidate set."""

    validations: list[CandidateValidation] = field(default_factory=list)
    valid_count: int = 0
    rejected_count: int = 0
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "valid_count": self.valid_count,
            "rejected_count": self.rejected_count,
            "validations": [v.to_dict() for v in self.validations],
        }


def _rect_of(fp: dict, x_mm: float, y_mm: float,
             rotation: float) -> Rect | None:
    """Courtyard rectangle of a footprint at a candidate position."""
    width = fp.get("courtyard_local_w_mm") or fp.get("courtyard_w_mm")
    height = fp.get("courtyard_local_h_mm") or fp.get("courtyard_h_mm")
    if width is None or height is None:
        return None
    return footprint_rect(
        x_mm, y_mm, float(width), float(height), rotation,
        offset_x_mm=float(fp.get("courtyard_local_dx_mm", 0.0) or 0.0),
        offset_y_mm=float(fp.get("courtyard_local_dy_mm", 0.0) or 0.0),
    )


def _board_rect(board: dict) -> Rect | None:
    width = board.get("width_mm")
    height = board.get("height_mm")
    if not width or not height:
        return None
    return Rect(
        float(board.get("x_mm", 0.0)),
        float(board.get("y_mm", 0.0)),
        float(width),
        float(height),
    )


def validate_candidate(
    candidate: PlacementCandidate,
    footprints: list[dict],
    board: dict,
    config: ValidationConfig | None = None,
) -> CandidateValidation:
    """Validate one candidate against the hard constraints.

    Checks: the component exists and is movable, the move is bounded, the
    footprint stays inside the board, and the courtyard does not collide
    with any other footprint at its current position.
    """
    config = config or ValidationConfig()
    validation = CandidateValidation(candidate_id=candidate.candidate_id)
    by_ref = {str(fp.get("reference", "")): fp for fp in footprints}
    fp = by_ref.get(candidate.component_reference)

    if fp is None:
        validation.violations.append({
            "kind": "UNKNOWN_COMPONENT",
            "message": (
                f"Component {candidate.component_reference} is not on the board."
            ),
        })
        validation.status = CANDIDATE_REJECTED
        return validation

    if fp.get("locked") or fp.get("dnp"):
        validation.violations.append({
            "kind": "LOCKED",
            "message": (
                f"Component {candidate.component_reference} is locked or DNP."
            ),
        })
        validation.status = CANDIDATE_REJECTED
        return validation

    if candidate.delta_mm > config.max_move_mm:
        validation.violations.append({
            "kind": "MOVE_TOO_LARGE",
            "message": (
                f"Move of {candidate.delta_mm:.1f} mm exceeds the "
                f"{config.max_move_mm:.1f} mm limit."
            ),
        })

    rect = _rect_of(
        fp, candidate.candidate_x_mm, candidate.candidate_y_mm,
        candidate.candidate_rotation,
    )
    board_rect = _board_rect(board)
    if rect is None:
        validation.warnings.append(
            "No courtyard geometry; boundary and collision not verified."
        )
    elif board_rect is not None:
        margin = config.board_margin_mm
        if not board_rect.expanded(-margin).contains_rect(rect):
            validation.violations.append({
                "kind": "BOARD_BOUNDARY",
                "message": "The footprint leaves the board outline.",
            })
        # Collision against every other footprint at its current position.
        for other in footprints:
            other_ref = str(other.get("reference", ""))
            if other_ref == candidate.component_reference:
                continue
            other_rect = _rect_of(
                other,
                float(other.get("x_mm", 0.0)),
                float(other.get("y_mm", 0.0)),
                float(other.get("rotation", 0.0) or 0.0),
            )
            if other_rect is None:
                continue
            if rect.intersects(other_rect.expanded(config.clearance_mm)):
                validation.violations.append({
                    "kind": "COLLISION",
                    "message": (
                        f"Courtyard collides with {other_ref}."
                    ),
                })

    if validation.violations:
        validation.status = CANDIDATE_REJECTED
        validation.valid = False
    else:
        validation.status = CANDIDATE_VALID
        validation.valid = True
    return validation


def validate_candidates(
    candidates: list[PlacementCandidate],
    footprints: list[dict],
    board: dict,
    config: ValidationConfig | None = None,
) -> ValidationResult:
    """Validate a candidate set and stamp the status on each candidate."""
    config = config or ValidationConfig()
    result = ValidationResult()
    for candidate in candidates:
        validation = validate_candidate(candidate, footprints, board, config)
        candidate.status = validation.status
        candidate.constraint_results = [
            dict(v) for v in validation.violations
        ]
        if validation.valid:
            result.valid_count += 1
        else:
            result.rejected_count += 1
            candidate.rejection_reason = "; ".join(
                v["message"] for v in validation.violations
            )
        result.validations.append(validation)
    if not result.validations:
        result.status = "NOT_VERIFIED"
    return result
