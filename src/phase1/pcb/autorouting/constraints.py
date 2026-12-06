"""Routing constraint engine (M15.3).

Electrical, geometrical and layer constraints. Obstacle kinds stay separate:
physical, copper keepout, routing keepout and warning-only regions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import RoutingNet, RoutingObstacle

# Obstacle kinds.
OB_PAD = "PAD"
OB_TRACK = "TRACK"
OB_VIA = "VIA"
OB_COPPER_KEEPOUT = "COPPER_KEEPOUT"
OB_ROUTING_KEEPOUT = "ROUTING_KEEPOUT"
OB_BOARD_EDGE = "BOARD_EDGE"
OB_MECHANICAL = "MECHANICAL"

# Constraint kinds.
CK_CLEARANCE = "CLEARANCE"
CK_TRACK_WIDTH = "TRACK_WIDTH"
CK_VIA_SIZE = "VIA_SIZE"
CK_EDGE_CLEARANCE = "EDGE_CLEARANCE"
CK_LAYER_RESTRICTION = "LAYER_RESTRICTION"
CK_CURRENT = "CURRENT"


@dataclass
class RoutingConstraint:
    constraint_id: str
    kind: str
    value: float | None = None
    unit: str = "mm"
    net: str = ""
    layer: str = ""
    source: str = ""
    status: str = "DEFINED"

    def to_dict(self) -> dict:
        return {
            "constraint_id": self.constraint_id,
            "kind": self.kind,
            "value": self.value,
            "unit": self.unit,
            "net": self.net,
            "layer": self.layer,
            "source": self.source,
            "status": self.status,
        }


@dataclass
class ConstraintSet:
    constraints: list[RoutingConstraint] = field(default_factory=list)
    obstacles: list[RoutingObstacle] = field(default_factory=list)
    layers: list[str] = field(default_factory=list)
    board: dict = field(default_factory=dict)

    def for_net(self, net: str) -> list[RoutingConstraint]:
        return [c for c in self.constraints if c.net in ("", net)]

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "constraint_count": len(self.constraints),
            "obstacle_count": len(self.obstacles),
            "layers": list(self.layers),
            "board": dict(self.board),
            "constraints": [c.to_dict() for c in self.constraints],
            "obstacles": [o.to_dict() for o in self.obstacles],
        }


def build_constraints(
    nets: list[RoutingNet],
    design_settings: dict | None = None,
    board: dict | None = None,
    layers: list[str] | None = None,
) -> ConstraintSet:
    """Build the constraint set from nets and design settings."""
    settings = design_settings or {}
    constraint_set = ConstraintSet(
        layers=list(layers or ["F.Cu", "B.Cu"]),
        board=dict(board or {}),
    )

    for net in nets:
        constraint_set.constraints.append(RoutingConstraint(
            constraint_id=f"CK-WIDTH-{net.name}",
            kind=CK_TRACK_WIDTH,
            value=net.track_width_mm,
            net=net.name,
            source="net_class",
        ))
        constraint_set.constraints.append(RoutingConstraint(
            constraint_id=f"CK-CLEAR-{net.name}",
            kind=CK_CLEARANCE,
            value=net.clearance_mm,
            net=net.name,
            source="net_class",
        ))
        constraint_set.constraints.append(RoutingConstraint(
            constraint_id=f"CK-VIA-{net.name}",
            kind=CK_VIA_SIZE,
            value=net.via_diameter_mm,
            net=net.name,
            source="net_class",
        ))

    edge = settings.get("copper_edge_clearance_mm")
    if edge is not None:
        constraint_set.constraints.append(RoutingConstraint(
            constraint_id="CK-EDGE",
            kind=CK_EDGE_CLEARANCE,
            value=float(edge),
            source="design_settings",
        ))

    return constraint_set


def point_blocked(
    x_mm: float,
    y_mm: float,
    layer: str,
    obstacles: list[RoutingObstacle],
    net: str,
    clearance_mm: float,
) -> bool:
    """True when a point is blocked on a layer for a net."""
    for obstacle in obstacles:
        if obstacle.layer and obstacle.layer != layer:
            continue
        if obstacle.net and obstacle.net == net:
            continue  # own net copper is not an obstacle
        if obstacle.kind in {OB_COPPER_KEEPOUT, OB_ROUTING_KEEPOUT,
                             OB_BOARD_EDGE, OB_MECHANICAL}:
            if obstacle.contains_point(x_mm, y_mm):
                return True
            continue
        if obstacle.expanded(clearance_mm).contains_point(x_mm, y_mm):
            return True
    return False
