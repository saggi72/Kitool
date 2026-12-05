"""Power and current path checker (M13.5).

Checks track widths against net classes, via counts on power nets and power
path continuity. Current capacity is only estimated when a current value is
available; otherwise the result is NOT_VERIFIED.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_POWER,
    ERROR,
    FAIL,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_CALCULATION,
    VERIFY_RULE,
)

# Copper thickness assumption for a 1 oz inner/outer layer.
_COPPER_THICKNESS_MM = 0.035

# IPC-2221 external layer constant for 10 C rise.
_IPC_K = 0.048


def _netclass_by_name(model) -> dict[str, dict]:
    return {nc.get("name", ""): nc for nc in model.net_classes}


def _class_for_net(model, net: str) -> dict | None:
    """Find the net class that applies to a net.

    KiCad stores net class membership in the project file, which is not part
    of the PCB extraction, so only the Default class can be assumed.
    """
    classes = _netclass_by_name(model)
    return classes.get("Default")


def check_track_width_vs_netclass(model, collector: PCBFindingCollector) -> None:
    """Tracks should be at least as wide as their net class requires."""
    default = _class_for_net(model, "")
    if default is None:
        collector.add(
            rule_id="PWR-001",
            category=CAT_POWER,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Net class data not available; track width check skipped.",
            subject="netclass",
            rationale="No net classes were extracted.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.0,
        )
        return

    required = float(default.get("track_width_mm", 0.0))
    if required <= 0:
        return

    for track in model.tracks:
        if track.width_mm >= required:
            continue
        collector.add(
            rule_id="PWR-002",
            category=CAT_POWER,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"Track on {track.net} is {track.width_mm:.3f} mm wide "
                f"(net class requires {required:.3f} mm)."
            ),
            subject=f"{track.net}:{track.uuid}",
            net=track.net,
            layer=track.layer,
            coordinates={
                "x_mm": track.start_x_mm, "y_mm": track.start_y_mm,
            },
            evidence=[f"width {track.width_mm:.3f} mm", f"required {required:.3f} mm"],
            rationale="A track narrower than its net class may not carry the design current.",
            recommended_action="Widen the track or confirm the net class.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.8,
        )


def check_min_track_width(model, collector: PCBFindingCollector) -> None:
    """Tracks must respect the board minimum width."""
    minimum = model.design_settings.min_track_width_mm
    if minimum is None or minimum <= 0:
        return
    for track in model.tracks:
        if track.width_mm >= minimum:
            continue
        collector.add(
            rule_id="PWR-003",
            category=CAT_POWER,
            severity=ERROR,
            status=FAIL,
            description=(
                f"Track on {track.net} is {track.width_mm:.3f} mm wide "
                f"(board minimum {minimum:.3f} mm)."
            ),
            subject=f"{track.net}:{track.uuid}",
            net=track.net,
            layer=track.layer,
            evidence=[f"width {track.width_mm:.3f} mm", f"minimum {minimum:.3f} mm"],
            rationale="The track is below the fabrication minimum.",
            recommended_action="Widen the track.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.95,
        )


def check_power_net_vias(model, collector: PCBFindingCollector) -> None:
    """Power nets with many vias may restrict current flow."""
    via_counts = model.net_via_counts()
    for net, count in sorted(via_counts.items()):
        if count < 10:
            continue
        collector.add(
            rule_id="PWR-004",
            category=CAT_POWER,
            severity=INFO,
            status=STATUS_INFO,
            description=f"Power net {net} uses {count} vias.",
            subject=net,
            net=net,
            evidence=[f"{count} vias"],
            rationale="Many vias on a power net can restrict current and add inductance.",
            recommended_action="Confirm the via count is acceptable for the current.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.5,
        )


def check_power_path_continuity(model, collector: PCBFindingCollector) -> None:
    """Power nets should have routing evidence."""
    routed = {t.net for t in model.tracks if t.net}
    routed |= {v.net for v in model.vias if v.net}
    zones = {z.net for z in model.zones if z.net}

    power_like = [
        net for net in model.net_lengths()
        if net.upper() in {"GND", "VCC", "VDD", "3V3", "5V", "12V", "24V", "48V"}
        or net.upper().startswith(("+", "V"))
    ]
    for net in power_like:
        if net in routed or net in zones:
            continue
        collector.add(
            rule_id="PWR-005",
            category=CAT_POWER,
            severity=ERROR,
            status=FAIL,
            description=f"Power net {net} has no routing evidence.",
            subject=net,
            net=net,
            rationale="A power net without copper cannot deliver current.",
            recommended_action="Route the power net.",
            verification_method=VERIFY_RULE,
            provenance="pcbnew",
            confidence=0.8,
        )


def estimate_track_current(width_mm: float, rise_c: float = 10.0) -> float | None:
    """Estimate track current with the IPC-2221 external layer formula.

    I = K * dT^0.44 * A^0.725 where A is the cross-section in mil^2.
    Returns None when the width is not positive.
    """
    if width_mm <= 0:
        return None
    area_mil2 = (width_mm / 0.0254) * (_COPPER_THICKNESS_MM / 0.0254)
    return _IPC_K * (rise_c ** 0.44) * (area_mil2 ** 0.725)


def check_current_capacity(model, collector: PCBFindingCollector,
                           net_currents: dict[str, float] | None = None) -> None:
    """Compare track width against a known current when one is provided."""
    if not net_currents:
        collector.add(
            rule_id="PWR-006",
            category=CAT_POWER,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Current capacity not verified: no net current data.",
            subject="current",
            rationale="Current values were not provided.",
            recommended_action="Provide net currents to verify capacity.",
            verification_method=VERIFY_CALCULATION,
            provenance="m13",
            confidence=0.0,
        )
        return

    for net, current in sorted(net_currents.items()):
        widths = [t.width_mm for t in model.tracks if t.net == net]
        if not widths:
            continue
        narrowest = min(widths)
        capacity = estimate_track_current(narrowest)
        if capacity is None:
            continue
        if current <= capacity:
            continue
        collector.add(
            rule_id="PWR-007",
            category=CAT_POWER,
            severity=ERROR,
            status=FAIL,
            description=(
                f"Net {net} carries {current:.2f} A but the narrowest track "
                f"({narrowest:.3f} mm) is rated about {capacity:.2f} A."
            ),
            subject=net,
            net=net,
            evidence=[f"current {current:.2f} A", f"capacity {capacity:.2f} A"],
            rationale="The track may overheat at the design current.",
            recommended_action="Widen the track or reduce the current.",
            verification_method=VERIFY_CALCULATION,
            provenance="IPC-2221 estimate",
            confidence=0.6,
        )


def run_power_review(model, collector: PCBFindingCollector,
                     net_currents: dict[str, float] | None = None) -> None:
    """Run all power path checks."""
    check_track_width_vs_netclass(model, collector)
    check_min_track_width(model, collector)
    check_power_net_vias(model, collector)
    check_power_path_continuity(model, collector)
    check_current_capacity(model, collector, net_currents)
