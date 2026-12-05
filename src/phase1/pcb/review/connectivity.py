"""Connectivity and net integrity checker (M13.2).

Checks pad-net assignment, schematic/PCB net parity, unconnected pads and
routing presence. A net is never declared broken only because no track is
visible: copper zones and vias count as connectivity evidence.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_CONNECTIVITY,
    ERROR,
    FAIL,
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


def _pad_net_map(model) -> dict[str, set[str]]:
    """Reference -> set of pad nets."""
    result: dict[str, set[str]] = {}
    for fp in model.footprints:
        nets = {
            str(pad.get("net", ""))
            for pad in fp.get("pads", [])
            if pad.get("net")
        }
        result[str(fp.get("reference", ""))] = nets
    return result


def check_pad_net_assignment(model, collector: PCBFindingCollector) -> None:
    """Every pad should carry a net unless it is a mechanical pad."""
    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if net:
                continue
            # Mechanical pads (mounting holes) legitimately have no net.
            attribute = pad.get("attribute")
            if attribute == 1:  # PAD_ATTRIB_NPTH
                continue
            collector.add(
                rule_id="CON-001",
                category=CAT_CONNECTIVITY,
                severity=WARNING,
                status=STATUS_WARNING,
                description=f"Pad {pad.get('number')} of {reference} has no net.",
                subject=f"{reference}.{pad.get('number')}",
                component=reference,
                footprint=str(fp.get("fpid", "")),
                coordinates={
                    "x_mm": pad.get("x_mm"), "y_mm": pad.get("y_mm"),
                },
                evidence=[f"Pad attribute {attribute}"],
                rationale="A copper pad without a net is not connected to any circuit.",
                recommended_action="Assign the pad to a net or confirm it is mechanical.",
                verification_method=VERIFY_GEOMETRY,
                provenance="pcbnew",
                confidence=0.8,
            )


def check_schematic_parity(model, context, collector: PCBFindingCollector) -> None:
    """PCB pad nets should exist in the schematic component."""
    if context is None:
        collector.add(
            rule_id="CON-002",
            category=CAT_CONNECTIVITY,
            severity=INFO,
            status=NOT_VERIFIED,
            description="Schematic parity not checked: no schematic context.",
            subject="parity",
            rationale="Schematic data was not provided.",
            verification_method=VERIFY_RULE,
            provenance="m13",
            confidence=0.0,
        )
        return

    schematic_nets: dict[str, set[str]] = {}
    for comp in context.data.components:
        schematic_nets[comp.reference] = {
            pin.net for pin in comp.pins if pin.net
        }

    for fp in model.footprints:
        reference = str(fp.get("reference", ""))
        if reference not in schematic_nets:
            collector.add(
                rule_id="CON-003",
                category=CAT_CONNECTIVITY,
                severity=WARNING,
                status=NEEDS_REVIEW,
                description=f"PCB footprint {reference} has no schematic component.",
                subject=reference,
                component=reference,
                rationale="The footprint is not present in the schematic.",
                recommended_action="Confirm the footprint belongs to this project.",
                verification_method=VERIFY_RULE,
                provenance="pcbnew+schematic",
                confidence=0.7,
            )
            continue
        pcb_nets = {
            str(pad.get("net", ""))
            for pad in fp.get("pads", [])
            if pad.get("net")
        }
        missing = pcb_nets - schematic_nets[reference]
        if missing:
            collector.add(
                rule_id="CON-004",
                category=CAT_CONNECTIVITY,
                severity=WARNING,
                status=NEEDS_REVIEW,
                description=(
                    f"{reference} has PCB pad nets not present in the schematic."
                ),
                subject=reference,
                component=reference,
                evidence=sorted(missing),
                rationale="PCB and schematic net assignments differ.",
                recommended_action="Re-sync the PCB from the schematic.",
                verification_method=VERIFY_RULE,
                provenance="pcbnew+schematic",
                confidence=0.8,
            )


def check_routing_presence(model, collector: PCBFindingCollector) -> None:
    """Nets with two or more pads should have routing evidence."""
    routed_nets = {t.net for t in model.tracks if t.net}
    routed_nets |= {v.net for v in model.vias if v.net}
    zone_nets = {z.net for z in model.zones if z.net}

    # Nets that appear on two or more pads.
    pad_counts: dict[str, int] = {}
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if net:
                pad_counts[net] = pad_counts.get(net, 0) + 1

    for net, count in sorted(pad_counts.items()):
        if count < 2:
            continue
        if net in routed_nets or net in zone_nets:
            continue
        collector.add(
            rule_id="CON-005",
            category=CAT_CONNECTIVITY,
            severity=ERROR,
            status=FAIL,
            description=f"Net {net} has {count} pads but no routing evidence.",
            subject=net,
            net=net,
            evidence=[f"{count} pads", "no track, via or zone on this net"],
            rationale="No copper connects the pads of this net.",
            recommended_action="Route the net or confirm it is intentionally unrouted.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.85,
        )


def check_zone_fill(model, collector: PCBFindingCollector) -> None:
    """Copper zones should be filled."""
    for zone in model.zones:
        if zone.filled:
            continue
        collector.add(
            rule_id="CON-006",
            category=CAT_CONNECTIVITY,
            severity=WARNING,
            status=STATUS_WARNING,
            description=f"Copper zone on {zone.net} ({zone.layer}) is not filled.",
            subject=f"{zone.net}:{zone.layer}",
            net=zone.net,
            layer=zone.layer,
            rationale="An unfilled zone provides no copper connectivity.",
            recommended_action="Refill zones before fabrication.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.9,
        )


def run_connectivity_review(model, context, collector: PCBFindingCollector) -> None:
    """Run all connectivity checks."""
    check_pad_net_assignment(model, collector)
    check_schematic_parity(model, context, collector)
    check_routing_presence(model, collector)
    check_zone_fill(model, collector)
