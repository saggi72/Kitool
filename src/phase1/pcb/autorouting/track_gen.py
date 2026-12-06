"""Track geometry generator (M15.8).

Converts a path into track segments and vias. Points are simplified and
snapped to 45-degree directions where possible. Track width always comes from
the net class; it is never reduced to finish a route.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import RoutingNet, RoutingSegment, RoutingVia

# Maximum deviation before a point is dropped, in mm.
_SIMPLIFY_TOLERANCE_MM = 0.01


@dataclass
class TrackGeometry:
    net: str
    segments: list[RoutingSegment] = field(default_factory=list)
    vias: list[RoutingVia] = field(default_factory=list)
    status: str = "GENERATED"
    reason: str = ""

    @property
    def length_mm(self) -> float:
        return sum(s.length_mm for s in self.segments)

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "status": self.status,
            "segment_count": len(self.segments),
            "via_count": len(self.vias),
            "length_mm": round(self.length_mm, 3),
            "reason": self.reason,
            "segments": [s.to_dict() for s in self.segments],
            "vias": [v.to_dict() for v in self.vias],
        }


def _simplify(points: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Drop points that lie on a straight line between their neighbours."""
    if len(points) <= 2:
        return points
    simplified = [points[0]]
    for i in range(1, len(points) - 1):
        prev = simplified[-1]
        current = points[i]
        nxt = points[i + 1]
        if current[2] != prev[2] or current[2] != nxt[2]:
            simplified.append(current)
            continue
        # Cross product of the two direction vectors.
        cross = (
            (current[0] - prev[0]) * (nxt[1] - current[1])
            - (current[1] - prev[1]) * (nxt[0] - current[0])
        )
        if abs(cross) > _SIMPLIFY_TOLERANCE_MM:
            simplified.append(current)
    simplified.append(points[-1])
    return simplified


def _elbow_45(start: tuple[float, float],
              end: tuple[float, float]) -> tuple[float, float] | None:
    """Intermediate point that makes start -> elbow -> end two 45-degree legs.

    The end point is never moved, so the track still lands on its pad.
    """
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    if dx == 0 or dy == 0 or abs(dx) == abs(dy):
        return None
    if abs(dx) > abs(dy):
        return (end[0] - (1 if dx >= 0 else -1) * abs(dy), start[1])
    return (start[0], end[1] - (1 if dy >= 0 else -1) * abs(dx))


def generate_tracks(
    net: RoutingNet,
    points: list[tuple[float, float, str]],
    snap_45: bool = True,
    start_pad: tuple[float, float] | None = None,
    end_pad: tuple[float, float] | None = None,
) -> TrackGeometry:
    """Generate track segments and vias from a path.

    ``start_pad`` and ``end_pad`` are the real pad centres. The path runs on
    grid points, so the first and last points can sit a fraction of a step
    away from the pad; the extra segments connect the pad centre to the first
    and last grid points, so the track really lands on the pad.
    """
    geometry = TrackGeometry(net=net.name)
    if len(points) < 2:
        geometry.status = "FAILED"
        geometry.reason = "Path has fewer than two points."
        return geometry

    simplified = _simplify(points)
    seen_vias: set[tuple[float, float]] = set()

    # Connect the real pad centre to the first grid point.
    if start_pad is not None:
        first = simplified[0]
        dx = start_pad[0] - first[0]
        dy = start_pad[1] - first[1]
        if abs(dx) > 1e-9 or abs(dy) > 1e-9:
            simplified = [
                (start_pad[0], start_pad[1], first[2])
            ] + simplified

    for i in range(len(simplified) - 1):
        start = simplified[i]
        end = simplified[i + 1]

        if start[2] != end[2]:
            # Layer change: place a via at the start point. Two layer changes
            # at the same point would drill two holes in one place, so a via is
            # only added once per point.
            key = (round(start[0], 6), round(start[1], 6))
            if key in seen_vias:
                continue
            seen_vias.add(key)
            geometry.vias.append(RoutingVia(
                net=net.name,
                x_mm=start[0],
                y_mm=start[1],
                diameter_mm=net.via_diameter_mm,
                drill_mm=net.via_drill_mm,
                from_layer=start[2],
                to_layer=end[2],
            ))
            continue

        start_xy = (start[0], start[1])
        end_xy = (end[0], end[1])
        if snap_45:
            elbow = _elbow_45(start_xy, end_xy)
            # Skip an elbow that lands on the start point: it would create a
            # zero-length track.
            if elbow is not None and (
                abs(elbow[0] - start_xy[0]) > 1e-9
                or abs(elbow[1] - start_xy[1]) > 1e-9
            ):
                geometry.segments.append(RoutingSegment(
                    net=net.name,
                    layer=start[2],
                    start_x_mm=start_xy[0],
                    start_y_mm=start_xy[1],
                    end_x_mm=elbow[0],
                    end_y_mm=elbow[1],
                    width_mm=net.track_width_mm,
                ))
                start_xy = elbow
        if abs(end_xy[0] - start_xy[0]) < 1e-9 and abs(end_xy[1] - start_xy[1]) < 1e-9:
            continue
        geometry.segments.append(RoutingSegment(
            net=net.name,
            layer=start[2],
            start_x_mm=start_xy[0],
            start_y_mm=start_xy[1],
            end_x_mm=end_xy[0],
            end_y_mm=end_xy[1],
            width_mm=net.track_width_mm,
        ))

    # Connect the last grid point to the real pad centre.
    if end_pad is not None and geometry.segments:
        last = geometry.segments[-1]
        dx = end_pad[0] - last.end_x_mm
        dy = end_pad[1] - last.end_y_mm
        if abs(dx) > 1e-9 or abs(dy) > 1e-9:
            geometry.segments.append(RoutingSegment(
                net=net.name,
                layer=last.layer,
                start_x_mm=last.end_x_mm,
                start_y_mm=last.end_y_mm,
                end_x_mm=end_pad[0],
                end_y_mm=end_pad[1],
                width_mm=net.track_width_mm,
            ))

    if not geometry.segments and not geometry.vias:
        geometry.status = "FAILED"
        geometry.reason = "No geometry generated."
    return geometry
