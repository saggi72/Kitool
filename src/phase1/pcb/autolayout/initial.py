"""Initial placement engine (M14.8).

Builds a first valid placement: connectors on their edges, then groups inside
their zones, then members around each group anchor. Locked and fixed
components keep their position. The result is deterministic for a given seed.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .connectors import ConnectorPlacement, place_connectors
from .geometry import Rect, footprint_rect
from .models import ComponentPlacement, PlacementComponent, PlacementSolution
from .zones import ZoneAllocation


@dataclass
class InitialPlacement:
    status: str = "PLACED"
    placements: list[ComponentPlacement] = field(default_factory=list)
    connector_placements: list[ConnectorPlacement] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "reason": self.reason,
            "placement_count": len(self.placements),
            "placements": [p.to_dict() for p in self.placements],
            "connectors": [c.to_dict() for c in self.connector_placements],
        }


def _component_rect(component: PlacementComponent,
                    x_mm: float, y_mm: float,
                    rotation: float) -> Rect:
    width = component.courtyard_w_mm or 2.0
    height = component.courtyard_h_mm or 2.0
    return footprint_rect(x_mm, y_mm, width, height, rotation)


def _spiral_offsets(step_mm: float, count: int) -> list[tuple[float, float]]:
    """Deterministic spiral offsets around a centre."""
    offsets = [(0.0, 0.0)]
    ring = 1
    while len(offsets) < count:
        for dx in range(-ring, ring + 1):
            for dy in range(-ring, ring + 1):
                if max(abs(dx), abs(dy)) != ring:
                    continue
                offsets.append((dx * step_mm, dy * step_mm))
                if len(offsets) >= count:
                    return offsets
        ring += 1
    return offsets


def _grid_offsets(members: list[str], by_ref, step_mm: float) -> list[tuple[float, float]]:
    """Grid offsets sized to the largest member footprint.

    Members are laid out on a grid whose cell is large enough for the biggest
    courtyard, so the initial placement does not overlap.
    """
    max_w = step_mm
    max_h = step_mm
    for ref in members:
        component = by_ref.get(ref)
        if component is None:
            continue
        max_w = max(max_w, (component.courtyard_w_mm or step_mm) + step_mm)
        max_h = max(max_h, (component.courtyard_h_mm or step_mm) + step_mm)

    cols = max(1, int(len(members) ** 0.5))
    while cols * cols < len(members):
        cols += 1

    offsets: list[tuple[float, float]] = []
    for index in range(len(members)):
        row = index // cols
        col = index % cols
        offsets.append((
            (col - (cols - 1) / 2.0) * max_w,
            (row - (cols - 1) / 2.0) * max_h,
        ))
    return offsets


def generate_initial_placement(
    components: list[PlacementComponent],
    groups,
    zone_allocation: ZoneAllocation,
    board,
    connector_specs=None,
    seed: int = 42,
    step_mm: float = 2.0,
) -> InitialPlacement:
    """Generate a first placement for every component."""
    random.seed(seed)
    by_ref = {c.reference: c for c in components}

    # Board rectangle.
    if isinstance(board, dict):
        board_rect = Rect(
            float(board.get("x_mm", 0.0)),
            float(board.get("y_mm", 0.0)),
            float(board.get("width_mm", 0.0)),
            float(board.get("height_mm", 0.0)),
        )
    else:
        board_rect = Rect(
            float(getattr(board, "origin_x_mm", 0.0)),
            float(getattr(board, "origin_y_mm", 0.0)),
            float(getattr(board, "width_mm", 0.0)),
            float(getattr(board, "height_mm", 0.0)),
        )
    if board_rect.width_mm <= 0 or board_rect.height_mm <= 0:
        return InitialPlacement(
            status="INFEASIBLE",
            reason="Board outline is missing or has zero area.",
        )

    placements: list[ComponentPlacement] = []
    placed: set[str] = set()

    # 1. Locked and fixed components keep their position.
    for component in components:
        if not (component.locked or component.fixed):
            continue
        if component.x_mm is None or component.y_mm is None:
            continue
        placements.append(ComponentPlacement(
            reference=component.reference,
            x_mm=component.x_mm,
            y_mm=component.y_mm,
            rotation=component.rotation,
            side=component.side,
            locked=component.locked,
            fixed=component.fixed,
            placement_reason="Locked or fixed component kept in place.",
            provenance="m14.8",
        ))
        placed.add(component.reference)

    # 2. Connectors on their edges.
    connector_placements = place_connectors(board, connector_specs or [])
    for connector in connector_placements:
        if connector.reference in placed:
            continue
        component = by_ref.get(connector.reference)
        if component is None:
            continue
        placements.append(ComponentPlacement(
            reference=connector.reference,
            x_mm=connector.x_mm,
            y_mm=connector.y_mm,
            rotation=connector.rotation,
            side=component.side,
            placement_reason=connector.reason,
            provenance="m14.5",
        ))
        placed.add(connector.reference)

    # 3. Groups inside their zones.
    for group in groups:
        zone = zone_allocation.zone_for_group(group.group_id)
        members = [ref for ref in group.members if ref not in placed]
        if not members:
            continue
        if zone is None:
            # No zone: place near the board centre.
            cx = board_rect.center[0]
            cy = board_rect.center[1]
        else:
            cx = zone.x_mm + zone.width_mm / 2.0
            cy = zone.y_mm + zone.height_mm / 2.0

        offsets = _grid_offsets(members, by_ref, step_mm)
        for ref, (dx, dy) in zip(members, offsets):
            component = by_ref.get(ref)
            if component is None:
                continue
            x = cx + dx
            y = cy + dy
            # Keep inside the board.
            x = min(max(x, board_rect.x_mm + 1.0),
                    board_rect.right - 1.0)
            y = min(max(y, board_rect.y_mm + 1.0),
                    board_rect.bottom - 1.0)
            placements.append(ComponentPlacement(
                reference=ref,
                x_mm=x,
                y_mm=y,
                rotation=component.rotation,
                side=component.side,
                zone_id=zone.zone_id if zone else "",
                group_id=group.group_id,
                placement_reason=(
                    f"Placed in group {group.group_id}"
                    + (f" zone {zone.zone_id}" if zone else "")
                ),
                provenance="m14.8",
            ))
            placed.add(ref)

    # 4. Any remaining component goes to the board centre area.
    remaining = [c for c in components if c.reference not in placed]
    if remaining:
        offsets = _grid_offsets(
            [c.reference for c in remaining], by_ref, step_mm
        )
        cx, cy = board_rect.center
        for component, (dx, dy) in zip(remaining, offsets):
            x = min(max(cx + dx, board_rect.x_mm + 1.0),
                    board_rect.right - 1.0)
            y = min(max(cy + dy, board_rect.y_mm + 1.0),
                    board_rect.bottom - 1.0)
            placements.append(ComponentPlacement(
                reference=component.reference,
                x_mm=x,
                y_mm=y,
                rotation=component.rotation,
                side=component.side,
                placement_reason="Placed in the remaining board area.",
                provenance="m14.8",
            ))

    return InitialPlacement(
        status="PLACED",
        placements=placements,
        connector_placements=connector_placements,
    )


def placements_to_rects(
    placements: list[ComponentPlacement],
    components: list[PlacementComponent],
) -> dict[str, Rect]:
    """Convert placements to rectangles for geometry checks."""
    by_ref = {c.reference: c for c in components}
    rects: dict[str, Rect] = {}
    for placement in placements:
        component = by_ref.get(placement.reference)
        if component is None:
            continue
        rects[placement.reference] = _component_rect(
            component, placement.x_mm, placement.y_mm, placement.rotation
        )
    return rects
