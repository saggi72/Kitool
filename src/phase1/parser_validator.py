"""Parser-level validation for KiCad netlist data (M01).

Every check produces a Finding with a rule ID, severity, subject and evidence.
Severities come from config/validation_rules.yaml when provided.
"""
from __future__ import annotations

from .enums import PinDefinitionStatus, PinStatus
from .kicad import is_unconnected_net_name
from .models import Finding, NetlistData

DEFAULT_SEVERITIES: dict[str, str] = {
    "INP-001": "ERROR",
    "INP-002": "WARNING",
    "INP-003": "WARNING",
    "INP-004": "WARNING",
    "INP-005": "INFO",
    "INP-006": "WARNING",
    "INP-007": "WARNING",
    "INP-008": "WARNING",
    "INP-009": "WARNING",
    "INP-010": "WARNING",
    "INP-011": "WARNING",
    "INP-012": "INFO",
    "INP-013": "INFO",
    "INP-014": "WARNING",
}

# Electrical types that make a single-node net suspicious.
_DRIVEN_TYPES = {
    "output", "power_out", "power_in", "input", "bidirectional", "tri_state",
}


def _finding(
    rule_id: str,
    message: str,
    subject: str,
    evidence: dict,
    severities: dict[str, str],
) -> Finding:
    severity = severities.get(rule_id, DEFAULT_SEVERITIES.get(rule_id, "WARNING"))
    status = {"ERROR": "FAIL", "WARNING": "WARNING", "INFO": "INFO"}.get(
        severity, "NOT_VERIFIED"
    )
    return Finding(
        rule_id=rule_id,
        severity=severity,
        message=message,
        subject=subject,
        evidence=evidence,
        status=status,
    )


def validate_netlist(
    data: NetlistData, severities: dict[str, str] | None = None
) -> list[Finding]:
    """Run all parser-level checks and return findings."""
    sev = severities or {}
    findings: list[Finding] = []
    components = data.components
    nets = data.nets
    by_ref = {c.reference: c for c in components}

    # INP-001 duplicate reference (parser keeps the first occurrence).
    for ref in data.duplicate_references:
        findings.append(_finding(
            "INP-001", "Duplicate component reference in netlist export.", ref,
            {"reference": ref}, sev,
        ))

    # INP-002 missing footprint.
    for comp in components:
        if not comp.footprint:
            findings.append(_finding(
                "INP-002", "Component has no footprint assigned.", comp.reference,
                {"reference": comp.reference, "value": comp.value}, sev,
            ))

    # INP-006 missing library part definition.
    for comp in components:
        if not comp.libpart_found:
            findings.append(_finding(
                "INP-006", "Component has no library part definition in the netlist.",
                comp.reference,
                {"reference": comp.reference, "library_id": comp.library_id}, sev,
            ))

    # INP-007 pin without library definition.
    for comp in components:
        undefined = [p.number for p in comp.pins if not p.library_defined]
        if undefined:
            findings.append(_finding(
                "INP-007", "Pin(s) connected in nets but absent from library definition.",
                comp.reference,
                {"reference": comp.reference, "pins": undefined}, sev,
            ))

    # INP-008 net node references a component that does not exist.
    for orphan in data.orphan_net_nodes:
        findings.append(_finding(
            "INP-008", "Net node references a component absent from the netlist.",
            f"{orphan['reference']}.{orphan['pin']}",
            dict(orphan), sev,
        ))

    # INP-009 net with fewer than two nodes (unconnected markers excluded).
    for net in nets:
        if is_unconnected_net_name(net.name):
            continue
        if len(net.nodes) < 2:
            findings.append(_finding(
                "INP-009", "Net has fewer than two nodes.", net.name,
                {"net": net.name, "code": net.code, "nodes": len(net.nodes)}, sev,
            ))

    # INP-010 same pin assigned to more than one net.
    pin_nets: dict[tuple[str, str], list[str]] = {}
    for net in nets:
        for node in net.nodes:
            key = (node["reference"], node["pin"])
            pin_nets.setdefault(key, []).append(net.name)
    for (ref, pin_num), net_names in pin_nets.items():
        if len(set(net_names)) > 1:
            findings.append(_finding(
                "INP-010", "Pin is assigned to more than one net.", f"{ref}.{pin_num}",
                {"reference": ref, "pin": pin_num, "nets": sorted(set(net_names))}, sev,
            ))

    # INP-011 duplicate pin definition inside a library part.
    for key, libpart in data.libparts.items():
        seen: set[str] = set()
        dupes: list[str] = []
        for lib_pin in libpart.pins:
            if lib_pin.number in seen:
                dupes.append(lib_pin.number)
            seen.add(lib_pin.number)
        if dupes:
            findings.append(_finding(
                "INP-011", "Library part defines the same pin number twice.", key,
                {"libpart": key, "pins": sorted(set(dupes))}, sev,
            ))

    # INP-012 pin status UNKNOWN (insufficient source data to decide).
    for comp in components:
        unknown = [p.number for p in comp.pins if p.status == PinStatus.UNKNOWN.value]
        if unknown:
            findings.append(_finding(
                "INP-012", "Pin connection status is UNKNOWN (insufficient source data).",
                comp.reference,
                {"reference": comp.reference, "pins": unknown,
                 "basis": "MULTI_UNIT_AMBIGUOUS"}, sev,
            ))

    # INP-013 pin definition status not COMPLETE.
    for comp in components:
        if comp.pin_definition_status != PinDefinitionStatus.COMPLETE.value:
            findings.append(_finding(
                "INP-013", "Pin definition is not complete for this component.",
                comp.reference,
                {"reference": comp.reference,
                 "pin_definition_status": comp.pin_definition_status}, sev,
            ))

    # INP-014 single-node net driven by an active electrical pin type.
    for net in nets:
        if is_unconnected_net_name(net.name):
            continue
        if len(net.nodes) != 1:
            continue
        node = net.nodes[0]
        pin_type = node.get("pintype", "").split("+")[0].lower()
        if pin_type in _DRIVEN_TYPES:
            findings.append(_finding(
                "INP-014", "Single-node net driven by an active pin type.", net.name,
                {"net": net.name, "reference": node["reference"],
                 "pin": node["pin"], "pintype": node.get("pintype", "")}, sev,
            ))

    # INP-005 unconnected pins, summarized per component (INFO).
    for comp in components:
        unconnected = [
            p.number for p in comp.pins
            if p.status == PinStatus.UNCONNECTED.value
        ]
        if unconnected:
            findings.append(_finding(
                "INP-005", "Component has unconnected pin(s).", comp.reference,
                {"reference": comp.reference, "pins": unconnected}, sev,
            ))

    return findings
