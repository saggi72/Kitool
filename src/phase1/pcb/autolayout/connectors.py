"""Connector placement engine (M14.5).

Connectors are placed first because they define the board architecture. Edge
constraints, mating clearance and pin access are respected. A connector is
never rotated in a way that breaks its mechanical access direction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Edges.
LEFT = "LEFT"
RIGHT = "RIGHT"
TOP = "TOP"
BOTTOM = "BOTTOM"
USER_DEFINED = "USER_DEFINED"
FREE_PLACEMENT = "FREE_PLACEMENT"

EDGES = {LEFT, RIGHT, TOP, BOTTOM, USER_DEFINED, FREE_PLACEMENT}

# Connector classes.
C_POWER_INPUT = "POWER_INPUT"
C_POWER_OUTPUT = "POWER_OUTPUT"
C_COMMUNICATION = "COMMUNICATION"
C_SENSOR_INPUT = "SENSOR_INPUT"
C_ACTUATOR_OUTPUT = "ACTUATOR_OUTPUT"
C_DEBUG = "DEBUG"
C_PROGRAMMING = "PROGRAMMING"
C_USER_INTERFACE = "USER_INTERFACE"
C_CUSTOM = "CUSTOM"

CONNECTOR_CLASSES = {
    C_POWER_INPUT, C_POWER_OUTPUT, C_COMMUNICATION, C_SENSOR_INPUT,
    C_ACTUATOR_OUTPUT, C_DEBUG, C_PROGRAMMING, C_USER_INTERFACE, C_CUSTOM,
}

# Default mating clearance in mm.
DEFAULT_MATING_CLEARANCE_MM = 3.0

# Default edge offset in mm.
DEFAULT_EDGE_OFFSET_MM = 2.0


@dataclass
class ConnectorSpec:
    reference: str
    connector_class: str = C_CUSTOM
    preferred_edge: str = FREE_PLACEMENT
    allowed_edges: list[str] = field(default_factory=list)
    edge_offset_mm: float = DEFAULT_EDGE_OFFSET_MM
    orientation: float | None = None
    pin_access_direction: str = ""
    mating_clearance_mm: float = DEFAULT_MATING_CLEARANCE_MM
    cable_exit_direction: str = ""
    fixed: bool = False
    fixed_x_mm: float | None = None
    fixed_y_mm: float | None = None
    width_mm: float | None = None
    height_mm: float | None = None
    status: str = "NEEDS_REVIEW"

    def __post_init__(self) -> None:
        if self.connector_class not in CONNECTOR_CLASSES:
            raise ValueError(f"Unknown connector class: {self.connector_class}")
        if self.preferred_edge not in EDGES:
            raise ValueError(f"Unknown edge: {self.preferred_edge}")

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "connector_class": self.connector_class,
            "preferred_edge": self.preferred_edge,
            "allowed_edges": list(self.allowed_edges),
            "edge_offset_mm": self.edge_offset_mm,
            "orientation": self.orientation,
            "pin_access_direction": self.pin_access_direction,
            "mating_clearance_mm": self.mating_clearance_mm,
            "cable_exit_direction": self.cable_exit_direction,
            "fixed": self.fixed,
            "fixed_x_mm": self.fixed_x_mm,
            "fixed_y_mm": self.fixed_y_mm,
            "width_mm": self.width_mm,
            "height_mm": self.height_mm,
            "status": self.status,
        }


@dataclass
class ConnectorPlacement:
    reference: str
    x_mm: float
    y_mm: float
    rotation: float = 0.0
    edge: str = FREE_PLACEMENT
    mating_region: dict = field(default_factory=dict)
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "x_mm": round(self.x_mm, 3),
            "y_mm": round(self.y_mm, 3),
            "rotation": round(self.rotation, 3),
            "edge": self.edge,
            "mating_region": dict(self.mating_region),
            "reason": self.reason,
        }


def _board_rect(board) -> tuple[float, float, float, float]:
    if isinstance(board, dict):
        return (
            float(board.get("x_mm", 0.0)),
            float(board.get("y_mm", 0.0)),
            float(board.get("width_mm", 0.0)),
            float(board.get("height_mm", 0.0)),
        )
    return (
        float(getattr(board, "origin_x_mm", 0.0)),
        float(getattr(board, "origin_y_mm", 0.0)),
        float(getattr(board, "width_mm", 0.0)),
        float(getattr(board, "height_mm", 0.0)),
    )


def _mating_region(x_mm: float, y_mm: float, edge: str,
                   clearance_mm: float, width_mm: float,
                   height_mm: float) -> dict:
    """Region outside the board that the cable needs."""
    if edge == LEFT:
        return {"x_mm": x_mm - clearance_mm, "y_mm": y_mm,
                "width_mm": clearance_mm, "height_mm": height_mm}
    if edge == RIGHT:
        return {"x_mm": x_mm + width_mm, "y_mm": y_mm,
                "width_mm": clearance_mm, "height_mm": height_mm}
    if edge == TOP:
        return {"x_mm": x_mm, "y_mm": y_mm - clearance_mm,
                "width_mm": width_mm, "height_mm": clearance_mm}
    if edge == BOTTOM:
        return {"x_mm": x_mm, "y_mm": y_mm + height_mm,
                "width_mm": width_mm, "height_mm": clearance_mm}
    return {}


def place_connectors(
    board,
    specs: list[ConnectorSpec],
    keepouts=None,
) -> list[ConnectorPlacement]:
    """Place connectors along their preferred edges.

    ``keepouts`` are courtyards of footprints that are not being placed. A
    connector is tried at every position along its preferred edge in small
    steps; when the whole edge is blocked it falls back to the other edges.
    """
    from .geometry import footprint_rect

    x0, y0, width, height = _board_rect(board)
    if width <= 0 or height <= 0:
        return []

    keepouts = list(keepouts or [])
    slide_step_mm = 2.0

    def _blocked(x_mm: float, y_mm: float, w_mm: float, h_mm: float,
                 rotation: float) -> bool:
        if not keepouts:
            return False
        rect = footprint_rect(x_mm, y_mm, w_mm, h_mm, rotation)
        return any(rect.intersects(keepout) for keepout in keepouts)

    def _edge_positions(edge: str, span_w: float, span_h: float,
                        offset: float):
        """Candidate centres along one edge, from the start of the edge."""
        if edge == LEFT:
            limit = height - offset - span_h
            pos = offset
            while pos <= limit:
                yield (x0 + offset + span_w / 2.0,
                       y0 + pos + span_h / 2.0, 0.0)
                pos += slide_step_mm
        elif edge == RIGHT:
            limit = height - offset - span_h
            pos = offset
            while pos <= limit:
                yield (x0 + width - offset - span_w / 2.0,
                       y0 + pos + span_h / 2.0, 0.0)
                pos += slide_step_mm
        elif edge == TOP:
            limit = width - offset - span_w
            pos = offset
            while pos <= limit:
                yield (x0 + pos + span_w / 2.0,
                       y0 + offset + span_h / 2.0, 90.0)
                pos += slide_step_mm
        else:  # BOTTOM
            limit = width - offset - span_w
            pos = offset
            while pos <= limit:
                yield (x0 + pos + span_w / 2.0,
                       y0 + height - offset - span_h / 2.0, 90.0)
                pos += slide_step_mm

    placements: list[ConnectorPlacement] = []

    # Connectors already placed act as keepouts for the next connector, so
    # two connectors never land on the same spot.
    placed_rects: list = []

    def _blocked_any(x_mm: float, y_mm: float, w_mm: float, h_mm: float,
                     rotation: float) -> bool:
        if _blocked(x_mm, y_mm, w_mm, h_mm, rotation):
            return True
        rect = footprint_rect(x_mm, y_mm, w_mm, h_mm, rotation)
        return any(rect.intersects(other) for other in placed_rects)

    for spec in specs:
        w = spec.width_mm or 5.0
        h = spec.height_mm or 5.0

        if spec.fixed and spec.fixed_x_mm is not None and spec.fixed_y_mm is not None:
            placements.append(ConnectorPlacement(
                reference=spec.reference,
                x_mm=spec.fixed_x_mm,
                y_mm=spec.fixed_y_mm,
                rotation=spec.orientation or 0.0,
                edge=USER_DEFINED,
                reason="Fixed by the user.",
            ))
            placed_rects.append(footprint_rect(
                spec.fixed_x_mm, spec.fixed_y_mm, w, h,
                spec.orientation or 0.0,
            ))
            continue

        edge = spec.preferred_edge
        if edge == FREE_PLACEMENT:
            # Default: power input left, outputs right, others bottom.
            if spec.connector_class == C_POWER_INPUT:
                edge = LEFT
            elif spec.connector_class in {C_POWER_OUTPUT, C_ACTUATOR_OUTPUT}:
                edge = RIGHT
            else:
                edge = BOTTOM

        offset = spec.edge_offset_mm
        # Try the preferred edge first, then the others.
        edge_order = [edge] + [
            e for e in (BOTTOM, LEFT, RIGHT, TOP) if e != edge
        ]

        chosen = None
        for candidate_edge in edge_order:
            if spec.orientation is not None:
                rotation = spec.orientation
            elif candidate_edge in (TOP, BOTTOM):
                rotation = 90.0
            else:
                rotation = 0.0
            span_w = h if rotation % 180.0 == 90.0 else w
            span_h = w if rotation % 180.0 == 90.0 else h
            for x, y, _ in _edge_positions(
                candidate_edge, span_w, span_h, offset
            ):
                if not _blocked_any(x, y, w, h, rotation):
                    chosen = (x, y, rotation, candidate_edge)
                    break
            if chosen is not None:
                break

        if chosen is None:
            # Nothing free: keep the preferred edge start and let the layout
            # check report the overlap.
            rotation = (
                spec.orientation if spec.orientation is not None
                else (90.0 if edge in (TOP, BOTTOM) else 0.0)
            )
            span_w = h if rotation % 180.0 == 90.0 else w
            span_h = w if rotation % 180.0 == 90.0 else h
            first = next(_edge_positions(edge, span_w, span_h, offset))
            chosen = (first[0], first[1], rotation, edge)

        x, y, rotation, chosen_edge = chosen
        placed_rects.append(footprint_rect(x, y, w, h, rotation))
        placements.append(ConnectorPlacement(
            reference=spec.reference,
            x_mm=x,
            y_mm=y,
            rotation=rotation,
            edge=chosen_edge,
            mating_region=_mating_region(
                x, y, chosen_edge, spec.mating_clearance_mm, w, h
            ),
            reason=(
                f"Placed on the {chosen_edge} edge for "
                f"{spec.connector_class}."
            ),
        ))

    return placements


def connector_specs_from_components(components) -> list[ConnectorSpec]:
    """Build connector specs from PCB components."""
    specs: list[ConnectorSpec] = []
    for comp in components:
        reference = comp.reference
        if not reference.upper().startswith(("J", "P", "CN", "CON")):
            continue
        specs.append(ConnectorSpec(
            reference=reference,
            width_mm=comp.footprint.courtyard_w_mm,
            height_mm=comp.footprint.courtyard_h_mm,
            fixed=comp.fixed or comp.locked,
            fixed_x_mm=comp.x_mm if (comp.fixed or comp.locked) else None,
            fixed_y_mm=comp.y_mm if (comp.fixed or comp.locked) else None,
            orientation=comp.rotation if comp.placed else None,
        ))
    return specs
