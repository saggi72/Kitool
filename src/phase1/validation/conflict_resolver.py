"""Rule/AI/Pin Logic conflict resolution (M07).

Data priority (highest first):
1. KiCad netlist        - electrical connectivity
2. KiCad library        - pin definitions
3. Confirmed Pin Logic  - functional meaning
4. Rule engine          - deterministic conclusions
5. Local AI             - semantic suggestions
6. User review          - final decision for uncertain cases

This module never changes netlist data. It reports conflicts and assigns the
review status that follows from the priority order.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .findings import NEEDS_REVIEW, NOT_VERIFIED, ValidationFinding

PRIORITY = {
    "kicad_netlist": 1,
    "kicad_library": 2,
    "pin_logic": 3,
    "rule_engine": 4,
    "local_ai": 5,
    "user_review": 6,
}


@dataclass
class Conflict:
    subject: str
    kind: str
    values: dict[str, str] = field(default_factory=dict)
    winner: str = ""
    resolution: str = ""
    status: str = NEEDS_REVIEW


def resolve_block_conflicts(
    components,
    ai_suggestions=None,
) -> list[Conflict]:
    """Detect block disagreements between Pin Logic, rule engine and AI."""
    conflicts: list[Conflict] = []
    ai_by_ref = {
        s.component: s for s in (ai_suggestions or [])
        if getattr(s, "status", "") != "REJECTED"
    }

    for comp in components:
        hint = comp.fields.get("block_hint", "").strip().upper()
        rule_block = comp.fields.get("rule_block", "").strip().upper()
        ai = ai_by_ref.get(comp.reference)
        ai_block = (ai.suggested_block or "").strip().upper() if ai else ""

        values = {}
        if hint:
            values["pin_logic"] = hint
        if rule_block:
            values["rule_engine"] = rule_block
        if ai_block:
            values["local_ai"] = ai_block

        distinct = set(values.values())
        if len(distinct) <= 1:
            continue

        # Pin Logic is a confirmed functional source, so it outranks rules and AI.
        if hint:
            winner = "pin_logic"
            resolution = (
                "Pin Logic block_hint is treated as confirmed functional data; "
                "rule engine and AI suggestions are recorded but not applied."
            )
        elif rule_block:
            winner = "rule_engine"
            resolution = (
                "Rule engine conclusion outranks AI suggestions; the AI "
                "suggestion requires human review."
            )
        else:
            winner = "local_ai"
            resolution = "Only the AI suggested a block; human review required."

        conflicts.append(Conflict(
            subject=comp.reference,
            kind="BLOCK_ASSIGNMENT",
            values=values,
            winner=winner,
            resolution=resolution,
            status=NEEDS_REVIEW,
        ))

    return conflicts


def conflicts_to_findings(conflicts: list[Conflict]) -> list[ValidationFinding]:
    findings = []
    for conflict in conflicts:
        findings.append(ValidationFinding(
            rule_id="CFL-001",
            severity="WARNING",
            message="Block assignment conflict between analysis sources.",
            subject=conflict.subject,
            evidence={
                "kind": conflict.kind,
                "values": conflict.values,
                "winner": conflict.winner,
                "resolution": conflict.resolution,
            },
            status=conflict.status,
            source="conflict_resolver",
        ))
    return findings


def resolve_ai_netlist_conflicts(ai_result) -> list[ValidationFinding]:
    """Report AI suggestions that were rejected by netlist validation."""
    findings: list[ValidationFinding] = []
    if ai_result is None or ai_result.validation is None:
        return findings
    for suggestion in ai_result.validation.suggestions:
        if suggestion.status != "REJECTED":
            continue
        findings.append(ValidationFinding(
            rule_id="CFL-002",
            severity="WARNING",
            message="AI suggestion conflicts with netlist data and was rejected.",
            subject=suggestion.component,
            evidence={
                "reason": suggestion.rejection_reason,
                "winner": "kicad_netlist",
                "resolution": "Netlist data always wins over AI suggestions.",
            },
            status=NOT_VERIFIED,
            source="conflict_resolver",
        ))
    return findings
