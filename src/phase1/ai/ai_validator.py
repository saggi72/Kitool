"""AI output validation against the netlist and rule engine (M06).

Every AI suggestion is checked against the actual netlist. Suggestions that
reference unknown components or pins are rejected. Suggestions that disagree
with the deterministic rule engine are kept but marked NEEDS_REVIEW; AI never
overrides netlist data or rule conclusions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..models import Component
from .response_parser import AIAnalysis, AIComponentSuggestion

ACCEPTED = "ACCEPTED"
REJECTED = "REJECTED"
NEEDS_REVIEW = "NEEDS_REVIEW"
NOT_VERIFIED = "NOT_VERIFIED"

# Minimum confidence for an uncontested suggestion to be accepted.
ACCEPT_CONFIDENCE = 0.6


@dataclass
class ValidatedSuggestion:
    component: str
    suggested_role: str
    suggested_block: str
    confidence: float
    evidence: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    requires_review: bool = True
    status: str = NOT_VERIFIED
    rejection_reason: str = ""
    conflicts: list[str] = field(default_factory=list)


@dataclass
class AIValidationResult:
    suggestions: list[ValidatedSuggestion] = field(default_factory=list)
    block_notes: list[dict[str, Any]] = field(default_factory=list)
    questions_for_designer: list[str] = field(default_factory=list)
    rejected_count: int = 0
    accepted_count: int = 0
    review_count: int = 0


def _validate_suggestion(
    suggestion: AIComponentSuggestion,
    by_ref: dict[str, Component],
    rule_blocks: dict[str, str],
) -> ValidatedSuggestion:
    validated = ValidatedSuggestion(
        component=suggestion.component,
        suggested_role=suggestion.suggested_role,
        suggested_block=suggestion.suggested_block,
        confidence=suggestion.confidence,
        evidence=list(suggestion.evidence),
        uncertainties=list(suggestion.uncertainties),
        requires_review=suggestion.requires_review,
    )

    comp = by_ref.get(suggestion.component)
    if comp is None:
        validated.status = REJECTED
        validated.rejection_reason = (
            f"Component {suggestion.component} does not exist in the netlist."
        )
        return validated

    # Evidence may not reference pins that do not exist on the component.
    pin_numbers = {p.number for p in comp.pins}
    for item in suggestion.evidence + suggestion.uncertainties:
        for token in _pin_tokens(item):
            if token not in pin_numbers:
                validated.status = REJECTED
                validated.rejection_reason = (
                    f"Evidence references pin {token} which does not exist on "
                    f"{comp.reference}."
                )
                return validated

    rule_block = rule_blocks.get(comp.reference, "")
    if rule_block and suggestion.suggested_block \
            and rule_block.upper() != suggestion.suggested_block.upper():
        validated.conflicts.append(
            f"Rule engine suggests {rule_block}, AI suggests {suggestion.suggested_block}."
        )

    if validated.conflicts or suggestion.requires_review \
            or suggestion.confidence < ACCEPT_CONFIDENCE:
        validated.status = NEEDS_REVIEW
        return validated

    validated.status = ACCEPTED
    return validated


def _pin_tokens(text: str) -> list[str]:
    """Extract pin-like tokens such as 'pin 3' or 'U2.3' from evidence text."""
    import re

    tokens: list[str] = []
    for match in re.finditer(r"\bpin\s+([A-Za-z0-9_]+)", text, re.IGNORECASE):
        tokens.append(match.group(1))
    for match in re.finditer(r"\b[A-Z]{1,3}\d+\.([A-Za-z0-9_]+)\b", text):
        tokens.append(match.group(1))
    return tokens


def validate_ai_analysis(
    analysis: AIAnalysis,
    components: list[Component],
    rule_blocks: dict[str, str] | None = None,
) -> AIValidationResult:
    """Validate AI suggestions against netlist components and rule conclusions."""
    by_ref = {c.reference: c for c in components}
    rule_blocks = rule_blocks or {}
    result = AIValidationResult(
        block_notes=list(analysis.block_notes),
        questions_for_designer=list(analysis.questions_for_designer),
    )

    for suggestion in analysis.components:
        validated = _validate_suggestion(suggestion, by_ref, rule_blocks)
        result.suggestions.append(validated)
        if validated.status == REJECTED:
            result.rejected_count += 1
        elif validated.status == ACCEPTED:
            result.accepted_count += 1
        else:
            result.review_count += 1

    return result
