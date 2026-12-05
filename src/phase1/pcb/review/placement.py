"""Footprint and placement checker (M13.3).

Checks board boundary, courtyard overlap, component-to-edge clearance and
locked state. Copper, courtyard, fabrication and silkscreen clearances are
kept separate; one clearance value is never reused for all checks.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_PLACEMENT,
    ERROR,
    FAIL,
    INFO,
    NEEDS_REVIEW,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_GEOMETRY,
)


def _courtyard_rect(fp: dict) -> tuple[float, float, float, float] | None:
    """Return (x, y, w, h) of the courtyard when available."""
    x = fp.get("courtyard_x_mm")
    y = fp.get("courtyard_y_mm")
    w = fp.get("courtyard_w_mm")
    h = fp.get("courtyard_h_mm")
    if None in (x, y, w, h):
        return None
    return (float(x), float(y), float(w), float(h))


def _overlap(a: tuple[float, float, float, float],
             b: tuple[float, float, float, float]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def check_board_boundary(model, collector: PCBFindingCollector) -> None:
    """Footprints must lie inside the board outline."""
    board = model.board
    if not board.get("width_mm"):
        collector.add(
            rule_id="PLC-001",
            category=CAT_PLACEMENT,
            severity=INFO,
            status=NEEDS_REVIEW,
            description="Board outline not available; boundary check skipped.",
            subject="board",
            rationale="No board outline was extracted.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.0,
        )
        return

    x0 = float(board.get("x_mm", 0.0))
    y0 = float(board.get("y_mm", 0.0))
    x1 = x0 + float(board.get("width_mm", 0.0))
    y1 = y0 + float(board.get("height_mm", 0.0))

    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        rect = _courtyard_rect(fp)
        if rect is None:
            cx = float(fp.get("x_mm", 0.0))
            cy = float(fp.get("y_mm", 0.0))
            inside = x0 <= cx <= x1 and y0 <= cy <= y1
        else:
            rx, ry, rw, rh = rect
            inside = rx >= x0 and ry >= y0 and rx + rw <= x1 and ry + rh <= y1
        if inside:
            continue
        collector.add(
            rule_id="PLC-002",
            category=CAT_PLACEMENT,
            severity=ERROR,
            status=FAIL,
            description=f"Footprint {reference} lies outside the board outline.",
            subject=reference,
            component=reference,
            footprint=str(fp.get("fpid", "")),
            coordinates={"x_mm": fp.get("x_mm"), "y_mm": fp.get("y_mm")},
            evidence=[f"Board {x0:.2f},{y0:.2f} to {x1:.2f},{y1:.2f} mm"],
            rationale="A footprint outside the outline cannot be manufactured.",
            recommended_action="Move the footprint inside the board.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.95,
        )


def check_courtyard_overlap(model, collector: PCBFindingCollector) -> None:
    """Courtyards of different footprints must not overlap."""
    rects = []
    for fp in model.footprints:
        rect = _courtyard_rect(fp)
        if rect is not None:
            rects.append((str(fp.get("reference", "")), rect))

    for i, (ref_a, rect_a) in enumerate(rects):
        for ref_b, rect_b in rects[i + 1:]:
            if not _overlap(rect_a, rect_b):
                continue
            collector.add(
                rule_id="PLC-003",
                category=CAT_PLACEMENT,
                severity=ERROR,
                status=FAIL,
                description=f"Courtyard overlap between {ref_a} and {ref_b}.",
                subject=f"{ref_a}/{ref_b}",
                component=ref_a,
                evidence=[f"{ref_a} courtyard {rect_a}", f"{ref_b} courtyard {rect_b}"],
                rationale="Overlapping courtyards mean the parts cannot be placed.",
                recommended_action="Separate the two footprints.",
                verification_method=VERIFY_GEOMETRY,
                provenance="pcbnew",
                confidence=0.9,
            )


def check_edge_clearance(model, collector: PCBFindingCollector) -> None:
    """Courtyards should keep the configured edge clearance."""
    board = model.board
    clearance = model.design_settings.copper_edge_clearance_mm
    if not board.get("width_mm") or clearance is None or clearance <= 0:
        collector.add(
            rule_id="PLC-004",
            category=CAT_PLACEMENT,
            severity=INFO,
            status=STATUS_INFO,
            description="Edge clearance check skipped: no clearance configured.",
            subject="board",
            rationale="Copper edge clearance is zero or not configured.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.0,
        )
        return

    x0 = float(board.get("x_mm", 0.0))
    y0 = float(board.get("y_mm", 0.0))
    x1 = x0 + float(board.get("width_mm", 0.0))
    y1 = y0 + float(board.get("height_mm", 0.0))

    for fp in model.footprints:
        rect = _courtyard_rect(fp)
        if rect is None:
            continue
        reference = str(fp.get("reference", ""))
        rx, ry, rw, rh = rect
        margin = min(rx - x0, ry - y0, x1 - (rx + rw), y1 - (ry + rh))
        if margin >= clearance:
            continue
        collector.add(
            rule_id="PLC-005",
            category=CAT_PLACEMENT,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"{reference} is {margin:.2f} mm from the board edge "
                f"(required {clearance:.2f} mm)."
            ),
            subject=reference,
            component=reference,
            coordinates={"x_mm": fp.get("x_mm"), "y_mm": fp.get("y_mm")},
            evidence=[f"margin {margin:.3f} mm", f"required {clearance:.3f} mm"],
            rationale="A part too close to the edge is hard to assemble.",
            recommended_action="Move the footprint away from the edge.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.8,
        )


def check_locked_state(model, collector: PCBFindingCollector) -> None:
    """Report locked footprints so a later placement step never moves them."""
    locked = [
        str(fp.get("reference", ""))
        for fp in model.footprints if fp.get("locked")
    ]
    if not locked:
        return
    collector.add(
        rule_id="PLC-006",
        category=CAT_PLACEMENT,
        severity=INFO,
        status=STATUS_INFO,
        description=f"{len(locked)} locked footprint(s) must not be moved.",
        subject="locked",
        evidence=sorted(locked),
        rationale="Locked footprints are fixed by the designer.",
        recommended_action="Keep locked footprints in place.",
        verification_method=VERIFY_GEOMETRY,
        provenance="pcbnew",
        confidence=1.0,
    )


def run_placement_review(model, collector: PCBFindingCollector) -> None:
    """Run all placement checks."""
    check_board_boundary(model, collector)
    check_courtyard_overlap(model, collector)
    check_edge_clearance(model, collector)
    check_locked_state(model, collector)
