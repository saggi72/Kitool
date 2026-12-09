"""Track sizing review for M13 (M21.1).

Runs the IPC-2221B track sizing rules from ``pcb.track_sizing`` against the
PCB analysis model and turns every result into a PCB finding.

The rules keep their own IDs (TS-001..TS-006) and their own category
(TRACK_SIZING), so they never collide with the power review rules (PWR-xxx)
or the routing quality rules (RTG-xxx).

Missing data is reported as NOT_VERIFIED, never as PASS:

  - no net current data        -> TS-001 NOT_VERIFIED
  - no copper thickness        -> TS-001 NOT_VERIFIED (the width cannot be
                                  computed without a copper weight)
  - no net voltage data        -> TS-003 NOT_VERIFIED
  - no manufacturer via drill  -> TS-004 NOT_VERIFIED
  - no matched-length nets     -> TS-005 NOT_VERIFIED
  - no board minimum width     -> TS-006 NOT_VERIFIED
"""
from __future__ import annotations

from ..track_sizing import (
    COPPER_THICKNESS_MM,
    RoutingRuleResult,
    TrackInfo,
    ViaInfo,
    check_routing_rules,
)
from ..review.findings import (
    CAT_TRACK_SIZING,
    ERROR,
    FAIL,
    INFO,
    NOT_VERIFIED,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_CALCULATION,
    VERIFY_NONE,
)

# Rule ID prefix for this module. The track_sizing module uses RT-xxx
# internally; the review exposes them as TS-xxx so the two never collide.
_RULE_PREFIX = "TS-"

# Severity and status per track sizing rule.
_RULE_SEVERITY = {
    "RT-001": ERROR,      # track too narrow for its current
    "RT-002": WARNING,    # track below the net class minimum
    "RT-003": ERROR,      # clearance below the voltage spacing
    "RT-004": WARNING,    # via drill below the manufacturer minimum
    "RT-005": WARNING,    # length mismatch on a matched-length net
    "RT-006": WARNING,    # track below the board minimum
}

_RULE_STATUS = {
    "RT-001": FAIL,
    "RT-002": STATUS_WARNING,
    "RT-003": FAIL,
    "RT-004": STATUS_WARNING,
    "RT-005": STATUS_WARNING,
    "RT-006": STATUS_WARNING,
}

_RULE_RATIONALE = {
    "RT-001": "A track narrower than its current needs overheats.",
    "RT-002": "The net class width is the design minimum for this net.",
    "RT-003": "Too little spacing risks a voltage breakdown.",
    "RT-004": "A via drill below the manufacturer minimum cannot be made.",
    "RT-005": "A length mismatch degrades a matched-length signal.",
    "RT-006": "The board minimum width is a fabrication limit.",
}

_RULE_ACTION = {
    "RT-001": "Widen the track or reduce the current.",
    "RT-002": "Widen the track to the net class width.",
    "RT-003": "Increase the clearance or reduce the voltage.",
    "RT-004": "Use a larger via drill.",
    "RT-005": "Match the net length to its group.",
    "RT-006": "Widen the track to the board minimum.",
}


def copper_oz_from_thickness(thickness_mm: float | None) -> str | None:
    """Map a copper thickness in mm to the nearest standard weight.

    Returns None when the thickness is missing or does not match a standard
    weight within 20 percent, so the caller reports NOT_VERIFIED instead of
    guessing.
    """
    if thickness_mm is None or thickness_mm <= 0:
        return None
    best_name = None
    best_delta = None
    for name, standard_mm in COPPER_THICKNESS_MM.items():
        delta = abs(thickness_mm - standard_mm) / standard_mm
        if best_delta is None or delta < best_delta:
            best_name = name
            best_delta = delta
    if best_delta is None or best_delta > 0.20:
        return None
    return best_name


def _to_track_info(model) -> list[TrackInfo]:
    return [
        TrackInfo(
            net=track.net,
            width_mm=track.width_mm,
            length_mm=track.length_mm,
            layer=track.layer,
        )
        for track in model.tracks
    ]


def _to_via_info(model) -> list[ViaInfo]:
    return [
        ViaInfo(
            net=via.net,
            drill_mm=via.drill_mm,
            diameter_mm=via.diameter_mm,
        )
        for via in model.vias
    ]


def _finding_from_result(
    result: RoutingRuleResult,
    collector: PCBFindingCollector,
    copper_oz: str | None,
) -> None:
    """Turn one track sizing result into a PCB finding."""
    rule_id = _RULE_PREFIX + result.rule_id.split("-", 1)[-1]
    if result.status == "PASS":
        # A PASS is not a finding: the review reports problems and gaps.
        return
    if result.status == "FAIL":
        severity = _RULE_SEVERITY.get(result.rule_id, WARNING)
        status = _RULE_STATUS.get(result.rule_id, STATUS_WARNING)
        verification = VERIFY_CALCULATION
    else:
        severity = INFO
        status = NOT_VERIFIED
        verification = VERIFY_NONE

    evidence = [f"{key}: {value}" for key, value in result.evidence.items()]
    if copper_oz:
        evidence.append(f"copper: {copper_oz}")
    else:
        evidence.append("copper thickness: not available")

    collector.add(
        rule_id=rule_id,
        category=CAT_TRACK_SIZING,
        severity=severity,
        status=status,
        description=result.message,
        subject=result.subject,
        net=result.subject if result.rule_id in ("RT-001", "RT-002", "RT-003") else "",
        evidence=evidence,
        rationale=_RULE_RATIONALE.get(result.rule_id, ""),
        recommended_action=_RULE_ACTION.get(result.rule_id, ""),
        verification_method=verification,
        provenance="IPC-2221B",
        confidence=0.6 if result.status == "FAIL" else 0.0,
    )


def run_track_sizing_review(
    model,
    collector: PCBFindingCollector,
    net_currents: dict[str, float] | None = None,
    net_voltages: dict[str, float] | None = None,
    net_clearances: dict[str, float] | None = None,
    matched_length_nets: dict[str, float] | None = None,
    copper_oz: str | None = None,
    rise_c: float = 10.0,
    standard: str = "ipc2221",
) -> None:
    """Run the track sizing rules and add their findings to the collector.

    ``copper_oz`` overrides the copper weight read from the board stackup.
    When neither is available the current capacity rule reports
    NOT_VERIFIED instead of assuming a weight.
    """
    tracks = _to_track_info(model)
    vias = _to_via_info(model)

    # Copper weight: explicit argument, then the board stackup.
    if copper_oz is None:
        copper_oz = copper_oz_from_thickness(model.copper_thickness_mm)

    # Net class minimum widths come from the model.
    net_min_widths: dict[str, float] = {}
    class_by_name = {nc.get("name", ""): nc for nc in model.net_classes}
    for net, class_name in model.net_class_by_net.items():
        net_class = class_by_name.get(class_name)
        if net_class and net_class.get("track_width_mm"):
            net_min_widths[net] = float(net_class["track_width_mm"])

    # Board minimum width and via drill come from the design settings.
    board_min_width = model.design_settings.min_track_width_mm
    min_via_drill = model.design_settings.min_via_drill_mm

    # Without a copper weight the current capacity cannot be computed, so
    # the current data is withheld and the rule reports NOT_VERIFIED.
    effective_currents = net_currents if copper_oz else None

    results = check_routing_rules(
        tracks,
        vias=vias,
        net_currents=effective_currents,
        net_min_widths=net_min_widths or None,
        net_voltages=net_voltages,
        net_clearances=net_clearances,
        matched_length_nets=matched_length_nets,
        board_min_width_mm=board_min_width,
        min_via_drill_mm=min_via_drill,
        rise_c=rise_c,
        copper_oz=copper_oz or "1oz",
        standard=standard,
    )

    for result in results:
        _finding_from_result(result, collector, copper_oz)
