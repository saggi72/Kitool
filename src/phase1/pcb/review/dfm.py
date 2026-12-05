"""DFM and manufacturing checker (M13.8).

Checks minimum track width, via size, drill, annular ring and copper-to-edge
clearance against the board design settings. Manufacturer limits are never
invented: only configured values are used.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_DFM,
    ERROR,
    FAIL,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_RULE,
)

# Minimum annular ring considered manufacturable by common fabs.
_MIN_ANNULAR_RING_MM = 0.05


def check_min_track(model, collector: PCBFindingCollector) -> None:
    """Tracks below the board minimum width."""
    minimum = model.design_settings.min_track_width_mm
    if minimum is None or minimum <= 0:
        collector.add(
            rule_id="DFM-001",
            category=CAT_DFM,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Minimum track width not configured.",
            subject="track",
            rationale="No board minimum track width was found.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.0,
        )
        return
    violations = [t for t in model.tracks if t.width_mm < minimum]
    if not violations:
        return
    collector.add(
        rule_id="DFM-002",
        category=CAT_DFM,
        severity=ERROR,
        status=FAIL,
        description=(
            f"{len(violations)} track(s) are narrower than the "
            f"{minimum:.3f} mm board minimum."
        ),
        subject="track",
        evidence=[f"{t.net} {t.width_mm:.3f} mm" for t in violations[:10]],
        rationale="Tracks below the fabrication minimum cannot be produced reliably.",
        recommended_action="Widen the tracks.",
        verification_method=VERIFY_RULE,
        provenance="pcbnew",
        confidence=0.95,
    )


def check_via_size(model, collector: PCBFindingCollector) -> None:
    """Vias below the board minimum size or drill."""
    min_size = model.design_settings.min_via_size_mm
    min_drill = model.design_settings.min_via_drill_mm
    if min_size is None and min_drill is None:
        collector.add(
            rule_id="DFM-003",
            category=CAT_DFM,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Minimum via size not configured.",
            subject="via",
            rationale="No board minimum via size was found.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.0,
        )
        return

    for via in model.vias:
        if min_size is not None and via.diameter_mm < min_size:
            collector.add(
                rule_id="DFM-004",
                category=CAT_DFM,
                severity=ERROR,
                status=FAIL,
                description=(
                    f"Via on {via.net} is {via.diameter_mm:.3f} mm "
                    f"(minimum {min_size:.3f} mm)."
                ),
                subject=f"{via.net}:{via.uuid}",
                net=via.net,
                coordinates={"x_mm": via.x_mm, "y_mm": via.y_mm},
                evidence=[f"diameter {via.diameter_mm:.3f} mm"],
                rationale="The via is below the fabrication minimum.",
                recommended_action="Increase the via size.",
                verification_method=VERIFY_RULE,
                provenance="pcbnew",
                confidence=0.95,
            )
        if min_drill is not None and via.drill_mm < min_drill:
            collector.add(
                rule_id="DFM-005",
                category=CAT_DFM,
                severity=ERROR,
                status=FAIL,
                description=(
                    f"Via drill on {via.net} is {via.drill_mm:.3f} mm "
                    f"(minimum {min_drill:.3f} mm)."
                ),
                subject=f"{via.net}:{via.uuid}",
                net=via.net,
                coordinates={"x_mm": via.x_mm, "y_mm": via.y_mm},
                evidence=[f"drill {via.drill_mm:.3f} mm"],
                rationale="The drill is below the fabrication minimum.",
                recommended_action="Increase the drill size.",
                verification_method=VERIFY_RULE,
                provenance="pcbnew",
                confidence=0.95,
            )


def check_annular_ring(model, collector: PCBFindingCollector) -> None:
    """Vias should keep a manufacturable annular ring."""
    for via in model.vias:
        ring = via.annular_ring_mm
        if ring >= _MIN_ANNULAR_RING_MM:
            continue
        collector.add(
            rule_id="DFM-006",
            category=CAT_DFM,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"Via on {via.net} has a {ring:.3f} mm annular ring "
                f"(recommended {_MIN_ANNULAR_RING_MM:.3f} mm)."
            ),
            subject=f"{via.net}:{via.uuid}",
            net=via.net,
            coordinates={"x_mm": via.x_mm, "y_mm": via.y_mm},
            evidence=[f"ring {ring:.3f} mm"],
            rationale="A thin annular ring can break during drilling.",
            recommended_action="Increase the via diameter or reduce the drill.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.8,
        )


def check_copper_edge(model, collector: PCBFindingCollector) -> None:
    """Copper should keep the configured edge clearance."""
    clearance = model.design_settings.copper_edge_clearance_mm
    board = model.board
    if clearance is None or clearance <= 0 or not board.get("width_mm"):
        collector.add(
            rule_id="DFM-007",
            category=CAT_DFM,
            severity=INFO,
            status=STATUS_INFO,
            description="Copper-to-edge clearance not configured.",
            subject="edge",
            rationale="No copper edge clearance was found.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.0,
        )
        return

    x0 = float(board.get("x_mm", 0.0))
    y0 = float(board.get("y_mm", 0.0))
    x1 = x0 + float(board.get("width_mm", 0.0))
    y1 = y0 + float(board.get("height_mm", 0.0))

    for track in model.tracks:
        margin = min(
            track.start_x_mm - x0, track.start_y_mm - y0,
            x1 - track.start_x_mm, y1 - track.start_y_mm,
        )
        if margin >= clearance:
            continue
        collector.add(
            rule_id="DFM-008",
            category=CAT_DFM,
            severity=ERROR,
            status=FAIL,
            description=(
                f"Track on {track.net} is {margin:.3f} mm from the board edge "
                f"(required {clearance:.3f} mm)."
            ),
            subject=f"{track.net}:{track.uuid}",
            net=track.net,
            layer=track.layer,
            coordinates={"x_mm": track.start_x_mm, "y_mm": track.start_y_mm},
            evidence=[f"margin {margin:.3f} mm"],
            rationale="Copper too close to the edge can be exposed during routing.",
            recommended_action="Move the track away from the edge.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.9,
        )


def check_board_outline(model, collector: PCBFindingCollector) -> None:
    """The board must have an outline."""
    if model.board.get("width_mm"):
        return
    collector.add(
        rule_id="DFM-009",
        category=CAT_DFM,
        severity=ERROR,
        status=FAIL,
        description="Board outline is missing.",
        subject="outline",
        rationale="A board cannot be fabricated without an outline.",
        recommended_action="Draw the board outline on Edge.Cuts.",
        verification_method=VERIFY_RULE,
        provenance="pcbnew",
        confidence=1.0,
    )


def run_dfm_review(model, collector: PCBFindingCollector) -> None:
    """Run all DFM checks."""
    check_board_outline(model, collector)
    check_min_track(model, collector)
    check_via_size(model, collector)
    check_annular_ring(model, collector)
    check_copper_edge(model, collector)
