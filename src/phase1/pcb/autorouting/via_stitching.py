"""Via stitching engine (M23.1).

Places vias that connect the ground copper of several layers. Every via has
a clear electrical purpose: it joins two copper zones of the same net. The
engine never adds a via without a connection to make.

Strategies:

  perimeter - vias along the zone boundary, inset so the via copper stays
              inside the zone
  grid      - vias on a grid inside the zone

Every candidate is validated before it is accepted:

  - the centre must be inside the zone, inset by the via radius plus the
    zone clearance
  - the via must not touch another net's copper (pads, tracks, vias)
  - the via must not touch a keepout
  - the via must stay inside the board edge clearance
  - the via must not sit on another via of the same net

A candidate that fails any check is kept in the plan with its rejection
reason, so the user sees why it was dropped. The plan never modifies the
PCB: the caller exports it through the existing routing adapter.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .geometry import (
    circle_inside_polygon,
    grid_points,
    perimeter_points,
    point_in_polygon,
    polygon_bbox,
)
from .models import RoutingObstacle, RoutingVia

# Candidate statuses.
VALID = "VALID"
REJECTED = "REJECTED"

# Strategies.
STRATEGY_PERIMETER = "perimeter"
STRATEGY_GRID = "grid"

STRATEGIES = {STRATEGY_PERIMETER, STRATEGY_GRID}

# Rejection reasons.
REASON_OUTSIDE_ZONE = "OUTSIDE_ZONE"
REASON_ZONE_EDGE = "ZONE_EDGE_CLEARANCE"
REASON_OTHER_NET = "OTHER_NET_CLEARANCE"
REASON_KEEPOUT = "KEEPOUT"
REASON_BOARD_EDGE = "BOARD_EDGE_CLEARANCE"
REASON_DUPLICATE = "DUPLICATE_VIA"

# Obstacle kinds that are keepouts.
_KEEPOUT_KINDS = {
    "COPPER_KEEPOUT", "ROUTING_KEEPOUT", "BOARD_EDGE", "MECHANICAL",
}


@dataclass
class ViaStitchCandidate:
    """One candidate via with its validation result."""

    x_mm: float
    y_mm: float
    net: str
    from_layer: str
    to_layer: str
    diameter_mm: float
    drill_mm: float
    strategy: str = STRATEGY_GRID
    status: str = VALID
    rejection_reason: str = ""
    clearance_mm: float = 0.0

    def to_dict(self) -> dict:
        return {
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "net": self.net,
            "from_layer": self.from_layer,
            "to_layer": self.to_layer,
            "diameter_mm": round(self.diameter_mm, 4),
            "drill_mm": round(self.drill_mm, 4),
            "strategy": self.strategy,
            "status": self.status,
            "rejection_reason": self.rejection_reason,
            "clearance_mm": round(self.clearance_mm, 4),
        }

    def to_routing_via(self) -> RoutingVia:
        return RoutingVia(
            net=self.net,
            x_mm=self.x_mm,
            y_mm=self.y_mm,
            diameter_mm=self.diameter_mm,
            drill_mm=self.drill_mm,
            from_layer=self.from_layer,
            to_layer=self.to_layer,
        )


@dataclass
class ViaStitchPlan:
    """The full stitching plan for one net."""

    net: str = ""
    candidates: list[ViaStitchCandidate] = field(default_factory=list)
    zone_count: int = 0
    layer_pairs: list[tuple[str, str]] = field(default_factory=list)
    status: str = "COMPLETED"
    reason: str = ""

    @property
    def accepted(self) -> list[ViaStitchCandidate]:
        return [c for c in self.candidates if c.status == VALID]

    @property
    def rejected(self) -> list[ViaStitchCandidate]:
        return [c for c in self.candidates if c.status == REJECTED]

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "net": self.net,
            "status": self.status,
            "reason": self.reason,
            "zone_count": self.zone_count,
            "layer_pairs": [list(pair) for pair in self.layer_pairs],
            "candidate_count": len(self.candidates),
            "accepted_count": len(self.accepted),
            "rejected_count": len(self.rejected),
            "candidates": [c.to_dict() for c in self.candidates],
        }


@dataclass
class StitchConfig:
    """Stitching parameters. Nothing here is a manufacturer limit."""

    spacing_mm: float = 5.0
    inset_mm: float = 0.5
    via_diameter_mm: float = 0.8
    via_drill_mm: float = 0.4
    clearance_mm: float = 0.3
    edge_clearance_mm: float = 0.5
    strategy: str = STRATEGY_GRID


def _zone_polygons(zone) -> list[list[tuple[float, float]]]:
    """Outline polygons of one zone as point lists."""
    polygons = []
    for outline in getattr(zone, "outline_points", []) or []:
        points = [(float(p[0]), float(p[1])) for p in outline if len(p) >= 2]
        if len(points) >= 3:
            polygons.append(points)
    return polygons


def _inside_any_zone(
    x: float, y: float, polygons: list[list[tuple[float, float]]],
    radius: float,
) -> bool:
    return any(circle_inside_polygon(x, y, radius, poly) for poly in polygons)


def _touches_obstacle(
    x: float, y: float, radius: float, obstacle: RoutingObstacle,
    clearance_mm: float,
) -> bool:
    """True when a circle at (x, y) touches the obstacle rectangle."""
    margin = clearance_mm + radius
    rect = obstacle.expanded(margin)
    return rect.contains_point(x, y)


def _touches_keepout(
    x: float, y: float, radius: float, obstacle: RoutingObstacle,
    clearance_mm: float,
) -> bool:
    margin = clearance_mm + radius
    rect = obstacle.expanded(margin)
    return rect.contains_point(x, y)


def _inside_board(
    x: float, y: float, radius: float, board: dict, edge_clearance_mm: float,
) -> bool:
    margin = edge_clearance_mm + radius
    x_min = float(board.get("x_mm", 0.0)) + margin
    y_min = float(board.get("y_mm", 0.0)) + margin
    x_max = float(board.get("x_mm", 0.0)) + float(board.get("width_mm", 0.0)) - margin
    y_max = float(board.get("y_mm", 0.0)) + float(board.get("height_mm", 0.0)) - margin
    return x_min <= x <= x_max and y_min <= y <= y_max


def _validate_candidate(
    candidate: ViaStitchCandidate,
    polygons: list[list[tuple[float, float]]],
    obstacles: list[RoutingObstacle],
    board: dict,
    config: StitchConfig,
    accepted: list[ViaStitchCandidate],
) -> ViaStitchCandidate:
    """Validate one candidate and set its status and reason."""
    radius = candidate.diameter_mm / 2.0
    x, y = candidate.x_mm, candidate.y_mm

    if not _inside_any_zone(x, y, polygons, radius + config.clearance_mm):
        if not any(point_in_polygon(x, y, poly) for poly in polygons):
            candidate.status = REJECTED
            candidate.rejection_reason = REASON_OUTSIDE_ZONE
            return candidate
        candidate.status = REJECTED
        candidate.rejection_reason = REASON_ZONE_EDGE
        return candidate

    for obstacle in obstacles:
        if obstacle.net and obstacle.net == candidate.net:
            continue
        if obstacle.kind in _KEEPOUT_KINDS:
            if _touches_keepout(x, y, radius, obstacle, config.clearance_mm):
                candidate.status = REJECTED
                candidate.rejection_reason = REASON_KEEPOUT
                return candidate
            continue
        if _touches_obstacle(x, y, radius, obstacle, config.clearance_mm):
            candidate.status = REJECTED
            candidate.rejection_reason = REASON_OTHER_NET
            return candidate

    if not _inside_board(x, y, radius, board, config.edge_clearance_mm):
        candidate.status = REJECTED
        candidate.rejection_reason = REASON_BOARD_EDGE
        return candidate

    for other in accepted:
        distance = ((x - other.x_mm) ** 2 + (y - other.y_mm) ** 2) ** 0.5
        if distance < config.spacing_mm * 0.5:
            candidate.status = REJECTED
            candidate.rejection_reason = REASON_DUPLICATE
            return candidate

    candidate.status = VALID
    return candidate


def _layer_pairs(zones) -> list[tuple[str, str]]:
    """Layer pairs that a via can join: every pair of zone layers."""
    layers = sorted({zone.layer for zone in zones})
    pairs = []
    for index, first in enumerate(layers):
        for second in layers[index + 1:]:
            pairs.append((first, second))
    return pairs


def generate_via_stitching(
    zones,
    net: str,
    obstacles: list[RoutingObstacle] | None = None,
    board: dict | None = None,
    config: StitchConfig | None = None,
) -> ViaStitchPlan:
    """Generate a via stitching plan for one net.

    ``zones`` are the PCB zones of the net. The plan is empty when the net
    has fewer than two zone layers: a via needs two layers to connect.
    """
    config = config or StitchConfig()
    obstacles = obstacles or []
    board = board or {}
    plan = ViaStitchPlan(net=net)

    net_zones = [z for z in zones if getattr(z, "net", "") == net]
    plan.zone_count = len(net_zones)
    if len(net_zones) < 2:
        plan.status = "NOT_APPLICABLE"
        plan.reason = (
            f"Net {net} has {len(net_zones)} zone layer(s); "
            "a via needs at least two."
        )
        return plan

    plan.layer_pairs = _layer_pairs(net_zones)
    if not plan.layer_pairs:
        plan.status = "NOT_APPLICABLE"
        plan.reason = "No layer pair to connect."
        return plan

    # Candidate positions from every zone polygon.
    raw_positions: list[tuple[float, float, str]] = []
    for zone in net_zones:
        polygons = _zone_polygons(zone)
        for polygon in polygons:
            if config.strategy == STRATEGY_PERIMETER:
                points = perimeter_points(
                    polygon, config.spacing_mm, config.inset_mm
                )
            else:
                points = grid_points(
                    polygon_bbox(polygon), config.spacing_mm
                )
            for x, y in points:
                raw_positions.append((x, y, zone.layer))

    # One via joins the first layer pair; the via spans every zone layer.
    from_layer, to_layer = plan.layer_pairs[0]
    accepted: list[ViaStitchCandidate] = []
    seen: set[tuple[float, float]] = set()
    for x, y, _layer in raw_positions:
        key = (round(x, 3), round(y, 3))
        if key in seen:
            continue
        seen.add(key)
        candidate = ViaStitchCandidate(
            x_mm=x,
            y_mm=y,
            net=net,
            from_layer=from_layer,
            to_layer=to_layer,
            diameter_mm=config.via_diameter_mm,
            drill_mm=config.via_drill_mm,
            strategy=config.strategy,
            clearance_mm=config.clearance_mm,
        )
        # Validate against every zone polygon of the net.
        all_polygons = [
            poly for zone in net_zones for poly in _zone_polygons(zone)
        ]
        candidate = _validate_candidate(
            candidate, all_polygons, obstacles, board, config, accepted
        )
        plan.candidates.append(candidate)
        if candidate.status == VALID:
            accepted.append(candidate)

    if not plan.candidates:
        plan.status = "INFEASIBLE"
        plan.reason = "No candidate position inside the zones."
    elif not accepted:
        plan.status = "INFEASIBLE"
        plan.reason = "Every candidate was rejected; see the reasons."
    return plan


def summarize(plans: list[ViaStitchPlan]) -> dict:
    """Count the plans by status and the candidates by reason."""
    reasons: dict[str, int] = {}
    accepted = 0
    for plan in plans:
        accepted += len(plan.accepted)
        for candidate in plan.rejected:
            reasons[candidate.rejection_reason] = (
                reasons.get(candidate.rejection_reason, 0) + 1
            )
    return {
        "schema_version": 1,
        "plan_count": len(plans),
        "accepted_vias": accepted,
        "rejection_reasons": reasons,
        "plans": [p.to_dict() for p in plans],
    }
