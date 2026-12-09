"""Polygon geometry for the advanced routing engine (M23).

Point-in-polygon, polygon bounding box, edge distance and circle clearance.
Pure functions over lists of (x_mm, y_mm) points, so the whole module is
tested without KiCad.

A polygon is a list of points in board-frame millimetres. The first and last
point may be the same; the functions treat the polygon as closed either way.
"""
from __future__ import annotations

import math

Point = tuple[float, float]
Polygon = list[Point]


def close_polygon(points: Polygon) -> Polygon:
    """Return the polygon with the first point repeated at the end."""
    if not points:
        return []
    if points[0] == points[-1]:
        return list(points)
    return list(points) + [points[0]]


def polygon_bbox(points: Polygon) -> tuple[float, float, float, float]:
    """Axis-aligned bounding box (x_min, y_min, x_max, y_max)."""
    if not points:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_polygon(x: float, y: float, points: Polygon) -> bool:
    """Ray casting point-in-polygon test.

    A point exactly on an edge counts as inside: a via on the zone boundary
    still touches the zone copper.
    """
    if len(points) < 3:
        return False
    # On-edge check first: ray casting is unreliable exactly on an edge.
    closed = close_polygon(points)
    for index in range(len(closed) - 1):
        if point_on_segment(x, y, closed[index], closed[index + 1]):
            return True

    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def point_on_segment(x: float, y: float, a: Point, b: Point,
                     tolerance: float = 1e-6) -> bool:
    """True when the point lies on the segment a-b."""
    ax, ay = a
    bx, by = b
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= tolerance:
        return abs(x - ax) <= tolerance and abs(y - ay) <= tolerance
    t = ((x - ax) * dx + (y - ay) * dy) / length_sq
    if t < -tolerance or t > 1.0 + tolerance:
        return False
    px = ax + t * dx
    py = ay + t * dy
    return abs(x - px) <= tolerance and abs(y - py) <= tolerance


def point_segment_distance(x: float, y: float, a: Point, b: Point) -> float:
    """Shortest distance from a point to the segment a-b."""
    ax, ay = a
    bx, by = b
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= 1e-12:
        return math.hypot(x - ax, y - ay)
    t = ((x - ax) * dx + (y - ay) * dy) / length_sq
    t = max(0.0, min(1.0, t))
    px = ax + t * dx
    py = ay + t * dy
    return math.hypot(x - px, y - py)


def point_polygon_edge_distance(x: float, y: float, points: Polygon) -> float:
    """Shortest distance from a point to the polygon boundary.

    Returns 0 when the point is on the boundary. A point inside the polygon
    gets the distance to the nearest edge, which is what a via needs to stay
    inside the zone by a margin.
    """
    if len(points) < 2:
        return float("inf")
    closed = close_polygon(points)
    best = float("inf")
    for index in range(len(closed) - 1):
        distance = point_segment_distance(
            x, y, closed[index], closed[index + 1]
        )
        if distance < best:
            best = distance
    return best


def circle_inside_polygon(
    x: float, y: float, radius: float, points: Polygon
) -> bool:
    """True when a circle of the given radius fits inside the polygon.

    The centre must be inside and at least ``radius`` from every edge.
    """
    if not point_in_polygon(x, y, points):
        return False
    return point_polygon_edge_distance(x, y, points) >= radius


def circle_clear_of_polygon(
    x: float, y: float, radius: float, points: Polygon
) -> bool:
    """True when a circle does not touch the polygon.

    Used for keepouts: the circle must stay ``radius`` away from the polygon.
    """
    return point_polygon_edge_distance(x, y, points) > radius


def polygon_area(points: Polygon) -> float:
    """Signed area of the polygon (shoelace formula)."""
    if len(points) < 3:
        return 0.0
    total = 0.0
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        total += (xj + xi) * (yj - yi)
        j = i
    return total / 2.0


def perimeter_points(
    points: Polygon,
    spacing_mm: float,
    inset_mm: float = 0.0,
) -> list[Point]:
    """Points along the polygon boundary at a fixed spacing.

    ``inset_mm`` moves the points inward from the boundary: the via centre
    must stay ``inset_mm`` inside the zone so the via copper stays inside.
    The inset is applied by moving each point toward the polygon centroid.
    """
    if len(points) < 3 or spacing_mm <= 0:
        return []
    closed = close_polygon(points)
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)

    result: list[Point] = []
    for index in range(len(closed) - 1):
        a = closed[index]
        b = closed[index + 1]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length <= 1e-9:
            continue
        steps = max(1, int(length / spacing_mm))
        for step in range(steps):
            t = step / steps
            x = a[0] + (b[0] - a[0]) * t
            y = a[1] + (b[1] - a[1]) * t
            if inset_mm > 0:
                dx = cx - x
                dy = cy - y
                distance = math.hypot(dx, dy)
                if distance > 1e-9:
                    x += dx / distance * inset_mm
                    y += dy / distance * inset_mm
            result.append((x, y))
    return result


def grid_points(
    bbox: tuple[float, float, float, float],
    spacing_mm: float,
    offset_mm: float = 0.0,
) -> list[Point]:
    """Points on a grid inside the bounding box."""
    if spacing_mm <= 0:
        return []
    x_min, y_min, x_max, y_max = bbox
    result: list[Point] = []
    y = y_min + offset_mm
    while y <= y_max:
        x = x_min + offset_mm
        while x <= x_max:
            result.append((x, y))
            x += spacing_mm
        y += spacing_mm
    return result
