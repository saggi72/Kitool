"""Routing grid and geometry (M15.5).

A uniform grid per layer with obstacle inflation. The grid is only used to
find paths; the final geometry is validated separately.

The grid is rebuilt per net so that copper of the net being routed is not an
obstacle for itself, while copper of every other net is.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .constraints import (
    OB_BOARD_EDGE,
    OB_COPPER_KEEPOUT,
    OB_MECHANICAL,
    OB_ROUTING_KEEPOUT,
)
from .models import RoutingObstacle

_KEEPOUT_KINDS = {
    OB_COPPER_KEEPOUT,
    OB_ROUTING_KEEPOUT,
    OB_BOARD_EDGE,
    OB_MECHANICAL,
}


@dataclass
class RoutingGrid:
    origin_x_mm: float
    origin_y_mm: float
    width_mm: float
    height_mm: float
    step_mm: float = 0.5
    layers: list[str] = field(default_factory=lambda: ["F.Cu", "B.Cu"])
    blocked: dict[str, set[tuple[int, int]]] = field(default_factory=dict)

    @property
    def cols(self) -> int:
        return max(1, int(self.width_mm / self.step_mm) + 1)

    @property
    def rows(self) -> int:
        return max(1, int(self.height_mm / self.step_mm) + 1)

    def to_cell(self, x_mm: float, y_mm: float) -> tuple[int, int]:
        col = int(round((x_mm - self.origin_x_mm) / self.step_mm))
        row = int(round((y_mm - self.origin_y_mm) / self.step_mm))
        return (
            min(max(col, 0), self.cols - 1),
            min(max(row, 0), self.rows - 1),
        )

    def to_point(self, col: int, row: int) -> tuple[float, float]:
        return (
            self.origin_x_mm + col * self.step_mm,
            self.origin_y_mm + row * self.step_mm,
        )

    def in_bounds(self, col: int, row: int) -> bool:
        return 0 <= col < self.cols and 0 <= row < self.rows

    def is_blocked(self, col: int, row: int, layer: str) -> bool:
        return (col, row) in self.blocked.get(layer, set())

    def mark_blocked(self, col: int, row: int, layer: str) -> None:
        self.blocked.setdefault(layer, set()).add((col, row))

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "origin_x_mm": self.origin_x_mm,
            "origin_y_mm": self.origin_y_mm,
            "width_mm": self.width_mm,
            "height_mm": self.height_mm,
            "step_mm": self.step_mm,
            "cols": self.cols,
            "rows": self.rows,
            "layers": list(self.layers),
            "blocked_counts": {
                layer: len(cells) for layer, cells in self.blocked.items()
            },
        }


def build_grid(
    board: dict,
    layers: list[str],
    obstacles: list[RoutingObstacle],
    step_mm: float = 0.5,
    clearance_mm: float = 0.2,
    net: str = "",
    track_width_mm: float = 0.0,
    edge_clearance_mm: float = 0.0,
) -> RoutingGrid:
    """Build a routing grid and mark blocked cells.

    Obstacles are marked by their bounding box instead of scanning every cell,
    so the grid can be rebuilt per net. Copper of ``net`` itself is skipped.

    The inflation is the larger of the two net class clearances plus half the
    track width plus half the cell diagonal:

    - KiCad uses ``max(clearance_A, clearance_B)``, so the obstacle's own
      clearance matters, not only the routed net's.
    - The track has width, so its centre must stay ``track_width/2`` further
      away than a zero-width line.
    - A diagonal move reaches the cell corner, ``step/2*sqrt(2)`` from the
      centre, so the cell must be blocked when any part of it could violate.

    Edge keepouts get the same treatment: the track must stay
    ``edge_clearance + track_width/2`` inside the outline.
    """
    grid = RoutingGrid(
        origin_x_mm=float(board.get("x_mm", 0.0)),
        origin_y_mm=float(board.get("y_mm", 0.0)),
        width_mm=float(board.get("width_mm", 0.0)),
        height_mm=float(board.get("height_mm", 0.0)),
        step_mm=step_mm,
        layers=list(layers),
    )
    if grid.width_mm <= 0 or grid.height_mm <= 0:
        return grid

    half_diagonal = grid.step_mm * 0.7071
    half_track = max(track_width_mm, 0.0) / 2.0

    for obstacle in obstacles:
        if obstacle.net and obstacle.net == net:
            continue  # own net copper is not an obstacle
        if obstacle.kind in _KEEPOUT_KINDS:
            # Keepouts have no net class; the edge clearance is the rule.
            margin = edge_clearance_mm + half_track + half_diagonal
            rect = obstacle.expanded(margin)
        else:
            # KiCad uses the larger of the two clearances.
            clearance = max(clearance_mm, obstacle.clearance_mm)
            rect = obstacle.expanded(clearance + half_track + half_diagonal)
        target_layers = (
            [obstacle.layer] if obstacle.layer else grid.layers
        )
        for layer in target_layers:
            if layer not in grid.layers:
                continue
            col0, row0 = grid.to_cell(rect.x_mm, rect.y_mm)
            col1, row1 = grid.to_cell(rect.right, rect.bottom)
            half = grid.step_mm / 2.0
            for col in range(col0, col1 + 1):
                for row in range(row0, row1 + 1):
                    # A cell is blocked when its square overlaps the obstacle,
                    # not only when its centre does; otherwise a track between
                    # two cell centres can pass through a small pad.
                    x, y = grid.to_point(col, row)
                    if rect.contains_point(x, y):
                        grid.mark_blocked(col, row, layer)
                        continue
                    cell_left, cell_top = x - half, y - half
                    cell_right, cell_bottom = x + half, y + half
                    if (cell_right >= rect.x_mm and cell_left <= rect.right
                            and cell_bottom >= rect.y_mm
                            and cell_top <= rect.bottom):
                        grid.mark_blocked(col, row, layer)
    return grid
