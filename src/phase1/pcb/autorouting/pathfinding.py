"""Pathfinding engine (M15.6).

A* over the routing grid with layer transitions. The heuristic is Manhattan
distance; layer changes and vias add cost. The search is deterministic.
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field

from .grid import RoutingGrid

# Move costs.
_STRAIGHT_COST = 1.0
_DIAGONAL_COST = 1.414
_VIA_COST = 8.0
_BEND_COST = 0.5

# Directions: (dcol, drow, cost).
_DIRECTIONS = [
    (1, 0, _STRAIGHT_COST), (-1, 0, _STRAIGHT_COST),
    (0, 1, _STRAIGHT_COST), (0, -1, _STRAIGHT_COST),
    (1, 1, _DIAGONAL_COST), (1, -1, _DIAGONAL_COST),
    (-1, 1, _DIAGONAL_COST), (-1, -1, _DIAGONAL_COST),
]


@dataclass
class PathResult:
    status: str = "FOUND"
    points: list[tuple[float, float, str]] = field(default_factory=list)
    cost: float = 0.0
    via_count: int = 0
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "point_count": len(self.points),
            "cost": round(self.cost, 3),
            "via_count": self.via_count,
            "reason": self.reason,
            "points": [
                {"x_mm": round(x, 3), "y_mm": round(y, 3), "layer": layer}
                for x, y, layer in self.points
            ],
        }


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_path(
    grid: RoutingGrid,
    start_mm: tuple[float, float],
    end_mm: tuple[float, float],
    start_layer: str = "F.Cu",
    end_layer: str | None = None,
    max_iterations: int | None = None,
    via_allowed=None,
) -> PathResult:
    """A* path search between two points.

    The iteration limit scales with the grid size: a dense board needs many
    more expansions than a small one, and a fixed limit reports a false
    failure on large grids.

    ``via_allowed`` is an optional callable ``(x_mm, y_mm) -> bool`` that
    decides whether a via may be placed at a point. A via needs a drilled hole,
    so it must not land on a pad of another net.
    """
    if grid.width_mm <= 0 or grid.height_mm <= 0:
        return PathResult(status="FAILED", reason="Grid has zero area.")

    if max_iterations is None:
        cells = grid.cols * grid.rows * max(1, len(grid.layers))
        max_iterations = max(200_000, cells * 4)

    end_layer = end_layer or start_layer
    start = grid.to_cell(*start_mm)
    goal = grid.to_cell(*end_mm)

    # Start and goal cells are always allowed even if they sit on a pad.
    start_state = (start[0], start[1], start_layer)
    goal_state = (goal[0], goal[1], end_layer)

    open_heap: list[tuple[float, float, tuple[int, int, str]]] = []
    heapq.heappush(open_heap, (0.0, 0.0, start_state))
    came_from: dict[tuple[int, int, str], tuple[int, int, str] | None] = {
        start_state: None
    }
    cost_so_far: dict[tuple[int, int, str], float] = {start_state: 0.0}
    iterations = 0

    while open_heap:
        iterations += 1
        if iterations > max_iterations:
            return PathResult(status="FAILED", reason="Iteration limit reached.")
        _, current_cost, current = heapq.heappop(open_heap)
        if current == goal_state:
            break
        col, row, layer = current

        for dcol, drow, move_cost in _DIRECTIONS:
            ncol, nrow = col + dcol, row + drow
            if not grid.in_bounds(ncol, nrow):
                continue
            if grid.is_blocked(ncol, nrow, layer):
                continue
            # A diagonal move must not cut a corner through a blocked cell.
            if dcol != 0 and drow != 0:
                if (grid.is_blocked(col + dcol, row, layer)
                        or grid.is_blocked(col, row + drow, layer)):
                    continue
            neighbour = (ncol, nrow, layer)
            new_cost = current_cost + move_cost
            if new_cost < cost_so_far.get(neighbour, float("inf")):
                cost_so_far[neighbour] = new_cost
                priority = new_cost + _manhattan((ncol, nrow), goal)
                heapq.heappush(open_heap, (priority, new_cost, neighbour))
                came_from[neighbour] = current

        # Layer change through a via.
        for other_layer in grid.layers:
            if other_layer == layer:
                continue
            if grid.is_blocked(col, row, other_layer):
                continue
            # A via needs a drilled hole: it must not land on a pad of another
            # net, even when the cell itself is free on both layers.
            if via_allowed is not None:
                vx, vy = grid.to_point(col, row)
                if not via_allowed(vx, vy):
                    continue
            neighbour = (col, row, other_layer)
            new_cost = current_cost + _VIA_COST
            if new_cost < cost_so_far.get(neighbour, float("inf")):
                cost_so_far[neighbour] = new_cost
                priority = new_cost + _manhattan((col, row), goal)
                heapq.heappush(open_heap, (priority, new_cost, neighbour))
                came_from[neighbour] = current

    if goal_state not in came_from:
        return PathResult(status="FAILED", reason="No path found.")

    # Reconstruct.
    states: list[tuple[int, int, str]] = []
    current: tuple[int, int, str] | None = goal_state
    while current is not None:
        states.append(current)
        current = came_from[current]
    states.reverse()

    points = [(*grid.to_point(col, row), layer) for col, row, layer in states]
    via_count = sum(
        1 for i in range(1, len(states)) if states[i][2] != states[i - 1][2]
    )
    return PathResult(
        status="FOUND",
        points=points,
        cost=cost_so_far[goal_state],
        via_count=via_count,
    )
