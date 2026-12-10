"""Inspection finding interpretation (M25.2).

Classifies inspection findings into placement feedback. The interpreter
consumes both the M24 visual findings (``VisualInspectionFinding``) and
the M13 PCB review findings (``PCBFinding``) through duck typing: it only
reads the attributes it needs, so both types work without an adapter.

A finding is never upgraded: a low-confidence detection stays
MANUAL_REVIEW, and an electrical failure is not assumed fixable by
moving a component.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    ACTIONABLE,
    BLOCKED,
    INFORMATIONAL,
    MANUAL_REVIEW,
    NOT_ACTIONABLE,
    PlacementFeedback,
)

# Minimum confidence for a visual finding to be actionable.
MIN_ACTIONABLE_CONFIDENCE = 0.5

# Categories that placement can address.
_PLACEMENT_CATEGORIES = {
    "functional_region", "FUNCTIONAL_ZONE", "PLACEMENT",
    "component_presence", "CONNECTIVITY",
}

# Categories that placement cannot fix.
_ELECTRICAL_CATEGORIES = {
    "ELECTRICAL", "POWER_INTEGRITY", "SIGNAL_INTEGRITY", "TRACK_SIZING",
}

# Categories that are informational only.
_INFO_CATEGORIES = {"registration", "board_boundary", "KICAD_DRC", "DFM"}

# Rule prefixes that placement can act on.
_PLACEMENT_RULES = {"VIS-004", "VIS-005", "PLC-002", "PLC-003", "PLC-005"}

# Rule prefixes that need manual review.
_MANUAL_RULES = {"VIS-002", "VIS-003", "VIS-007", "VIS-009"}


@dataclass
class InterpretationResult:
    """Result of interpreting a finding set."""

    feedbacks: list[PlacementFeedback] = field(default_factory=list)
    actionable_count: int = 0
    manual_count: int = 0
    blocked_count: int = 0
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "feedback_count": len(self.feedbacks),
            "actionable_count": self.actionable_count,
            "manual_count": self.manual_count,
            "blocked_count": self.blocked_count,
            "feedbacks": [f.to_dict() for f in self.feedbacks],
        }


def _get(finding, name: str, default=None):
    return getattr(finding, name, default)


def _components_of(finding) -> list[str]:
    """Affected components of a finding, from either finding type."""
    components = list(_get(finding, "components", []) or [])
    component = _get(finding, "component", "")
    if component and component not in components:
        components.append(component)
    subject = _get(finding, "subject", "")
    if subject and "/" in subject:
        for part in subject.split("/"):
            part = part.strip()
            if part and part not in components:
                components.append(part)
    return components


def classify_finding(finding) -> str:
    """Classify one finding into a feedback class.

    The order matters: a blocked finding stays blocked, an electrical
    finding is not actionable by placement, and a low-confidence visual
    finding needs manual review.
    """
    status = str(_get(finding, "status", "")).upper()
    rule_id = str(_get(finding, "rule_id", ""))
    category = str(_get(finding, "category", ""))
    confidence = float(_get(finding, "confidence", 0.0) or 0.0)

    if status in ("PASS", "NOT_APPLICABLE", "WAIVED", "INFO"):
        return INFORMATIONAL
    if status == "NOT_VERIFIED":
        return MANUAL_REVIEW
    if category in _ELECTRICAL_CATEGORIES:
        return NOT_ACTIONABLE
    if rule_id in _MANUAL_RULES:
        return MANUAL_REVIEW
    if rule_id in _PLACEMENT_RULES:
        if confidence < MIN_ACTIONABLE_CONFIDENCE:
            return MANUAL_REVIEW
        return ACTIONABLE
    if category in _INFO_CATEGORIES:
        return INFORMATIONAL
    if category in _PLACEMENT_CATEGORIES:
        if confidence < MIN_ACTIONABLE_CONFIDENCE:
            return MANUAL_REVIEW
        return ACTIONABLE
    if status == "FAIL":
        return MANUAL_REVIEW
    return NOT_ACTIONABLE


def interpret_findings(findings, source: str = "inspection") -> InterpretationResult:
    """Turn a finding list into placement feedback.

    Every finding produces exactly one feedback; the classification says
    whether the engine may act on it.
    """
    result = InterpretationResult()
    for index, finding in enumerate(findings or [], start=1):
        classification = classify_finding(finding)
        feedback = PlacementFeedback(
            feedback_id=f"FB-{index:03d}",
            source_inspection_id=str(
                _get(finding, "finding_id", "")
                or _get(finding, "rule_id", "")
                or source
            ),
            affected_components=_components_of(finding),
            failure_category=str(_get(finding, "category", "")),
            severity=str(_get(finding, "severity", "")),
            description=str(_get(finding, "description", "")),
            evidence=list(_get(finding, "evidence", []) or []),
            confidence=float(_get(finding, "confidence", 0.0) or 0.0),
            target_region=str(_get(finding, "target_region", "") or ""),
            suggested_action=str(
                _get(finding, "suggested_action", "")
                or _get(finding, "recommended_action", "")
                or ""
            ),
            classification=classification,
            status="SUGGESTED" if classification == ACTIONABLE else "REPORTED",
        )
        if classification == ACTIONABLE:
            result.actionable_count += 1
        elif classification in (MANUAL_REVIEW, BLOCKED):
            result.manual_count += 1
        result.feedbacks.append(feedback)
    if not result.feedbacks:
        result.status = "NOT_VERIFIED"
    return result


def dependency_groups(
    components: list[str],
    footprints: list[dict],
) -> dict[str, list[str]]:
    """Group components that share a net: they should move together.

    The grouping uses the pad nets of the PCB footprints, so it works
    without the schematic. A component with no net stays alone.
    """
    nets_by_ref: dict[str, set[str]] = {}
    for fp in footprints or []:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        nets = {
            str(pad.get("net", ""))
            for pad in fp.get("pads", []) or []
            if pad.get("net")
        }
        nets_by_ref[reference] = nets

    groups: dict[str, list[str]] = {}
    assigned: set[str] = set()
    for reference in components:
        if reference in assigned:
            continue
        nets = nets_by_ref.get(reference, set())
        members = [reference]
        assigned.add(reference)
        for other in components:
            if other in assigned:
                continue
            shared = nets & nets_by_ref.get(other, set())
            # A shared power net alone does not make a dependency: GND and
            # VCC connect almost everything.
            signal_shared = {
                net for net in shared
                if net.upper() not in ("GND", "VCC", "VDD", "3V3", "5V", "VBUS")
            }
            if signal_shared:
                members.append(other)
                assigned.add(other)
        groups[reference] = members
    return groups
