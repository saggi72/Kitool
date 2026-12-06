"""Routing grid and geometry (M15.5).

A uniform grid per layer with obstacle inflation. The grid is only used to
find paths; the final geometry is validated separately.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .constraints import point_blocked
from .models import RoutingObstacle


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
) -> RoutingGrid:
    """Build a routing grid and mark blocked cells."""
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

    for layer in grid.layers:
        for col in range(grid.cols):
            for row in range(grid.rows):
                x, y = grid.to_point(col, row)
                if point_blocked(x, y, layer, obstacles, "", clearance_mm):
                    grid.mark_blocked(col, row, layer)
    return grid
