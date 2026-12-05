"""Board geometry and zone constraints (M12.5).

Board dimensions, outline, layers, edge clearance and connector placement.
Connector orientation is never decided without mechanical data.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Connector edges.
LEFT = "LEFT"
RIGHT = "RIGHT"
TOP = "TOP"
BOTTOM = "BOTTOM"
USER_DEFINED = "USER_DEFINED"
UNDEFINED = "UNDEFINED"

EDGES = {LEFT, RIGHT, TOP, BOTTOM, USER_DEFINED, UNDEFINED}

# Default edge clearance in mm.
DEFAULT_EDGE_CLEARANCE_MM = 0.5


@dataclass
class ConnectorPlacement:
    reference: str
    preferred_edge: str = UNDEFINED
    allowed_edges: list[str] = field(default_factory=list)
    orientation: float | None = None
    entry_direction: str = ""
    mechanical_clearance_mm: float | None = None
    pin_access: str = ""
    status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "preferred_edge": self.preferred_edge,
            "allowed_edges": list(self.allowed_edges),
            "orientation": self.orientation,
            "entry_direction": self.entry_direction,
            "mechanical_clearance_mm": self.mechanical_clearance_mm,
            "pin_access": self.pin_access,
            "status": self.status,
        }


@dataclass
class BoardGeometry:
    width_mm: float = 0.0
    height_mm: float = 0.0
    origin_x_mm: float = 0.0
    origin_y_mm: float = 0.0
    thickness_mm: float = 0.0
    copper_layers: int = 0
    outline_available: bool = False
    edge_clearance_mm: float = DEFAULT_EDGE_CLEARANCE_MM
    mounting_holes: list[dict] = field(default_factory=list)
    keepouts: list[dict] = field(default_factory=list)
    connectors: list[ConnectorPlacement] = field(default_factory=list)
    status: str = "NEEDS_REVIEW"
    source: str = ""

    @property
    def area_mm2(self) -> float:
        return self.width_mm * self.height_mm

    def to_dict(self) -> dict:
        return {
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "origin_x_mm": round(self.origin_x_mm, 4),
            "origin_y_mm": round(self.origin_y_mm, 4),
            "thickness_mm": self.thickness_mm,
            "copper_layers": self.copper_layers,
            "outline_available": self.outline_available,
            "edge_clearance_mm": self.edge_clearance_mm,
            "area_mm2": round(self.area_mm2, 2),
            "mounting_holes": list(self.mounting_holes),
            "keepouts": list(self.keepouts),
            "connectors": [c.to_dict() for c in self.connectors],
            "status": self.status,
            "source": self.source,
        }


def build_board_geometry(pcb_project, pcb_components) -> BoardGeometry:
    """Build board geometry from a PCB project."""
    board = pcb_project.board or {}
    geometry = BoardGeometry(
        width_mm=float(board.get("width_mm", 0.0)),
        height_mm=float(board.get("height_mm", 0.0)),
        origin_x_mm=float(board.get("x_mm", 0.0)),
        origin_y_mm=float(board.get("y_mm", 0.0)),
        thickness_mm=float(board.get("thickness_mm", 0.0)),
        copper_layers=int(board.get("copper_layers", 0)),
        outline_available=bool(board.get("width_mm")),
        source=pcb_project.source,
    )
    if geometry.outline_available:
        geometry.status = "VERIFIED"
    else:
        geometry.status = "NEEDS_REVIEW"

    # Connectors: edge is not decided without mechanical data.
    for comp in pcb_components:
        if comp.category != "CONNECTOR" and not comp.reference.upper().startswith(
            ("J", "P", "CN", "CON")
        ):
            continue
        geometry.connectors.append(ConnectorPlacement(
            reference=comp.reference,
            preferred_edge=UNDEFINED,
            allowed_edges=[LEFT, RIGHT, TOP, BOTTOM],
            orientation=comp.rotation if comp.placed else None,
            status="NEEDS_REVIEW",
        ))
    return geometry


def perimeter_ring(geometry: BoardGeometry, width_mm: float | None = None) -> dict:
    """Compute the restricted perimeter ring of the board."""
    width = width_mm if width_mm is not None else geometry.edge_clearance_mm
    return {
        "outer": {
            "x_mm": geometry.origin_x_mm,
            "y_mm": geometry.origin_y_mm,
            "width_mm": geometry.width_mm,
            "height_mm": geometry.height_mm,
        },
        "inner": {
            "x_mm": geometry.origin_x_mm + width,
            "y_mm": geometry.origin_y_mm + width,
            "width_mm": max(0.0, geometry.width_mm - 2 * width),
            "height_mm": max(0.0, geometry.height_mm - 2 * width),
        },
        "width_mm": width,
        "exceptions": ["CONNECTOR", "MOUNTING_HARDWARE", "EDGE_COMPONENT"],
    }
