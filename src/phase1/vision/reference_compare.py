"""Reference layout comparison (M24.7).

Compares the current component placement to a reference layout. The
comparison is geometric: it measures the position deviation of every
component, not the pixel similarity of two images.

The reference comes from a known-good board or a KiCad board file. A
component that the current layout lacks is MISSING; a component that the
reference lacks is EXTRA. The comparison never forces a match: a
component without a reference counterpart is reported, not guessed.
"""
from __future__ import annotations

import math

from .models import (
    FAIL,
    NOT_VERIFIED,
    PASS,
    WARNING,
    LayoutComparisonResult,
    LayoutDeviation,
    ReferenceLayout,
)

# A component within this distance of the reference is in place.
MAX_DEVIATION_MM = 2.0

# A component beyond this distance is a clear FAIL.
FAIL_DEVIATION_MM = 5.0


def reference_from_model(model, name: str = "", source: str = "") -> ReferenceLayout:
    """Build a reference layout from a PCB model.

    The model is the authoritative KiCad data: the reference layout is the
    expected placement, so the comparison measures the image against it.
    """
    components: dict = {}
    for fp in getattr(model, "footprints", []) or []:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        x = fp.get("x_mm")
        y = fp.get("y_mm")
        if x is None or y is None:
            continue
        components[reference] = {"x_mm": float(x), "y_mm": float(y)}

    board_width = 0.0
    board_height = 0.0
    board = getattr(model, "board", None)
    if board is not None:
        board_width = float(getattr(board, "width_mm", 0.0) or 0.0)
        board_height = float(getattr(board, "height_mm", 0.0) or 0.0)

    return ReferenceLayout(
        name=name or "reference",
        source=source,
        components=components,
        board_width_mm=board_width,
        board_height_mm=board_height,
        status="SUGGESTED" if components else NOT_VERIFIED,
    )


def compare_layouts(
    current: dict,
    reference: ReferenceLayout,
    max_deviation_mm: float = MAX_DEVIATION_MM,
    fail_deviation_mm: float = FAIL_DEVIATION_MM,
) -> LayoutComparisonResult:
    """Compare the current component centres to the reference.

    ``current`` maps a reference designator to ``{"x_mm", "y_mm"}``.
    Every component present in both is measured; a component only in the
    current layout is EXTRA; a component only in the reference is MISSING.
    """
    result = LayoutComparisonResult(reference_name=reference.name)
    if not current or not reference.components:
        result.status = NOT_VERIFIED
        return result

    distances: list[float] = []
    for ref, position in sorted(current.items()):
        expected = reference.components.get(ref)
        if expected is None:
            result.extra.append(ref)
            continue
        x = float(position.get("x_mm", 0.0))
        y = float(position.get("y_mm", 0.0))
        ex = float(expected.get("x_mm", 0.0))
        ey = float(expected.get("y_mm", 0.0))
        distance = math.hypot(x - ex, y - ey)
        distances.append(distance)
        if distance <= max_deviation_mm:
            status = PASS
        elif distance <= fail_deviation_mm:
            status = WARNING
        else:
            status = FAIL
        result.deviations.append(LayoutDeviation(
            reference=ref,
            x_mm=x, y_mm=y,
            reference_x_mm=ex, reference_y_mm=ey,
            distance_mm=distance,
            status=status,
        ))

    for ref in sorted(reference.components):
        if ref not in current:
            result.missing.append(ref)

    result.matched_count = len(result.deviations)
    if distances:
        result.max_deviation_mm = max(distances)
        result.mean_deviation_mm = sum(distances) / len(distances)

    if result.missing or result.extra:
        result.status = FAIL
    elif any(d.status == FAIL for d in result.deviations):
        result.status = FAIL
    elif any(d.status == WARNING for d in result.deviations):
        result.status = WARNING
    elif result.deviations:
        result.status = PASS
    else:
        result.status = NOT_VERIFIED
    return result


def current_from_matches(match_result, detections=None) -> dict:
    """Build the current layout from the Phase 4 matches.

    Only MATCHED and PARTIALLY_MATCHED detections have a reference; an
    UNMATCHED detection has no designator and cannot enter the layout.
    The position comes from the detection centre, looked up by detection
    id when the detections are given.
    """
    by_id: dict = {}
    for detection in detections or []:
        by_id[detection.detection_id] = (
            detection.x_mm + detection.width_mm / 2.0,
            detection.y_mm + detection.height_mm / 2.0,
        )
    current: dict = {}
    for match in getattr(match_result, "matches", []) or []:
        if not match.reference:
            continue
        if match.status not in ("MATCHED", "PARTIALLY_MATCHED"):
            continue
        centre = by_id.get(match.detection_id)
        if centre is None:
            continue
        current[match.reference] = {"x_mm": centre[0], "y_mm": centre[1]}
    return current
