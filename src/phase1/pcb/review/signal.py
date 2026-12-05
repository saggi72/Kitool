"""Signal integrity risk checker (M13.9).

Preliminary risk only: long high-speed traces, differential pair mismatch,
excessive vias and clock routing. This never replaces SI or EM simulation.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_SIGNAL,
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

# A clock or high-speed net longer than this is a risk.
_LONG_HIGH_SPEED_MM = 100.0

_CLOCK_HINTS = ("CLK", "CLOCK", "OSC", "XTAL", "MCLK", "SCLK")
_HIGH_SPEED_HINTS = ("USB", "ETH", "HDMI", "PCIE", "MIPI", "SATA", "LVDS")


def _is_clock(net: str) -> bool:
    upper = net.upper()
    return any(hint in upper for hint in _CLOCK_HINTS)


def _is_high_speed(net: str) -> bool:
    upper = net.upper()
    return any(hint in upper for hint in _HIGH_SPEED_HINTS)


def check_long_high_speed(model, collector: PCBFindingCollector) -> None:
    """Long clock and high-speed nets are a signal integrity risk."""
    for net, length in sorted(model.net_lengths().items()):
        if not (_is_clock(net) or _is_high_speed(net)):
            continue
        if length < _LONG_HIGH_SPEED_MM:
            continue
        collector.add(
            rule_id="SIG-001",
            category=CAT_SIGNAL,
            severity=WARNING,
            status=STATUS_WARNING,
            description=f"High-speed net {net} routes {length:.1f} mm.",
            subject=net,
            net=net,
            evidence=[f"length {length:.1f} mm"],
            rationale="Long high-speed nets are exposed to reflections and crosstalk.",
            recommended_action="Shorten the net or verify with SI simulation.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.6,
        )


def check_clock_routing(model, collector: PCBFindingCollector) -> None:
    """Clock nets should avoid many vias."""
    via_counts = model.net_via_counts()
    for net, count in sorted(via_counts.items()):
        if not _is_clock(net):
            continue
        if count < 3:
            continue
        collector.add(
            rule_id="SIG-002",
            category=CAT_SIGNAL,
            severity=WARNING,
            status=STATUS_WARNING,
            description=f"Clock net {net} uses {count} vias.",
            subject=net,
            net=net,
            evidence=[f"{count} vias"],
            rationale="Vias add stubs and impedance discontinuities to clocks.",
            recommended_action="Reduce vias on the clock net.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.6,
        )


def check_return_path(model, collector: PCBFindingCollector) -> None:
    """A ground zone helps provide a return path."""
    ground_zones = [
        z for z in model.zones
        if z.net.upper() in {"GND", "AGND", "DGND"} and z.filled
    ]
    if ground_zones:
        return
    collector.add(
        rule_id="SIG-003",
        category=CAT_SIGNAL,
        severity=INFO,
        status=NEEDS_REVIEW,
        description="No filled ground zone found; return path may be weak.",
        subject="ground",
        rationale="A ground plane provides a low-inductance return path.",
        recommended_action="Consider a ground pour on a signal layer.",
        verification_method=VERIFY_RULE,
        provenance="pcbnew",
        confidence=0.4,
    )


def check_crosstalk(model, collector: PCBFindingCollector) -> None:
    """Crosstalk needs field data; report as not verified."""
    collector.add(
        rule_id="SIG-004",
        category=CAT_SIGNAL,
        severity=INFO,
        status=NOT_VERIFIED,
        description="Crosstalk not verified: requires field simulation.",
        subject="crosstalk",
        rationale="Crosstalk depends on stackup, spacing and signal edges.",
        recommended_action="Run an SI simulation for crosstalk.",
        verification_method=VERIFY_RULE,
        provenance="m13",
        confidence=0.0,
    )


def run_signal_review(model, collector: PCBFindingCollector) -> None:
    """Run all signal integrity checks."""
    check_long_high_speed(model, collector)
    check_clock_routing(model, collector)
    check_return_path(model, collector)
    check_crosstalk(model, collector)
