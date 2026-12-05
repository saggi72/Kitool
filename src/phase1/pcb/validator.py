"""Placement preparation validator (M12.9).

Checks component, zone, constraint and electrical integrity before the layout
specification is handed to an auto-placement engine. A hard constraint
conflict blocks the handoff.
"""
from __future__ import annotations

from dataclasses import dataclass, field

PASS = "PASS"
FAIL = "FAIL"
WARNING = "WARNING"
INFO = "INFO"
NOT_VERIFIED = "NOT_VERIFIED"
NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class LayoutFinding:
    rule_id: str
    severity: str
    message: str
    subject: str = ""
    evidence: dict = field(default_factory=dict)
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "message": self.message,
            "subject": self.subject,
            "evidence": dict(self.evidence),
            "status": self.status,
        }


@dataclass
class LayoutValidation:
    status: str = PASS
    findings: list[LayoutFinding] = field(default_factory=list)
    hard_conflicts: int = 0

    @property
    def can_handoff(self) -> bool:
        return self.hard_conflicts == 0 and self.status != FAIL

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "hard_conflicts": self.hard_conflicts,
            "can_handoff": self.can_handoff,
            "finding_count": len(self.findings),
            "findings": [f.to_dict() for f in self.findings],
        }


def _finding(rule_id: str, severity: str, message: str, subject: str = "",
             status: str = NOT_VERIFIED, **evidence) -> LayoutFinding:
    return LayoutFinding(rule_id, severity, message, subject, evidence, status)


def validate_layout(
    pcb_components,
    zones,
    constraints,
    routing,
    board,
) -> LayoutValidation:
    """Run all layout preparation checks."""
    validation = LayoutValidation()
    findings = validation.findings

    # --- Component integrity ---------------------------------------------
    seen_refs: set[str] = set()
    for comp in pcb_components:
        if comp.reference in seen_refs:
            findings.append(_finding(
                "LAY-001", FAIL, "Duplicate component reference.",
                comp.reference, FAIL,
            ))
        seen_refs.add(comp.reference)

        if not comp.footprint_id:
            findings.append(_finding(
                "LAY-002", WARNING, "Component has no footprint assigned.",
                comp.reference, NEEDS_REVIEW,
            ))
        elif not comp.footprint.has_geometry:
            findings.append(_finding(
                "LAY-003", INFO, "Footprint geometry not available.",
                comp.reference, NEEDS_REVIEW,
                footprint=comp.footprint_id,
            ))

        if comp.placed and comp.footprint.pads:
            pad_nets = {p.net for p in comp.footprint.pads if p.net}
            missing = pad_nets - set(comp.connected_nets)
            if missing:
                findings.append(_finding(
                    "LAY-004", WARNING,
                    "PCB pad nets not present in the schematic component.",
                    comp.reference, NEEDS_REVIEW,
                    nets=sorted(missing),
                ))

    # --- Zone integrity ---------------------------------------------------
    zoned = {ref for zone in zones for ref in zone.components}
    for comp in pcb_components:
        if comp.reference not in zoned:
            findings.append(_finding(
                "LAY-005", WARNING, "Component has no functional zone.",
                comp.reference, NEEDS_REVIEW,
            ))
        if comp.zone_role == "SHARED_COMPONENT":
            findings.append(_finding(
                "LAY-006", INFO,
                "Component belongs to several zones; confirm the primary zone.",
                comp.reference, NEEDS_REVIEW,
                zones=comp.allowed_zones,
            ))

    # --- Constraint integrity --------------------------------------------
    for constraint in constraints:
        if constraint.constraint_type == "HARD" and constraint.validation_result == "VIOLATED":
            validation.hard_conflicts += 1
            findings.append(_finding(
                "LAY-007", FAIL, "Hard constraint violated.",
                constraint.constraint_id, FAIL,
                kind=constraint.kind,
                components=constraint.components,
            ))

    # Fixed position outside board.
    if board.outline_available:
        for comp in pcb_components:
            if not comp.placed or comp.x_mm is None or comp.y_mm is None:
                continue
            inside = (
                board.origin_x_mm <= comp.x_mm <= board.origin_x_mm + board.width_mm
                and board.origin_y_mm <= comp.y_mm <= board.origin_y_mm + board.height_mm
            )
            if not inside:
                validation.hard_conflicts += 1
                findings.append(_finding(
                    "LAY-008", FAIL, "Component lies outside the board outline.",
                    comp.reference, FAIL,
                    x_mm=comp.x_mm, y_mm=comp.y_mm,
                ))

    # --- Electrical preparation ------------------------------------------
    undefined = routing.get("undefined_count", 0)
    if undefined:
        findings.append(_finding(
            "LAY-009", INFO,
            "Track width or clearance undefined for some nets.",
            "routing", NEEDS_REVIEW, undefined_nets=undefined,
        ))

    for net_class in routing.get("net_classes", []):
        if net_class["classification"] == "DIFFERENTIAL" \
                and net_class["review_status"] == "NEEDS_REVIEW":
            findings.append(_finding(
                "LAY-010", WARNING,
                "Differential pair classification needs review.",
                net_class["net"], NEEDS_REVIEW,
            ))

    # --- Overall status ---------------------------------------------------
    severities = {f.severity for f in findings}
    if FAIL in severities:
        validation.status = FAIL
    elif WARNING in severities:
        validation.status = WARNING
    elif NEEDS_REVIEW in {f.status for f in findings}:
        validation.status = NEEDS_REVIEW
    else:
        validation.status = PASS
    return validation
