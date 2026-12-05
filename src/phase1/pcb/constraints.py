"""Placement constraint engine (M12.6).

Hard constraints are mandatory; soft constraints are optimisation goals. A soft
constraint is never promoted to hard without user approval.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Constraint types.
HARD = "HARD"
SOFT = "SOFT"

# Hard constraint kinds.
HC_BOARD_BOUNDARY = "BOARD_BOUNDARY"
HC_KEEPOUT = "KEEPOUT"
HC_OVERLAP = "OVERLAP"
HC_LOCKED = "LOCKED"
HC_FIXED_POSITION = "FIXED_POSITION"
HC_ALLOWED_SIDE = "ALLOWED_SIDE"
HC_ALLOWED_ORIENTATION = "ALLOWED_ORIENTATION"
HC_MOUNTING_CLEARANCE = "MOUNTING_CLEARANCE"
HC_CONNECTOR_MECHANICAL = "CONNECTOR_MECHANICAL"
HC_USER_RESTRICTION = "USER_RESTRICTION"

# Soft constraint kinds.
SC_PROXIMITY = "PROXIMITY"
SC_CONNECTOR_PROXIMITY = "CONNECTOR_PROXIMITY"
SC_FUNCTIONAL_GROUPING = "FUNCTIONAL_GROUPING"
SC_POWER_PATH = "POWER_PATH"
SC_SIGNAL_PATH = "SIGNAL_PATH"
SC_ANALOG_SEPARATION = "ANALOG_SEPARATION"
SC_ZONE_CROSSING = "ZONE_CROSSING"
SC_ROUTING_FAVOR = "ROUTING_FAVOR"
SC_THERMAL = "THERMAL"
SC_DENSITY = "DENSITY"

# Validation results.
SATISFIED = "SATISFIED"
VIOLATED = "VIOLATED"
NOT_EVALUATED = "NOT_EVALUATED"
NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class PlacementConstraint:
    constraint_id: str
    constraint_type: str
    kind: str
    priority: int = 5
    source: str = ""
    components: list[str] = field(default_factory=list)
    zones: list[str] = field(default_factory=list)
    parameters: dict = field(default_factory=dict)
    evaluation: str = ""
    validation_result: str = NOT_EVALUATED
    explanation: str = ""
    user_approved: bool = False

    def to_dict(self) -> dict:
        return {
            "constraint_id": self.constraint_id,
            "constraint_type": self.constraint_type,
            "kind": self.kind,
            "priority": self.priority,
            "source": self.source,
            "components": sorted(self.components),
            "zones": sorted(self.zones),
            "parameters": dict(self.parameters),
            "evaluation": self.evaluation,
            "validation_result": self.validation_result,
            "explanation": self.explanation,
            "user_approved": self.user_approved,
        }


class ConstraintCollector:
    """Collects constraints and assigns unique IDs."""

    def __init__(self) -> None:
        self._constraints: list[PlacementConstraint] = []
        self._ids: set[str] = set()

    def add(self, constraint_id: str, **kwargs) -> PlacementConstraint:
        unique = constraint_id
        counter = 2
        while unique in self._ids:
            unique = f"{constraint_id}-{counter}"
            counter += 1
        self._ids.add(unique)
        constraint = PlacementConstraint(constraint_id=unique, **kwargs)
        self._constraints.append(constraint)
        return constraint

    def all(self) -> list[PlacementConstraint]:
        return list(self._constraints)

    def hard(self) -> list[PlacementConstraint]:
        return [c for c in self._constraints if c.constraint_type == HARD]

    def soft(self) -> list[PlacementConstraint]:
        return [c for c in self._constraints if c.constraint_type == SOFT]

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "constraint_count": len(self._constraints),
            "hard_count": len(self.hard()),
            "soft_count": len(self.soft()),
            "constraints": [c.to_dict() for c in self._constraints],
        }


def build_constraints(pcb_components, board, groups, zones) -> list[PlacementConstraint]:
    """Build hard and soft placement constraints."""
    collector = ConstraintCollector()

    # --- Hard constraints ------------------------------------------------
    for comp in pcb_components:
        if comp.locked:
            collector.add(
                f"HC-LOCKED-{comp.reference}",
                constraint_type=HARD,
                kind=HC_LOCKED,
                priority=1,
                source="pcb",
                components=[comp.reference],
                parameters={"x_mm": comp.x_mm, "y_mm": comp.y_mm},
                explanation="Footprint is locked in the PCB.",
                validation_result=SATISFIED,
            )
        if comp.fixed:
            collector.add(
                f"HC-FIXED-{comp.reference}",
                constraint_type=HARD,
                kind=HC_FIXED_POSITION,
                priority=1,
                source="user",
                components=[comp.reference],
                parameters={"x_mm": comp.x_mm, "y_mm": comp.y_mm},
                explanation="Position is fixed.",
                validation_result=SATISFIED,
            )
        if comp.placed and board.outline_available:
            inside = (
                board.origin_x_mm <= (comp.x_mm or 0) <= board.origin_x_mm + board.width_mm
                and board.origin_y_mm <= (comp.y_mm or 0) <= board.origin_y_mm + board.height_mm
            )
            collector.add(
                f"HC-BOUNDARY-{comp.reference}",
                constraint_type=HARD,
                kind=HC_BOARD_BOUNDARY,
                priority=1,
                source="board",
                components=[comp.reference],
                parameters={
                    "x_mm": comp.x_mm, "y_mm": comp.y_mm,
                    "board_width_mm": board.width_mm,
                    "board_height_mm": board.height_mm,
                },
                explanation="Footprint must stay inside the board outline.",
                validation_result=SATISFIED if inside else VIOLATED,
            )

    # --- Soft constraints ------------------------------------------------
    for group in groups:
        if group.required_adjacency:
            collector.add(
                f"SC-ADJ-{group.group_id}",
                constraint_type=SOFT,
                kind=SC_PROXIMITY,
                priority=group.placement_priority,
                source=group.constraint_source,
                components=list(group.components),
                parameters={"criticality": group.criticality},
                explanation=f"Group {group.group_id} should be placed close together.",
            )
        else:
            collector.add(
                f"SC-GROUP-{group.group_id}",
                constraint_type=SOFT,
                kind=SC_FUNCTIONAL_GROUPING,
                priority=group.placement_priority,
                source=group.constraint_source,
                components=list(group.components),
                explanation=f"Group {group.group_id} belongs to one functional area.",
            )

    for zone in zones:
        if zone.separation:
            collector.add(
                f"SC-SEP-{zone.zone_id}",
                constraint_type=SOFT,
                kind=SC_ANALOG_SEPARATION,
                priority=4,
                source="zone",
                zones=[zone.zone_id, *zone.separation],
                explanation=f"Zone {zone.zone_id} should be separated from {', '.join(zone.separation)}.",
            )

    # Power path: components in the power conversion zone.
    power_zone = next((z for z in zones if z.zone_id == "POWER_CONVERSION"), None)
    if power_zone is not None:
        collector.add(
            "SC-POWER-PATH",
            constraint_type=SOFT,
            kind=SC_POWER_PATH,
            priority=2,
            source="zone",
            zones=[power_zone.zone_id],
            components=list(power_zone.components),
            explanation="Keep the power path short.",
        )

    return collector.all()
