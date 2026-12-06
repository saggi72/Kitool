"""Hard and soft constraint engine (M14.7).

Hard constraints decide validity: a candidate with any hard violation is
INVALID. Soft constraints are weighted costs. A soft constraint is never
promoted to hard without user approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .geometry import (
    DEFAULT_CLEARANCE_MM,
    CLEAR_COURTYARD,
    GeometryResult,
    Rect,
    check_geometry,
)

# Constraint types.
HARD = "HARD"
SOFT = "SOFT"

# Hard kinds.
HC_BOARD_BOUNDARY = "BOARD_BOUNDARY"
HC_KEEPOUT = "KEEPOUT"
HC_OVERLAP = "OVERLAP"
HC_LOCKED = "LOCKED"
HC_FIXED_POSITION = "FIXED_POSITION"
HC_ALLOWED_SIDE = "ALLOWED_SIDE"
HC_ALLOWED_ROTATION = "ALLOWED_ROTATION"
HC_CONNECTOR_MATING = "CONNECTOR_MATING"
HC_MOUNTING_CLEARANCE = "MOUNTING_CLEARANCE"
HC_USER_RESTRICTION = "USER_RESTRICTION"

# Soft kinds.
SC_PROXIMITY = "PROXIMITY"
SC_GROUP_DISPERSION = "GROUP_DISPERSION"
SC_CONNECTIVITY = "CONNECTIVITY"
SC_ZONE_COMPLIANCE = "ZONE_COMPLIANCE"
SC_ANALOG_SEPARATION = "ANALOG_SEPARATION"
SC_THERMAL = "THERMAL"
SC_DENSITY = "DENSITY"
SC_ORIENTATION = "ORIENTATION"

# Evaluation results.
SATISFIED = "SATISFIED"
VIOLATED = "VIOLATED"
NOT_EVALUATED = "NOT_EVALUATED"
NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class ConstraintResult:
    constraint_id: str
    constraint_type: str
    kind: str
    result: str = NOT_EVALUATED
    subject: str = ""
    message: str = ""
    penalty: float = 0.0

    def to_dict(self) -> dict:
        return {
            "constraint_id": self.constraint_id,
            "constraint_type": self.constraint_type,
            "kind": self.kind,
            "result": self.result,
            "subject": self.subject,
            "message": self.message,
            "penalty": round(self.penalty, 4),
        }


@dataclass
class ConstraintEvaluation:
    hard_results: list[ConstraintResult] = field(default_factory=list)
    soft_results: list[ConstraintResult] = field(default_factory=list)
    geometry: GeometryResult = field(default_factory=GeometryResult)

    @property
    def hard_violations(self) -> int:
        return sum(1 for r in self.hard_results if r.result == VIOLATED)

    @property
    def valid(self) -> bool:
        return self.hard_violations == 0 and self.geometry.clean

    def soft_penalty(self, kind: str) -> float:
        return sum(r.penalty for r in self.soft_results if r.kind == kind)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "valid": self.valid,
            "hard_violations": self.hard_violations,
            "hard_results": [r.to_dict() for r in self.hard_results],
            "soft_results": [r.to_dict() for r in self.soft_results],
            "geometry": self.geometry.to_dict(),
        }


def evaluate_hard_constraints(
    placements: dict[str, Rect],
    components: dict,
    board: Rect | None,
    keepouts: list[Rect] | None = None,
    clearance_mm: float = DEFAULT_CLEARANCE_MM[CLEAR_COURTYARD],
) -> ConstraintEvaluation:
    """Evaluate every hard constraint for one candidate."""
    evaluation = ConstraintEvaluation()

    # Geometry: boundary, keepout, overlap.
    evaluation.geometry = check_geometry(
        placements, board, keepouts, clearance_mm
    )

    for reference in evaluation.geometry.out_of_board:
        evaluation.hard_results.append(ConstraintResult(
            constraint_id=f"HC-BOUNDARY-{reference}",
            constraint_type=HARD,
            kind=HC_BOARD_BOUNDARY,
            result=VIOLATED,
            subject=reference,
            message="Footprint lies outside the board outline.",
        ))

    for reference in evaluation.geometry.keepout_hits:
        evaluation.hard_results.append(ConstraintResult(
            constraint_id=f"HC-KEEPOUT-{reference}",
            constraint_type=HARD,
            kind=HC_KEEPOUT,
            result=VIOLATED,
            subject=reference,
            message="Footprint intersects a keepout region.",
        ))

    for collision in evaluation.geometry.collisions:
        evaluation.hard_results.append(ConstraintResult(
            constraint_id=(
                f"HC-OVERLAP-{collision.reference_a}-{collision.reference_b}"
            ),
            constraint_type=HARD,
            kind=HC_OVERLAP,
            result=VIOLATED,
            subject=f"{collision.reference_a}/{collision.reference_b}",
            message=(
                f"Courtyard distance {collision.distance_mm:.2f} mm is below "
                f"the required {collision.required_mm:.2f} mm."
            ),
        ))

    # Per-component constraints.
    for reference, component in components.items():
        if reference not in placements:
            continue
        if component.locked or component.fixed:
            evaluation.hard_results.append(ConstraintResult(
                constraint_id=f"HC-LOCKED-{reference}",
                constraint_type=HARD,
                kind=HC_LOCKED if component.locked else HC_FIXED_POSITION,
                result=SATISFIED,
                subject=reference,
                message="Locked or fixed component kept in place.",
            ))
        if component.allowed_sides and component.side not in component.allowed_sides:
            evaluation.hard_results.append(ConstraintResult(
                constraint_id=f"HC-SIDE-{reference}",
                constraint_type=HARD,
                kind=HC_ALLOWED_SIDE,
                result=VIOLATED,
                subject=reference,
                message=f"Side {component.side} is not allowed.",
            ))
        if component.allowed_rotations:
            allowed = {round(r % 360.0, 3) for r in component.allowed_rotations}
            if round(component.rotation % 360.0, 3) not in allowed:
                evaluation.hard_results.append(ConstraintResult(
                    constraint_id=f"HC-ROT-{reference}",
                    constraint_type=HARD,
                    kind=HC_ALLOWED_ROTATION,
                    result=VIOLATED,
                    subject=reference,
                    message=f"Rotation {component.rotation} is not allowed.",
                ))

    return evaluation


def evaluate_soft_constraints(
    placements: dict[str, Rect],
    components: dict,
    groups,
    zone_allocation=None,
) -> list[ConstraintResult]:
    """Evaluate soft constraints and return their penalties."""
    results: list[ConstraintResult] = []

    # Group dispersion: distance between group members and their centroid.
    for group in groups:
        points = [
            placements[ref].center for ref in group.members if ref in placements
        ]
        if len(points) < 2:
            continue
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        spread = sum(
            ((p[0] - cx) ** 2 + (p[1] - cy) ** 2) ** 0.5 for p in points
        ) / len(points)
        results.append(ConstraintResult(
            constraint_id=f"SC-GROUP-{group.group_id}",
            constraint_type=SOFT,
            kind=SC_GROUP_DISPERSION,
            result=SATISFIED if spread <= 15.0 else VIOLATED,
            subject=group.group_id,
            message=f"Mean member distance from centroid {spread:.2f} mm.",
            penalty=spread,
        ))

    # Zone compliance: component centre inside its group zone.
    if zone_allocation is not None:
        for group in groups:
            zone = zone_allocation.zone_for_group(group.group_id)
            if zone is None:
                continue
            for ref in group.members:
                rect = placements.get(ref)
                if rect is None:
                    continue
                cx, cy = rect.center
                inside = zone.contains(cx, cy)
                results.append(ConstraintResult(
                    constraint_id=f"SC-ZONE-{ref}",
                    constraint_type=SOFT,
                    kind=SC_ZONE_COMPLIANCE,
                    result=SATISFIED if inside else VIOLATED,
                    subject=ref,
                    message=(
                        f"Component centre {'inside' if inside else 'outside'} "
                        f"zone {zone.zone_id}."
                    ),
                    penalty=0.0 if inside else 10.0,
                ))

    return results
