"""Functional zone compliance checker (M13.4).

Uses the M12 functional zones to check whether components sit in their
intended zone, whether related groups are scattered and whether analog parts
are separated from switching power. Zone rules are engineering criteria, not
DRC: violations are classified as HARD, SOFT, RECOMMENDATION or NOT_VERIFIED.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_ZONE,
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

HARD_VIOLATION = "HARD_VIOLATION"
SOFT_VIOLATION = "SOFT_VIOLATION"
RECOMMENDATION = "RECOMMENDATION"


def _zone_members(zones) -> dict[str, str]:
    """Reference -> primary zone id."""
    members: dict[str, str] = {}
    for zone in zones:
        for ref in zone.components:
            members.setdefault(ref, zone.zone_id)
    return members


def check_zone_assignment(model, zones, collector: PCBFindingCollector) -> None:
    """Every placed component should belong to a functional zone."""
    if not zones:
        collector.add(
            rule_id="ZON-001",
            category=CAT_ZONE,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Functional zones not available; zone check skipped.",
            subject="zones",
            rationale="M12 zone data was not provided.",
            verification_method=VERIFY_RULE,
            provenance="m12",
            confidence=0.0,
        )
        return

    members = _zone_members(zones)
    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        if reference in members:
            continue
        collector.add(
            rule_id="ZON-002",
            category=CAT_ZONE,
            severity=WARNING,
            status=NEEDS_REVIEW,
            description=f"{reference} is not assigned to a functional zone.",
            subject=reference,
            component=reference,
            rationale="Unzoned components cannot be checked for placement intent.",
            recommended_action="Assign the component to a functional zone.",
            verification_method=VERIFY_RULE,
            provenance="m12",
            confidence=0.6,
        )


def check_group_scatter(model, groups, collector: PCBFindingCollector) -> None:
    """Critical groups should stay close together."""
    positions = {
        str(fp.get("reference", "")): (
            float(fp.get("x_mm", 0.0)), float(fp.get("y_mm", 0.0))
        )
        for fp in model.footprints
    }
    if not groups:
        return

    for group in groups:
        if group.criticality not in {"CRITICAL", "HIGH"}:
            continue
        points = [
            positions[ref] for ref in group.components if ref in positions
        ]
        if len(points) < 2:
            continue
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        spread = max(max(xs) - min(xs), max(ys) - min(ys))
        # A critical group spread over more than 20 mm is suspicious.
        if spread <= 20.0:
            continue
        collector.add(
            rule_id="ZON-003",
            category=CAT_ZONE,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"Critical group {group.group_id} is spread over {spread:.1f} mm."
            ),
            subject=group.group_id,
            evidence=sorted(group.components),
            rationale="Critical groups should be placed close together.",
            recommended_action="Move the group members closer.",
            verification_method=VERIFY_RULE,
            provenance="m12",
            confidence=0.7,
        )


def check_analog_separation(model, zones, collector: PCBFindingCollector) -> None:
    """Analog parts should not sit inside the switching power area."""
    if not zones:
        return
    zone_by_id = {z.zone_id: z for z in zones}
    analog = zone_by_id.get("ANALOG_SENSOR")
    power = zone_by_id.get("POWER_CONVERSION")
    if analog is None or power is None:
        return
    if not analog.components or not power.components:
        return

    positions = {
        str(fp.get("reference", "")): (
            float(fp.get("x_mm", 0.0)), float(fp.get("y_mm", 0.0))
        )
        for fp in model.footprints
    }
    power_points = [
        positions[ref] for ref in power.components if ref in positions
    ]
    if not power_points:
        return
    px = sum(p[0] for p in power_points) / len(power_points)
    py = sum(p[1] for p in power_points) / len(power_points)

    for ref in analog.components:
        if ref not in positions:
            continue
        ax, ay = positions[ref]
        distance = ((ax - px) ** 2 + (ay - py) ** 2) ** 0.5
        if distance > 15.0:
            continue
        collector.add(
            rule_id="ZON-004",
            category=CAT_ZONE,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"Analog component {ref} is {distance:.1f} mm from the "
                "switching power area."
            ),
            subject=ref,
            component=ref,
            coordinates={"x_mm": ax, "y_mm": ay},
            evidence=[f"power centre {px:.1f},{py:.1f} mm"],
            rationale="Analog circuits are sensitive to switching noise.",
            recommended_action="Move the analog part away from the power stage.",
            verification_method=VERIFY_RULE,
            provenance="m12",
            confidence=0.6,
        )


def _board_dict(board) -> dict:
    """Accept a BoardGeometry object or a plain dict."""
    if board is None:
        return {}
    if isinstance(board, dict):
        return board
    if hasattr(board, "to_dict"):
        return board.to_dict()
    return {}


def check_connector_edges(model, board, collector: PCBFindingCollector) -> None:
    """Connectors should sit near a board edge."""
    board = _board_dict(board)
    if not board.get("width_mm"):
        return
    x0 = float(board.get("x_mm", 0.0))
    y0 = float(board.get("y_mm", 0.0))
    x1 = x0 + float(board.get("width_mm", 0.0))
    y1 = y0 + float(board.get("height_mm", 0.0))

    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        if not reference.upper().startswith(("J", "P", "CN", "CON")):
            continue
        x = float(fp.get("x_mm", 0.0))
        y = float(fp.get("y_mm", 0.0))
        margin = min(x - x0, y - y0, x1 - x, y1 - y)
        if margin <= 10.0:
            continue
        collector.add(
            rule_id="ZON-005",
            category=CAT_ZONE,
            severity=INFO,
            status=STATUS_INFO,
            description=(
                f"Connector {reference} is {margin:.1f} mm from the nearest edge."
            ),
            subject=reference,
            component=reference,
            coordinates={"x_mm": x, "y_mm": y},
            rationale="Connectors are usually placed near a board edge.",
            recommended_action="Confirm the connector position is intentional.",
            verification_method=VERIFY_RULE,
            provenance="m12",
            confidence=0.5,
        )


def run_zone_review(model, zones, groups, board, collector: PCBFindingCollector) -> None:
    """Run all functional zone checks."""
    check_zone_assignment(model, zones, collector)
    check_group_scatter(model, groups, collector)
    check_analog_separation(model, zones, collector)
    check_connector_edges(model, board, collector)
