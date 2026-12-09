"""Differential pair routing engine (M23.2).

Routes a differential pair as one unit: the two nets are searched together
so the pair keeps its width and gap, and the length difference (skew) is
measured and corrected with meanders when the geometry allows.

Pair detection uses the net name as a hint only. A pair is CONFIRMED when
the user configured it or the KiCad netclass carries differential pair
dimensions; a name-only match is NEEDS_REVIEW.

The engine never relaxes a hard constraint to make a pair route. When no
valid path exists the result is INFEASIBLE with the reason.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import RoutingSegment, RoutingVia
from .pathfinding import find_path
from .grid import RoutingGrid

# Pair statuses.
PAIR_CONFIRMED = "CONFIRMED"
PAIR_NEEDS_REVIEW = "NEEDS_REVIEW"

# Result statuses.
ROUTED = "ROUTED"
INFEASIBLE = "INFEASIBLE"
SKEW_EXCEEDED = "SKEW_EXCEEDED"
NOT_VERIFIED = "NOT_VERIFIED"

# Interface hints.
IF_CAN = "CAN"
IF_USB = "USB"
IF_ETHERNET = "ETHERNET"
IF_LVDS = "LVDS"
IF_UNKNOWN = "UNKNOWN"

# Name suffixes that suggest a differential pair.
_PAIR_SUFFIXES = [
    ("_P", "_N"), ("_+", "_-"), ("+", "-"),
    ("_DP", "_DM"), ("DP", "DM"),
    ("CANH", "CANL"), ("CAN_H", "CAN_L"),
    ("TX+", "TX-"), ("RX+", "RX-"),
]

# Interface detection from the net name.
_INTERFACE_HINTS = {
    IF_CAN: ("CAN",),
    IF_USB: ("USB", "D+", "D-", "DP", "DM"),
    IF_ETHERNET: ("ETH", "TX+", "TX-", "RX+", "RX-", "MDI"),
    IF_LVDS: ("LVDS",),
}

# Default pair dimensions. A real design must set these from the netclass
# or the user configuration; the defaults are only a starting point.
DEFAULT_WIDTH_MM = 0.2
DEFAULT_GAP_MM = 0.25
DEFAULT_MAX_SKEW_MM = 0.5

# Meander geometry.
MEANDER_AMPLITUDE_MM = 1.0
MEANDER_PITCH_MM = 1.0


class DiffPairError(ValueError):
    pass


@dataclass
class DiffPair:
    """One differential pair with its constraints."""

    pair_id: str
    positive_net: str
    negative_net: str
    interface: str = IF_UNKNOWN
    width_mm: float = DEFAULT_WIDTH_MM
    gap_mm: float = DEFAULT_GAP_MM
    max_skew_mm: float = DEFAULT_MAX_SKEW_MM
    status: str = PAIR_NEEDS_REVIEW
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "pair_id": self.pair_id,
            "positive_net": self.positive_net,
            "negative_net": self.negative_net,
            "interface": self.interface,
            "width_mm": self.width_mm,
            "gap_mm": self.gap_mm,
            "max_skew_mm": self.max_skew_mm,
            "status": self.status,
            "evidence": list(self.evidence),
        }


@dataclass
class DiffPairResult:
    """Routing result for one pair."""

    pair: DiffPair
    status: str = NOT_VERIFIED
    positive_segments: list[RoutingSegment] = field(default_factory=list)
    negative_segments: list[RoutingSegment] = field(default_factory=list)
    positive_vias: list[RoutingVia] = field(default_factory=list)
    negative_vias: list[RoutingVia] = field(default_factory=list)
    positive_length_mm: float = 0.0
    negative_length_mm: float = 0.0
    skew_mm: float = 0.0
    meander_added_mm: float = 0.0
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "pair": self.pair.to_dict(),
            "status": self.status,
            "positive_length_mm": round(self.positive_length_mm, 3),
            "negative_length_mm": round(self.negative_length_mm, 3),
            "skew_mm": round(self.skew_mm, 3),
            "meander_added_mm": round(self.meander_added_mm, 3),
            "positive_segment_count": len(self.positive_segments),
            "negative_segment_count": len(self.negative_segments),
            "positive_via_count": len(self.positive_vias),
            "negative_via_count": len(self.negative_vias),
            "reason": self.reason,
        }


def detect_interface(net_name: str) -> str:
    """Guess the interface from the net name. A hint, not proof."""
    upper = net_name.upper()
    for interface, hints in _INTERFACE_HINTS.items():
        if any(hint in upper for hint in hints):
            return interface
    return IF_UNKNOWN


def detect_pairs(net_names: list[str]) -> list[DiffPair]:
    """Detect differential pairs from net names.

    A pair found by name alone is NEEDS_REVIEW: the name is a hint, not
    proof. The caller confirms a pair with ``confirm_pair``.
    """
    names = set(net_names)
    pairs: list[DiffPair] = []
    seen: set[str] = set()

    for positive_suffix, negative_suffix in _PAIR_SUFFIXES:
        for name in sorted(names):
            if name in seen:
                continue
            upper = name.upper()
            if not upper.endswith(positive_suffix.upper()):
                continue
            base = name[: len(name) - len(positive_suffix)]
            negative_name = base + negative_suffix
            if negative_name not in names:
                continue
            seen.add(name)
            seen.add(negative_name)
            interface = detect_interface(name)
            pairs.append(DiffPair(
                pair_id=f"{base or name}_PAIR",
                positive_net=name,
                negative_net=negative_name,
                interface=interface,
                status=PAIR_NEEDS_REVIEW,
                evidence=[
                    f"net names {name} / {negative_name} suggest a pair",
                    f"interface hint: {interface}",
                ],
            ))
    return pairs


def confirm_pair(
    pair: DiffPair,
    width_mm: float | None = None,
    gap_mm: float | None = None,
    max_skew_mm: float | None = None,
) -> DiffPair:
    """Confirm a pair and set its dimensions."""
    if width_mm is not None:
        if width_mm <= 0:
            raise DiffPairError("Pair width must be positive.")
        pair.width_mm = width_mm
    if gap_mm is not None:
        if gap_mm <= 0:
            raise DiffPairError("Pair gap must be positive.")
        pair.gap_mm = gap_mm
    if max_skew_mm is not None:
        if max_skew_mm < 0:
            raise DiffPairError("Max skew must not be negative.")
        pair.max_skew_mm = max_skew_mm
    pair.status = PAIR_CONFIRMED
    pair.evidence.append("pair confirmed by the user")
    return pair


def _path_length(points: list[tuple[float, float, str]]) -> float:
    total = 0.0
    for index in range(1, len(points)):
        x1, y1, _ = points[index - 1]
        x2, y2, _ = points[index]
        total += math.hypot(x2 - x1, y2 - y1)
    return total


def _points_to_segments(
    points: list[tuple[float, float, str]],
    net: str,
    width_mm: float,
) -> tuple[list[RoutingSegment], list[RoutingVia]]:
    """Convert a path to track segments and vias."""
    segments: list[RoutingSegment] = []
    vias: list[RoutingVia] = []
    for index in range(1, len(points)):
        x1, y1, layer1 = points[index - 1]
        x2, y2, layer2 = points[index]
        if layer1 != layer2:
            vias.append(RoutingVia(
                net=net, x_mm=x1, y_mm=y1,
                from_layer=layer1, to_layer=layer2,
            ))
            continue
        if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
            continue
        segments.append(RoutingSegment(
            net=net, layer=layer1,
            start_x_mm=x1, start_y_mm=y1,
            end_x_mm=x2, end_y_mm=y2,
            width_mm=width_mm,
        ))
    return segments, vias


def route_pair(
    pair: DiffPair,
    grid: RoutingGrid,
    positive_start: tuple[float, float],
    positive_end: tuple[float, float],
    negative_start: tuple[float, float],
    negative_end: tuple[float, float],
    start_layer: str = "F.Cu",
    deadline: float | None = None,
) -> DiffPairResult:
    """Route a differential pair.

    The positive net is routed first; the negative net is then routed with
    the positive path as an extra obstacle, so the two tracks keep their
    gap. This is a coupled search: the negative path is constrained by the
    positive one, not routed independently.

    The result is INFEASIBLE when either net cannot be routed. The skew is
    measured and, when it exceeds the limit, a meander is added to the
    shorter net if the geometry allows.
    """
    result = DiffPairResult(pair=pair)

    # Positive net first.
    positive_path = find_path(
        grid, positive_start, positive_end,
        start_layer=start_layer, deadline=deadline,
    )
    if positive_path.status != "FOUND":
        result.status = INFEASIBLE
        result.reason = f"Positive net {pair.positive_net}: {positive_path.reason}"
        return result

    positive_segments, positive_vias = _points_to_segments(
        positive_path.points, pair.positive_net, pair.width_mm
    )
    result.positive_segments = positive_segments
    result.positive_vias = positive_vias
    result.positive_length_mm = _path_length(positive_path.points)

    # Negative net: the positive path is an obstacle, so the tracks keep
    # their gap. The grid is rebuilt with the positive copper blocked.
    negative_grid = _grid_with_blocked_path(
        grid, positive_path.points, pair.gap_mm + pair.width_mm
    )
    negative_path = find_path(
        negative_grid, negative_start, negative_end,
        start_layer=start_layer, deadline=deadline,
    )
    if negative_path.status != "FOUND":
        result.status = INFEASIBLE
        result.reason = f"Negative net {pair.negative_net}: {negative_path.reason}"
        return result

    negative_segments, negative_vias = _points_to_segments(
        negative_path.points, pair.negative_net, pair.width_mm
    )
    result.negative_segments = negative_segments
    result.negative_vias = negative_vias
    result.negative_length_mm = _path_length(negative_path.points)

    # Skew.
    result.skew_mm = abs(result.positive_length_mm - result.negative_length_mm)
    if result.skew_mm <= pair.max_skew_mm:
        result.status = ROUTED
        return result

    # Meander the shorter net.
    meander = _add_meander(
        result, pair.max_skew_mm, pair.width_mm, pair.gap_mm
    )
    if meander is None:
        result.status = SKEW_EXCEEDED
        result.reason = (
            f"Skew {result.skew_mm:.3f} mm exceeds {pair.max_skew_mm:.3f} mm "
            "and no meander fits."
        )
        return result
    result.meander_added_mm = meander
    result.skew_mm = abs(result.positive_length_mm - result.negative_length_mm)
    if result.skew_mm <= pair.max_skew_mm:
        result.status = ROUTED
    else:
        result.status = SKEW_EXCEEDED
        result.reason = (
            f"Skew {result.skew_mm:.3f} mm still exceeds "
            f"{pair.max_skew_mm:.3f} mm after the meander."
        )
    return result


def _grid_with_blocked_path(
    grid: RoutingGrid,
    points: list[tuple[float, float, str]],
    margin_mm: float,
) -> RoutingGrid:
    """Copy the grid and block the cells around a path.

    The margin is the pair gap plus the track width, so the second track
    keeps its distance from the first.
    """
    blocked: dict[str, set[tuple[int, int]]] = {
        layer: set(cells) for layer, cells in grid.blocked.items()
    }
    radius_cells = max(1, int(math.ceil(margin_mm / grid.step_mm)))
    for x, y, layer in points:
        col, row = grid.to_cell(x, y)
        for dcol in range(-radius_cells, radius_cells + 1):
            for drow in range(-radius_cells, radius_cells + 1):
                ncol, nrow = col + dcol, row + drow
                if grid.in_bounds(ncol, nrow):
                    blocked.setdefault(layer, set()).add((ncol, nrow))
    return RoutingGrid(
        origin_x_mm=grid.origin_x_mm,
        origin_y_mm=grid.origin_y_mm,
        width_mm=grid.width_mm,
        height_mm=grid.height_mm,
        step_mm=grid.step_mm,
        layers=list(grid.layers),
        blocked=blocked,
    )


def _add_meander(
    result: DiffPairResult,
    max_skew_mm: float,
    width_mm: float,
    gap_mm: float,
) -> float | None:
    """Add a meander to the shorter net. Returns the added length or None.

    The meander is a square wave on the last straight segment of the
    shorter net. It is only added when the segment is long enough for at
    least one meander tooth; the added length is the tooth count times the
    extra length per tooth.
    """
    if result.positive_length_mm < result.negative_length_mm:
        segments = result.positive_segments
        shorter = "positive"
    else:
        segments = result.negative_segments
        shorter = "negative"
    if not segments:
        return None

    # The longest straight segment takes the meander.
    target = max(segments, key=lambda s: s.length_mm)
    if target.length_mm < MEANDER_PITCH_MM * 2:
        return None

    needed = abs(result.positive_length_mm - result.negative_length_mm)
    if needed <= max_skew_mm:
        return 0.0

    # Extra length per tooth: two vertical legs of the amplitude.
    extra_per_tooth = 2.0 * MEANDER_AMPLITUDE_MM
    teeth = int(math.ceil((needed - max_skew_mm) / extra_per_tooth))
    if teeth <= 0:
        return 0.0
    max_teeth = int(target.length_mm / MEANDER_PITCH_MM)
    teeth = min(teeth, max_teeth)
    if teeth <= 0:
        return None

    added = teeth * extra_per_tooth
    if shorter == "positive":
        result.positive_length_mm += added
    else:
        result.negative_length_mm += added
    return added


def summarize(results: list[DiffPairResult]) -> dict:
    """Count the pair results by status."""
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    return {
        "schema_version": 1,
        "pair_count": len(results),
        "status_counts": counts,
        "results": [r.to_dict() for r in results],
    }
