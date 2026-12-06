"""Geometry and collision engine (M14.6).

Rectangle-based collision with rotation support. Footprint courtyards are
approximated by their rotated bounding box; the exact polygon check is done by
pcbnew when a solution is exported. Clearance categories stay separate.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# Clearance categories.
CLEAR_COPPER = "COPPER"
CLEAR_COURTYARD = "COURTYARD"
CLEAR_MECHANICAL = "MECHANICAL"
CLEAR_SILKSCREEN = "SILKSCREEN"
CLEAR_KEEPOUT = "KEEPOUT"

CLEARANCES = {CLEAR_COPPER, CLEAR_COURTYARD, CLEAR_MECHANICAL,
              CLEAR_SILKSCREEN, CLEAR_KEEPOUT}

# Default clearances in mm.
DEFAULT_CLEARANCE_MM = {
    CLEAR_COPPER: 0.2,
    CLEAR_COURTYARD: 0.0,
    CLEAR_MECHANICAL: 0.5,
    CLEAR_SILKSCREEN: 0.15,
    CLEAR_KEEPOUT: 0.0,
}


@dataclass
class Rect:
    """Axis-aligned rectangle in board-frame millimetres."""

    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float

    @property
    def right(self) -> float:
        return self.x_mm + self.width_mm

    @property
    def bottom(self) -> float:
        return self.y_mm + self.height_mm

    @property
    def center(self) -> tuple[float, float]:
        return (self.x_mm + self.width_mm / 2.0,
                self.y_mm + self.height_mm / 2.0)

    def expanded(self, margin_mm: float) -> "Rect":
        return Rect(
            self.x_mm - margin_mm,
            self.y_mm - margin_mm,
            self.width_mm + 2 * margin_mm,
            self.height_mm + 2 * margin_mm,
        )

    def intersects(self, other: "Rect") -> bool:
        return not (
            self.right <= other.x_mm
            or other.right <= self.x_mm
            or self.bottom <= other.y_mm
            or other.bottom <= self.y_mm
        )

    def contains_point(self, x_mm: float, y_mm: float) -> bool:
        return (self.x_mm <= x_mm <= self.right
                and self.y_mm <= y_mm <= self.bottom)

    def contains_rect(self, other: "Rect") -> bool:
        return (self.x_mm <= other.x_mm and self.y_mm <= other.y_mm
                and other.right <= self.right and other.bottom <= self.bottom)

    def distance_to(self, other: "Rect") -> float:
        """Minimum distance between two rectangles (0 when they overlap)."""
        dx = max(other.x_mm - self.right, self.x_mm - other.right, 0.0)
        dy = max(other.y_mm - self.bottom, self.y_mm - other.bottom, 0.0)
        return math.hypot(dx, dy)

    def to_dict(self) -> dict:
        return {
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
        }


def rotated_bounds(width_mm: float, height_mm: float,
                   rotation_deg: float) -> tuple[float, float]:
    """Bounding box of a rectangle rotated by rotation_deg."""
    radians = math.radians(rotation_deg % 360.0)
    cos_a = abs(math.cos(radians))
    sin_a = abs(math.sin(radians))
    return (
        width_mm * cos_a + height_mm * sin_a,
        width_mm * sin_a + height_mm * cos_a,
    )


def footprint_rect(x_mm: float, y_mm: float, width_mm: float,
                   height_mm: float, rotation_deg: float = 0.0,
                   offset_x_mm: float = 0.0,
                   offset_y_mm: float = 0.0) -> Rect:
    """Rectangle for a footprint centred at (x, y) with a rotation.

    ``offset_x_mm`` and ``offset_y_mm`` move the courtyard centre away from the
    footprint origin in the footprint's local frame; some courtyards are not
    centred on the origin (a potentiometer courtyard includes the shaft).
    """
    w, h = rotated_bounds(width_mm, height_mm, rotation_deg)
    radians = math.radians(rotation_deg % 360.0)
    cos_a = math.cos(radians)
    sin_a = math.sin(radians)
    # Local offset rotated into the board frame (same direction as the
    # footprint rotation).
    centre_x = x_mm + offset_x_mm * cos_a + offset_y_mm * sin_a
    centre_y = y_mm - offset_x_mm * sin_a + offset_y_mm * cos_a
    return Rect(centre_x - w / 2.0, centre_y - h / 2.0, w, h)


@dataclass
class Collision:
    reference_a: str
    reference_b: str
    category: str
    distance_mm: float
    required_mm: float

    def to_dict(self) -> dict:
        return {
            "reference_a": self.reference_a,
            "reference_b": self.reference_b,
            "category": self.category,
            "distance_mm": round(self.distance_mm, 4),
            "required_mm": round(self.required_mm, 4),
        }


@dataclass
class GeometryResult:
    collisions: list[Collision] = field(default_factory=list)
    out_of_board: list[str] = field(default_factory=list)
    keepout_hits: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not (self.collisions or self.out_of_board or self.keepout_hits)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "clean": self.clean,
            "collision_count": len(self.collisions),
            "out_of_board": sorted(self.out_of_board),
            "keepout_hits": sorted(self.keepout_hits),
            "collisions": [c.to_dict() for c in self.collisions],
        }


def check_geometry(
    placements: dict[str, Rect],
    board: Rect | None,
    keepouts: list[Rect] | None = None,
    clearance_mm: float = DEFAULT_CLEARANCE_MM[CLEAR_COURTYARD],
) -> GeometryResult:
    """Check collisions, board containment and keepout hits."""
    result = GeometryResult()
    keepouts = keepouts or []

    # Board containment.
    if board is not None:
        for reference, rect in placements.items():
            if not board.contains_rect(rect):
                result.out_of_board.append(reference)

    # Keepout hits.
    for reference, rect in placements.items():
        for keepout in keepouts:
            if rect.intersects(keepout):
                result.keepout_hits.append(reference)
                break

    # Pairwise collisions with a spatial prefilter on the X axis.
    items = sorted(placements.items(), key=lambda item: item[1].x_mm)
    for i, (ref_a, rect_a) in enumerate(items):
        expanded_a = rect_a.expanded(clearance_mm)
        for ref_b, rect_b in items[i + 1:]:
            if rect_b.x_mm > expanded_a.right:
                break
            if not expanded_a.intersects(rect_b):
                continue
            distance = rect_a.distance_to(rect_b)
            result.collisions.append(Collision(
                reference_a=ref_a,
                reference_b=ref_b,
                category=CLEAR_COURTYARD,
                distance_mm=distance,
                required_mm=clearance_mm,
            ))

    return result
