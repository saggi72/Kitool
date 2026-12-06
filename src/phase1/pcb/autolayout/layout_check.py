"""Layout quality check (M14.19).

Scores a placement before routing starts. The check is deterministic and
reports measurements, not opinions: density, spread, overlap, board usage and
estimated routing length. A layout that fails the check must not be routed.

The check never claims electrical quality; it only measures geometry.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .geometry import Rect, footprint_rect

# Check statuses.
LAYOUT_PASS = "PASS"
LAYOUT_WARNING = "WARNING"
LAYOUT_FAIL = "FAIL"

# Thresholds. A board is dense when component courtyards cover more than this
# share of the board area; a layout is spread when the mean component distance
# from the board centre exceeds this share of the board diagonal.
DENSE_FILL_RATIO = 0.55
SPREAD_RATIO = 0.35
# A layout fails when courtyards overlap or a part leaves the board.
MAX_OVERLAP = 0


@dataclass
class LayoutCheck:
    status: str = LAYOUT_PASS
    component_count: int = 0
    board_area_mm2: float = 0.0
    component_area_mm2: float = 0.0
    fill_ratio: float = 0.0
    mean_distance_mm: float = 0.0
    spread_ratio: float = 0.0
    overlap_count: int = 0
    outside_count: int = 0
    estimated_routing_mm: float = 0.0
    findings: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "component_count": self.component_count,
            "board_area_mm2": round(self.board_area_mm2, 1),
            "component_area_mm2": round(self.component_area_mm2, 1),
            "fill_ratio": round(self.fill_ratio, 3),
            "mean_distance_mm": round(self.mean_distance_mm, 2),
            "spread_ratio": round(self.spread_ratio, 3),
            "overlap_count": self.overlap_count,
            "outside_count": self.outside_count,
            "estimated_routing_mm": round(self.estimated_routing_mm, 1),
            "findings": list(self.findings),
        }


def _rects_overlap(a: Rect, b: Rect) -> bool:
    return not (a.right <= b.x_mm or b.right <= a.x_mm
                or a.bottom <= b.y_mm or b.bottom <= a.y_mm)


def check_layout(
    placements,
    components,
    board,
    nets=None,
    fixed_rects: dict[str, Rect] | None = None,
) -> LayoutCheck:
    """Measure a placement and decide whether it may be routed.

    ``placements`` are ComponentPlacement records, ``components`` the
    PlacementComponent records, ``board`` the board rectangle, ``nets`` an
    optional list of (net name, [pad positions]) for a routing estimate and
    ``fixed_rects`` the courtyards of footprints that are not being placed
    (PCB-only parts). Fixed parts are checked for overlap against the placed
    parts, because a placed part must never land on a part that stays put.
    """
    check = LayoutCheck()
    by_ref = {c.reference: c for c in components}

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
    check.board_area_mm2 = board_rect.width_mm * board_rect.height_mm
    if check.board_area_mm2 <= 0:
        check.status = LAYOUT_FAIL
        check.findings.append({
            "kind": "BOARD_MISSING",
            "message": "Board outline is missing or has zero area.",
        })
        return check

    rects: dict[str, Rect] = {}
    for placement in placements:
        component = by_ref.get(placement.reference)
        if component is None:
            continue
        width = component.courtyard_w_mm or 2.0
        height = component.courtyard_h_mm or 2.0
        rects[placement.reference] = footprint_rect(
            placement.x_mm, placement.y_mm, width, height,
            placement.rotation,
            offset_x_mm=component.courtyard_offset_x_mm,
            offset_y_mm=component.courtyard_offset_y_mm,
        )

    check.component_count = len(rects)
    check.component_area_mm2 = sum(
        rect.width_mm * rect.height_mm for rect in rects.values()
    )
    check.fill_ratio = check.component_area_mm2 / check.board_area_mm2

    # Spread: mean distance from the board centre.
    centre_x = board_rect.x_mm + board_rect.width_mm / 2.0
    centre_y = board_rect.y_mm + board_rect.height_mm / 2.0
    if rects:
        distances = [
            math.hypot(
                rect.x_mm + rect.width_mm / 2.0 - centre_x,
                rect.y_mm + rect.height_mm / 2.0 - centre_y,
            )
            for rect in rects.values()
        ]
        check.mean_distance_mm = sum(distances) / len(distances)
    diagonal = math.hypot(board_rect.width_mm, board_rect.height_mm)
    check.spread_ratio = (
        check.mean_distance_mm / diagonal if diagonal > 0 else 0.0
    )

    # Overlaps and parts outside the board.
    items = sorted(rects.items())
    for index, (ref_a, rect_a) in enumerate(items):
        if not board_rect.contains_rect(rect_a):
            check.outside_count += 1
            check.findings.append({
                "kind": "OUTSIDE_BOARD",
                "subject": ref_a,
                "message": "Courtyard leaves the board outline.",
            })
        for ref_b, rect_b in items[index + 1:]:
            if _rects_overlap(rect_a, rect_b):
                check.overlap_count += 1
                check.findings.append({
                    "kind": "OVERLAP",
                    "subject": f"{ref_a}/{ref_b}",
                    "message": "Courtyards overlap.",
                })

    # Fixed parts (PCB-only footprints) must not be covered by a placed part.
    if fixed_rects:
        for ref_a, rect_a in items:
            for ref_fixed, rect_fixed in fixed_rects.items():
                if _rects_overlap(rect_a, rect_fixed):
                    check.overlap_count += 1
                    check.findings.append({
                        "kind": "OVERLAP_FIXED",
                        "subject": f"{ref_a}/{ref_fixed}",
                        "message": (
                            "Placed courtyard overlaps a footprint that is "
                            "not being placed."
                        ),
                    })

    # Routing estimate: Manhattan distance between consecutive pads of a net.
    if nets:
        total = 0.0
        for _name, points in nets:
            for i in range(len(points) - 1):
                total += abs(points[i][0] - points[i + 1][0])
                total += abs(points[i][1] - points[i + 1][1])
        check.estimated_routing_mm = total

    # Status.
    if check.overlap_count > MAX_OVERLAP or check.outside_count > 0:
        check.status = LAYOUT_FAIL
    elif check.fill_ratio > DENSE_FILL_RATIO:
        check.status = LAYOUT_WARNING
        check.findings.append({
            "kind": "DENSE",
            "message": (
                f"Component courtyards cover {check.fill_ratio:.0%} of the "
                f"board; routing may be tight."
            ),
        })
    if check.spread_ratio > SPREAD_RATIO:
        if check.status == LAYOUT_PASS:
            check.status = LAYOUT_WARNING
        check.findings.append({
            "kind": "SPREAD",
            "message": (
                f"Mean component distance from the board centre is "
                f"{check.mean_distance_mm:.1f} mm "
                f"({check.spread_ratio:.0%} of the diagonal); the layout is "
                f"spread out."
            ),
        })
    return check
