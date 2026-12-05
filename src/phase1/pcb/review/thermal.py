"""Thermal layout checker (M13.6).

Geometric thermal risk only: power component density, spacing between heat
sources and copper area. Junction temperature is never claimed without a
thermal model and boundary conditions.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_THERMAL,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_GEOMETRY,
    VERIFY_RULE,
)

# Reference prefixes that usually dissipate power.
_POWER_PREFIXES = ("Q", "D", "U", "L")

# Minimum spacing between two power parts before a warning.
_MIN_POWER_SPACING_MM = 5.0


def _power_footprints(model) -> list[dict]:
    result = []
    for fp in model.footprints:
        reference = str(fp.get("reference", "")).upper()
        if reference.startswith(_POWER_PREFIXES):
            result.append(fp)
    return result


def check_power_density(model, collector: PCBFindingCollector) -> None:
    """Report the density of power components."""
    power = _power_footprints(model)
    if not power:
        return
    board = model.board
    area = float(board.get("width_mm", 0.0)) * float(board.get("height_mm", 0.0))
    if area <= 0:
        collector.add(
            rule_id="THM-001",
            category=CAT_THERMAL,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Thermal density not verified: board area unknown.",
            subject="board",
            rationale="No board outline was extracted.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.0,
        )
        return
    density = len(power) / (area / 100.0)  # parts per 100 mm2
    collector.add(
        rule_id="THM-002",
        category=CAT_THERMAL,
        severity=INFO,
        status=STATUS_INFO,
        description=(
            f"{len(power)} power components over {area:.0f} mm2 "
            f"({density:.2f} per 100 mm2)."
        ),
        subject="density",
        evidence=[f"{len(power)} power parts", f"{area:.1f} mm2"],
        rationale="Geometric thermal density indicator.",
        recommended_action="Confirm thermal performance with a simulation.",
        verification_method=VERIFY_GEOMETRY,
        provenance="pcbnew",
        confidence=0.5,
    )


def check_power_spacing(model, collector: PCBFindingCollector) -> None:
    """Power components should not be packed too tightly."""
    power = _power_footprints(model)
    positions = [
        (str(fp.get("reference", "")),
         float(fp.get("x_mm", 0.0)), float(fp.get("y_mm", 0.0)))
        for fp in power
    ]
    for i, (ref_a, ax, ay) in enumerate(positions):
        for ref_b, bx, by in positions[i + 1:]:
            distance = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
            if distance >= _MIN_POWER_SPACING_MM:
                continue
            collector.add(
                rule_id="THM-003",
                category=CAT_THERMAL,
                severity=WARNING,
                status=STATUS_WARNING,
                description=(
                    f"Power components {ref_a} and {ref_b} are only "
                    f"{distance:.1f} mm apart."
                ),
                subject=f"{ref_a}/{ref_b}",
                component=ref_a,
                coordinates={"x_mm": ax, "y_mm": ay},
                evidence=[f"distance {distance:.2f} mm"],
                rationale="Two heat sources close together raise local temperature.",
                recommended_action="Separate the power components or add copper.",
                verification_method=VERIFY_GEOMETRY,
                provenance="pcbnew",
                confidence=0.6,
            )


def check_thermal_copper(model, collector: PCBFindingCollector) -> None:
    """Copper zones help spread heat; report when none exist."""
    if model.zones:
        return
    collector.add(
        rule_id="THM-004",
        category=CAT_THERMAL,
        severity=INFO,
        status=NEEDS_REVIEW,
        description="No copper zones found; thermal spreading may be limited.",
        subject="zones",
        rationale="Copper zones spread heat across the board.",
        recommended_action="Consider copper pours for thermal spreading.",
        verification_method=VERIFY_RULE,
        provenance="pcbnew",
        confidence=0.4,
    )


def check_junction_temperature(model, collector: PCBFindingCollector) -> None:
    """Junction temperature is never claimed without a thermal model."""
    collector.add(
        rule_id="THM-005",
        category=CAT_THERMAL,
        severity=INFO,
        status=NOT_VERIFIED,
        description="Junction temperature not verified: no thermal model.",
        subject="junction",
        rationale="A thermal model and boundary conditions are required.",
        recommended_action="Run a thermal simulation for junction temperature.",
        verification_method=VERIFY_RULE,
        provenance="m13",
        confidence=0.0,
    )


def run_thermal_review(model, collector: PCBFindingCollector) -> None:
    """Run all thermal layout checks."""
    check_power_density(model, collector)
    check_power_spacing(model, collector)
    check_thermal_copper(model, collector)
    check_junction_temperature(model, collector)
