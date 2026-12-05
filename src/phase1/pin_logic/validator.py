"""Pin Logic cross-validation against the parsed netlist (M02).

Pin Logic entries are applied to Pin.logic and Component.fields["block_hint"].
Net assignment (Pin.net) is never modified here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .loader import PinLogicDocument
from .schema import VALID_ROLES


@dataclass
class PinLogicIssue:
    rule_id: str
    severity: str
    message: str
    subject: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass
class PinLogicResult:
    issues: list[PinLogicIssue] = field(default_factory=list)
    applied_components: int = 0
    applied_pins: int = 0


def _issue(rule_id: str, severity: str, message: str, subject: str, **evidence) -> PinLogicIssue:
    return PinLogicIssue(rule_id, severity, message, subject, evidence)


def apply_pin_logic(components, document: PinLogicDocument) -> PinLogicResult:
    """Cross-check Pin Logic against components and apply verified entries."""
    result = PinLogicResult()
    by_ref = {c.reference: c for c in components}

    for key in document.duplicate_keys:
        result.issues.append(_issue(
            "PIN-005", "WARNING",
            "Pin Logic YAML contains a duplicate mapping key; the last value wins.",
            key, key=key,
        ))

    for ref, spec in document.components.items():
        ref = str(ref)
        if ref not in by_ref:
            result.issues.append(_issue(
                "PIN-001", "WARNING",
                "Pin Logic references a component absent from the netlist.",
                ref, reference=ref,
            ))
            continue
        if not isinstance(spec, dict):
            result.issues.append(_issue(
                "PIN-002", "WARNING",
                "Pin Logic component entry must be a mapping.",
                ref, reference=ref,
            ))
            continue

        comp = by_ref[ref]
        description = spec.get("description")
        if description is not None:
            comp.fields["pin_logic_description"] = str(description)
        block_hint = spec.get("block_hint")
        if block_hint:
            comp.fields["block_hint"] = str(block_hint).strip().upper()

        pin_specs = spec.get("pins", {}) or {}
        if not isinstance(pin_specs, dict):
            result.issues.append(_issue(
                "PIN-002", "WARNING",
                "Pin Logic 'pins' entry must be a mapping.",
                ref, reference=ref,
            ))
            continue

        actual = {p.number: p for p in comp.pins}
        for pin_num, pin_spec in pin_specs.items():
            pin_num = str(pin_num)
            subject = f"{ref}.{pin_num}"
            if pin_num not in actual:
                result.issues.append(_issue(
                    "PIN-001", "WARNING",
                    "Pin Logic references a pin absent from the netlist.",
                    subject, reference=ref, pin=pin_num,
                ))
                continue
            if not isinstance(pin_spec, dict):
                result.issues.append(_issue(
                    "PIN-002", "WARNING",
                    "Pin Logic pin entry must be a mapping.",
                    subject, reference=ref, pin=pin_num,
                ))
                continue
            role = pin_spec.get("role")
            if role is not None and str(role).upper() not in VALID_ROLES:
                result.issues.append(_issue(
                    "PIN-003", "WARNING",
                    "Pin Logic role is not in the supported role list.",
                    subject, reference=ref, pin=pin_num, role=str(role),
                ))
                continue
            normalized = dict(pin_spec)
            if role is not None:
                normalized["role"] = str(role).upper()
            actual[pin_num].logic = normalized
            result.applied_pins += 1
        result.applied_components += 1

    return result


def check_block_hint_conflicts(components) -> list[PinLogicIssue]:
    """Report components whose Pin Logic block_hint disagrees with the rule engine.

    Must run after rule-based classification: the rule engine stores its own
    suggestion in Component.block_evidence[0] when a rule matched.
    """
    issues: list[PinLogicIssue] = []
    for comp in components:
        hint = comp.fields.get("block_hint", "").strip()
        if not hint:
            continue
        rule_block = comp.fields.get("rule_block", "").strip()
        if rule_block and rule_block.upper() != hint.upper():
            issues.append(_issue(
                "PIN-004", "WARNING",
                "Pin Logic block_hint conflicts with the rule-based classification.",
                comp.reference,
                reference=comp.reference,
                block_hint=hint,
                rule_block=rule_block,
            ))
    return issues
