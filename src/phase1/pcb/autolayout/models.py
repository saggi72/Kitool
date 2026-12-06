"""Unified placement data model (M14.1).

Defines the placement entities shared by every auto-layout stage: components,
placements, solutions, constraints, scores and the coordinate adapter.

Coordinate system: all domain coordinates are millimetres in the KiCad board
frame (Y grows downward, origin at the board file origin). Rotation follows
KiCad's convention: degrees counter-clockwise as seen from the front side.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

# Side values.
FRONT = "FRONT"
BACK = "BACK"
SIDES = {FRONT, BACK}

# Solution statuses.
SOLUTION_VALID = "VALID"
SOLUTION_INVALID = "INVALID"
SOLUTION_INFEASIBLE = "INFEASIBLE"

# Mobility values for groups.
RIGID = "RIGID"
SEMI_RIGID = "SEMI_RIGID"
FLEXIBLE = "FLEXIBLE"
MOBILITIES = {RIGID, SEMI_RIGID, FLEXIBLE}

# KiCad internal unit: 1 mm = 1_000_000 nm.
_NM_PER_MM = 1_000_000


def mm_to_nm(value_mm: float) -> int:
    """Convert millimetres to KiCad internal units (nanometres)."""
    return int(round(value_mm * _NM_PER_MM))


def nm_to_mm(value_nm: int) -> float:
    """Convert KiCad internal units (nanometres) to millimetres."""
    return value_nm / _NM_PER_MM


def normalize_rotation(degrees: float) -> float:
    """Normalize an angle to the range [0, 360)."""
    return degrees % 360.0


def side_from_layer(layer: str) -> str:
    """Map a KiCad layer name to a side."""
    return BACK if layer.startswith("B.") else FRONT


def layer_from_side(side: str, front_layer: str = "F.Cu",
                    back_layer: str = "B.Cu") -> str:
    """Map a side to a copper layer name."""
    return back_layer if side == BACK else front_layer


@dataclass
class CoordinateAdapter:
    """Single place for coordinate and rotation conversion.

    Every module must use this adapter instead of computing transforms itself.
    """

    board_origin_x_mm: float = 0.0
    board_origin_y_mm: float = 0.0

    def to_domain(self, x_nm: int, y_nm: int) -> tuple[float, float]:
        """KiCad internal units to domain millimetres."""
        return (nm_to_mm(x_nm), nm_to_mm(y_nm))

    def to_kicad(self, x_mm: float, y_mm: float) -> tuple[int, int]:
        """Domain millimetres to KiCad internal units."""
        return (mm_to_nm(x_mm), mm_to_nm(y_mm))

    def to_board_local(self, x_mm: float, y_mm: float) -> tuple[float, float]:
        """Board-frame millimetres to board-local millimetres."""
        return (x_mm - self.board_origin_x_mm, y_mm - self.board_origin_y_mm)

    def to_board_frame(self, x_mm: float, y_mm: float) -> tuple[float, float]:
        """Board-local millimetres to board-frame millimetres."""
        return (x_mm + self.board_origin_x_mm, y_mm + self.board_origin_y_mm)

    def rotate_point(self, x_mm: float, y_mm: float, degrees: float,
                     cx_mm: float = 0.0, cy_mm: float = 0.0) -> tuple[float, float]:
        """Rotate a point around a centre by degrees (counter-clockwise)."""
        import math

        radians = math.radians(degrees)
        cos_a = math.cos(radians)
        sin_a = math.sin(radians)
        dx = x_mm - cx_mm
        dy = y_mm - cy_mm
        # KiCad Y grows downward, so a counter-clockwise visual rotation is a
        # clockwise rotation in the raw coordinate frame.
        rx = dx * cos_a + dy * sin_a
        ry = -dx * sin_a + dy * cos_a
        return (cx_mm + rx, cy_mm + ry)

    def to_dict(self) -> dict:
        return {
            "board_origin_x_mm": self.board_origin_x_mm,
            "board_origin_y_mm": self.board_origin_y_mm,
        }


@dataclass
class PlacementComponent:
    """A component as seen by the auto-layout engine."""

    reference: str
    value: str = ""
    footprint_id: str = ""
    library_id: str = ""
    role: str = "UNKNOWN_ROLE"
    role_confidence: float = 0.0
    role_evidence: list[str] = field(default_factory=list)
    functional_group: str = ""
    functional_zone: str = ""
    priority: int = 0
    priority_category: str = ""
    electrical_criticality: str = ""

    # Geometry
    courtyard_w_mm: float | None = None
    courtyard_h_mm: float | None = None
    courtyard_x_mm: float | None = None
    courtyard_y_mm: float | None = None
    # Courtyard centre offset from the footprint origin, in the local frame.
    courtyard_offset_x_mm: float = 0.0
    courtyard_offset_y_mm: float = 0.0
    pad_count: int = 0
    pad_nets: list[str] = field(default_factory=list)

    # Placement state
    x_mm: float | None = None
    y_mm: float | None = None
    rotation: float = 0.0
    side: str = FRONT
    locked: bool = False
    fixed: bool = False
    allowed_rotations: list[float] = field(default_factory=list)
    allowed_sides: list[str] = field(default_factory=lambda: [FRONT, BACK])

    # Provenance
    geometry_verified: bool = False
    provenance: str = ""

    @property
    def has_geometry(self) -> bool:
        return self.courtyard_w_mm is not None and self.courtyard_h_mm is not None

    @property
    def movable(self) -> bool:
        return not (self.locked or self.fixed)

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "value": self.value,
            "footprint_id": self.footprint_id,
            "library_id": self.library_id,
            "role": self.role,
            "role_confidence": round(self.role_confidence, 3),
            "role_evidence": list(self.role_evidence),
            "functional_group": self.functional_group,
            "functional_zone": self.functional_zone,
            "priority": self.priority,
            "priority_category": self.priority_category,
            "electrical_criticality": self.electrical_criticality,
            "courtyard_w_mm": self.courtyard_w_mm,
            "courtyard_h_mm": self.courtyard_h_mm,
            "courtyard_offset_x_mm": self.courtyard_offset_x_mm,
            "courtyard_offset_y_mm": self.courtyard_offset_y_mm,
            "courtyard_x_mm": self.courtyard_x_mm,
            "courtyard_y_mm": self.courtyard_y_mm,
            "pad_count": self.pad_count,
            "pad_nets": list(self.pad_nets),
            "x_mm": self.x_mm,
            "y_mm": self.y_mm,
            "rotation": self.rotation,
            "side": self.side,
            "locked": self.locked,
            "fixed": self.fixed,
            "allowed_rotations": list(self.allowed_rotations),
            "allowed_sides": list(self.allowed_sides),
            "geometry_verified": self.geometry_verified,
            "provenance": self.provenance,
        }


@dataclass
class ComponentPlacement:
    """One component position inside a solution."""

    reference: str
    x_mm: float
    y_mm: float
    rotation: float = 0.0
    side: str = FRONT
    zone_id: str = ""
    group_id: str = ""
    locked: bool = False
    fixed: bool = False
    placement_reason: str = ""
    score_breakdown: dict = field(default_factory=dict)
    provenance: str = ""

    def __post_init__(self) -> None:
        self.rotation = normalize_rotation(self.rotation)
        if self.side not in SIDES:
            raise ValueError(f"Unknown side: {self.side}")

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "rotation": round(self.rotation, 3),
            "side": self.side,
            "zone_id": self.zone_id,
            "group_id": self.group_id,
            "locked": self.locked,
            "fixed": self.fixed,
            "placement_reason": self.placement_reason,
            "score_breakdown": dict(self.score_breakdown),
            "provenance": self.provenance,
        }


@dataclass
class GroupPlacement:
    """One functional group position inside a solution."""

    group_id: str
    x_mm: float
    y_mm: float
    rotation: float = 0.0
    zone_id: str = ""
    mobility: str = SEMI_RIGID
    members: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.rotation = normalize_rotation(self.rotation)
        if self.mobility not in MOBILITIES:
            raise ValueError(f"Unknown mobility: {self.mobility}")

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "rotation": round(self.rotation, 3),
            "zone_id": self.zone_id,
            "mobility": self.mobility,
            "members": sorted(self.members),
        }


@dataclass
class CandidateScore:
    """Objective breakdown for one candidate.

    Hard constraint violations are not part of the weighted sum: a candidate
    with any hard violation is INVALID.
    """

    hard_violations: int = 0
    connectivity: float = 0.0
    group_dispersion: float = 0.0
    routing: float = 0.0
    thermal: float = 0.0
    zone: float = 0.0
    density: float = 0.0
    orientation: float = 0.0
    manufacturing: float = 0.0
    total: float = 0.0
    weights: dict[str, float] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return self.hard_violations == 0

    def compute_total(self) -> float:
        """Weighted sum of the soft costs."""
        self.total = (
            self.weights.get("connectivity", 1.0) * self.connectivity
            + self.weights.get("group_dispersion", 1.0) * self.group_dispersion
            + self.weights.get("routing", 1.0) * self.routing
            + self.weights.get("thermal", 1.0) * self.thermal
            + self.weights.get("zone", 1.0) * self.zone
            + self.weights.get("density", 1.0) * self.density
            + self.weights.get("orientation", 1.0) * self.orientation
            + self.weights.get("manufacturing", 1.0) * self.manufacturing
        )
        return self.total

    def to_dict(self) -> dict:
        return {
            "hard_violations": self.hard_violations,
            "valid": self.valid,
            "connectivity": round(self.connectivity, 4),
            "group_dispersion": round(self.group_dispersion, 4),
            "routing": round(self.routing, 4),
            "thermal": round(self.thermal, 4),
            "zone": round(self.zone, 4),
            "density": round(self.density, 4),
            "orientation": round(self.orientation, 4),
            "manufacturing": round(self.manufacturing, 4),
            "total": round(self.total, 4),
            "weights": dict(self.weights),
        }


@dataclass
class OptimizationConfig:
    """Optimization parameters."""

    weights: dict[str, float] = field(default_factory=lambda: {
        "connectivity": 1.0,
        "group_dispersion": 1.0,
        "routing": 1.0,
        "thermal": 0.5,
        "zone": 1.0,
        "density": 0.5,
        "orientation": 0.3,
        "manufacturing": 0.5,
    })
    iterations: int = 2000
    time_limit_s: float = 120.0
    seed: int = 42
    initial_temperature: float = 10.0
    cooling_rate: float = 0.995
    candidates: int = 3
    rotation_step_deg: float = 90.0
    move_step_mm: float = 2.0
    # Board growth: when a layout cannot be made valid on the given outline,
    # the board is grown step by step until it fits or the limit is reached.
    grow_board: bool = True
    grow_step_mm: float = 10.0
    grow_max_steps: int = 5

    def to_dict(self) -> dict:
        return {
            "weights": dict(self.weights),
            "iterations": self.iterations,
            "time_limit_s": self.time_limit_s,
            "seed": self.seed,
            "initial_temperature": self.initial_temperature,
            "cooling_rate": self.cooling_rate,
            "candidates": self.candidates,
            "rotation_step_deg": self.rotation_step_deg,
            "move_step_mm": self.move_step_mm,
            "grow_board": self.grow_board,
            "grow_step_mm": self.grow_step_mm,
            "grow_max_steps": self.grow_max_steps,
        }


@dataclass
class PlacementSolution:
    """One complete placement solution."""

    solution_id: str
    source_fingerprint: str = ""
    pcb_fingerprint: str = ""
    engine_version: str = ""
    schema_version: int = 1
    status: str = SOLUTION_VALID
    component_placements: list[ComponentPlacement] = field(default_factory=list)
    group_placements: list[GroupPlacement] = field(default_factory=list)
    zone_assignments: dict[str, str] = field(default_factory=dict)
    score: CandidateScore = field(default_factory=CandidateScore)
    hard_constraint_results: list[dict] = field(default_factory=list)
    soft_constraint_results: list[dict] = field(default_factory=list)
    routing_estimation: dict = field(default_factory=dict)
    thermal_estimation: dict = field(default_factory=dict)
    m13_review_reference: dict = field(default_factory=dict)
    optimization_metadata: dict = field(default_factory=dict)
    created_utc: str = ""
    provenance: str = ""

    def __post_init__(self) -> None:
        if not self.created_utc:
            self.created_utc = datetime.now(timezone.utc).isoformat()
        if self.status not in {SOLUTION_VALID, SOLUTION_INVALID, SOLUTION_INFEASIBLE}:
            raise ValueError(f"Unknown solution status: {self.status}")

    def placement_by_ref(self) -> dict[str, ComponentPlacement]:
        return {p.reference: p for p in self.component_placements}

    def to_dict(self) -> dict:
        return {
            "solution_id": self.solution_id,
            "source_fingerprint": self.source_fingerprint,
            "pcb_fingerprint": self.pcb_fingerprint,
            "engine_version": self.engine_version,
            "schema_version": self.schema_version,
            "status": self.status,
            "component_count": len(self.component_placements),
            "component_placements": [p.to_dict() for p in self.component_placements],
            "group_placements": [g.to_dict() for g in self.group_placements],
            "zone_assignments": dict(self.zone_assignments),
            "score": self.score.to_dict(),
            "hard_constraint_results": list(self.hard_constraint_results),
            "soft_constraint_results": list(self.soft_constraint_results),
            "routing_estimation": dict(self.routing_estimation),
            "thermal_estimation": dict(self.thermal_estimation),
            "m13_review_reference": dict(self.m13_review_reference),
            "optimization_metadata": dict(self.optimization_metadata),
            "created_utc": self.created_utc,
            "provenance": self.provenance,
        }
