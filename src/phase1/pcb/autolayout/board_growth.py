"""Board growth (M14.20).

When a layout cannot be made valid on the given outline, the board is grown
step by step until the layout fits or the step limit is reached. Growth only
extends the right and bottom edges, so the origin stays fixed and every
existing coordinate remains valid.

The growth is a validity search, not a cost: a step is accepted only when the
layout check passes and the solution has no hard violations. The original
outline is never modified; the grown outline is written to the exported PCB
copy only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .geometry import Rect


@dataclass
class BoardGrowthStep:
    step: int
    width_mm: float
    height_mm: float
    hard_violations: int
    layout_status: str
    accepted: bool

    def to_dict(self) -> dict:
        return {
            "step": self.step,
            "width_mm": round(self.width_mm, 2),
            "height_mm": round(self.height_mm, 2),
            "hard_violations": self.hard_violations,
            "layout_status": self.layout_status,
            "accepted": self.accepted,
        }


@dataclass
class BoardGrowthResult:
    status: str = "NOT_NEEDED"
    original_width_mm: float = 0.0
    original_height_mm: float = 0.0
    final_width_mm: float = 0.0
    final_height_mm: float = 0.0
    steps: list[BoardGrowthStep] = field(default_factory=list)
    reason: str = ""

    @property
    def grown(self) -> bool:
        return self.status == "GROWN"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "original_width_mm": round(self.original_width_mm, 2),
            "original_height_mm": round(self.original_height_mm, 2),
            "final_width_mm": round(self.final_width_mm, 2),
            "final_height_mm": round(self.final_height_mm, 2),
            "step_count": len(self.steps),
            "steps": [s.to_dict() for s in self.steps],
            "reason": self.reason,
        }


def grown_board_rect(board: Rect, step: int, step_mm: float) -> Rect:
    """Board rectangle after ``step`` growth steps.

    Only the right and bottom edges move, so the origin is unchanged.
    """
    return Rect(
        board.x_mm,
        board.y_mm,
        board.width_mm + step * step_mm,
        board.height_mm + step * step_mm,
    )


def board_as_dict(board: Rect) -> dict:
    """Board rectangle as the dict form used by the placement stages."""
    return {
        "x_mm": board.x_mm,
        "y_mm": board.y_mm,
        "width_mm": board.width_mm,
        "height_mm": board.height_mm,
    }
