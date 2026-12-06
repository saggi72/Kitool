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
    return footprint_rect(
        x_mm, y_mm, width, height, rotation,
        offset_x_mm=component.courtyard_offset_x_mm,
        offset_y_mm=component.courtyard_offset_y_mm,
    )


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
    """Shelf-packed offsets around a group centre.

    Components are sorted largest first and packed into rows (shelves). Each
    row is as wide as the widest member, and every component keeps its own
    width, so small parts do not reserve a large part's footprint. This keeps
    a group compact instead of spreading it over a uniform large grid.
    """
    entries = []
    for ref in members:
        component = by_ref.get(ref)
        if component is None:
            continue
        entries.append((
            ref,
            (component.courtyard_w_mm or step_mm) + step_mm,
            (component.courtyard_h_mm or step_mm) + step_mm,
        ))
    if not entries:
        return []

    # Largest first, then by reference for a deterministic order.
    entries.sort(key=lambda item: (-(item[1] * item[2]), item[0]))

    # Target row width: about the square root of the total area, so the group
    # stays roughly square instead of one long strip.
    total_area = sum(w * h for _, w, h in entries)
    target_width = max(max(w for _, w, _ in entries), total_area ** 0.5)

    rows: list[list[tuple[str, float, float]]] = []
    current: list[tuple[str, float, float]] = []
    current_width = 0.0
    for entry in entries:
        _, w, _ = entry
        if current and current_width + w > target_width:
            rows.append(current)
            current = []
            current_width = 0.0
        current.append(entry)
        current_width += w
    if current:
        rows.append(current)

    # Row heights and total block size.
    row_heights = [max(h for _, _, h in row) for row in rows]
    block_height = sum(row_heights)
    block_width = max(
        (sum(w for _, w, _ in row) for row in rows), default=0.0
    )

    offsets: list[tuple[float, float]] = []
    offset_by_ref: dict[str, tuple[float, float]] = {}
    y_cursor = -block_height / 2.0
    for row, row_height in zip(rows, row_heights):
        row_width = sum(w for _, w, _ in row)
        x_cursor = -row_width / 2.0
        for ref, w, h in row:
            offset_by_ref[ref] = (
                x_cursor + w / 2.0,
                y_cursor + row_height / 2.0,
            )
            x_cursor += w
        y_cursor += row_height

    # Return offsets in the caller's member order.
    return [offset_by_ref[ref] for ref in members if ref in offset_by_ref]


def _find_free_position(
    x_mm: float,
    y_mm: float,
    component: PlacementComponent,
    keepouts: list[Rect],
    board_rect: Rect,
    step_mm: float,
    placed_rects: list[Rect] | None = None,
) -> tuple[float, float]:
    """Move a position off any keepout or already placed part.

    The first free position wins; when nothing is free the original position is
    returned and the layout check reports the overlap.
    """
    blockers = list(keepouts) + list(placed_rects or [])
    if not blockers:
        return x_mm, y_mm
    width = component.courtyard_w_mm or 2.0
    height = component.courtyard_h_mm or 2.0

    def _free(px: float, py: float) -> bool:
        rect = footprint_rect(
            px, py, width, height, component.rotation,
            offset_x_mm=component.courtyard_offset_x_mm,
            offset_y_mm=component.courtyard_offset_y_mm,
        )
        if not board_rect.contains_rect(rect):
            return False
        return not any(rect.intersects(blocker) for blocker in blockers)

    if _free(x_mm, y_mm):
        return x_mm, y_mm
    for ring in range(1, 40):
        radius = ring * step_mm
        for dx, dy in (
            (radius, 0.0), (-radius, 0.0), (0.0, radius), (0.0, -radius),
            (radius, radius), (radius, -radius),
            (-radius, radius), (-radius, -radius),
        ):
            px = min(max(x_mm + dx, board_rect.x_mm + 1.0),
                     board_rect.right - 1.0)
            py = min(max(y_mm + dy, board_rect.y_mm + 1.0),
                     board_rect.bottom - 1.0)
            if _free(px, py):
                return px, py
    return x_mm, y_mm


def generate_initial_placement(
    components: list[PlacementComponent],
    groups,
    zone_allocation: ZoneAllocation,
    board,
    connector_specs=None,
    seed: int = 42,
    step_mm: float = 2.0,
    keepouts: list[Rect] | None = None,
) -> InitialPlacement:
    """Generate a first placement for every component.

    ``keepouts`` are courtyards of footprints that are not being placed; a
    placed part must not land on them.
    """
    random.seed(seed)
    by_ref = {c.reference: c for c in components}
    keepouts = keepouts or []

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
    connector_placements = place_connectors(
        board, connector_specs or [], keepouts=keepouts
    )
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
            # Move off footprints that are not being placed and off parts that
            # were already placed in this run.
            x, y = _find_free_position(
                x, y, component, keepouts, board_rect, step_mm,
                placed_rects=placements_to_rects(
                    placements, components
                ).values(),
            )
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
            x, y = _find_free_position(
                x, y, component, keepouts, board_rect, step_mm,
                placed_rects=placements_to_rects(placements, components).values(),
            )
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
