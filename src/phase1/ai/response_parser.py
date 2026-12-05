"""AI response parsing and schema validation (M06).

The model output is untrusted text. It must contain a single JSON object that
matches the expected schema; anything else is rejected before netlist
validation runs.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


class AIResponseError(ValueError):
    """Raised when the AI response is not valid JSON or violates the schema."""


@dataclass
class AIComponentSuggestion:
    component: str
    suggested_role: str = ""
    suggested_block: str = ""
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    requires_review: bool = True


@dataclass
class AIAnalysis:
    components: list[AIComponentSuggestion] = field(default_factory=list)
    block_notes: list[dict[str, Any]] = field(default_factory=list)
    questions_for_designer: list[str] = field(default_factory=list)


def extract_json(text: str) -> dict[str, Any]:
    """Extract a JSON object from model text, tolerating code fences."""
    if not isinstance(text, str) or not text.strip():
        raise AIResponseError("AI response is empty.")

    candidate = text.strip()
    fence = _FENCE_RE.search(candidate)
    if fence:
        candidate = fence.group(1).strip()

    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise AIResponseError("AI response does not contain a JSON object.")
        try:
            data = json.loads(candidate[start:end + 1])
        except json.JSONDecodeError as exc:
            raise AIResponseError(f"AI response JSON is invalid: {exc}") from exc

    if not isinstance(data, dict):
        raise AIResponseError("AI response JSON must be an object.")
    return data


def _require_str(value: Any, field_name: str, subject: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIResponseError(
            f"{subject}: field '{field_name}' must be a non-empty string."
        )
    return value.strip()


def _require_confidence(value: Any, subject: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AIResponseError(f"{subject}: 'confidence' must be a number.")
    confidence = float(value)
    if not 0.0 <= confidence <= 1.0:
        raise AIResponseError(f"{subject}: 'confidence' must be between 0 and 1.")
    return confidence


def _require_str_list(value: Any, field_name: str, subject: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise AIResponseError(f"{subject}: '{field_name}' must be a list of strings.")
    return [v.strip() for v in value if v.strip()]


def parse_analysis(text: str) -> AIAnalysis:
    """Parse and schema-validate an AI analysis response."""
    data = extract_json(text)

    components_raw = data.get("components")
    if not isinstance(components_raw, list):
        raise AIResponseError("AI response must contain a 'components' list.")

    analysis = AIAnalysis()
    for index, entry in enumerate(components_raw):
        subject = f"components[{index}]"
        if not isinstance(entry, dict):
            raise AIResponseError(f"{subject} must be an object.")
        reference = _require_str(entry.get("component"), "component", subject)
        analysis.components.append(AIComponentSuggestion(
            component=reference,
            suggested_role=str(entry.get("suggested_role", "")).strip(),
            suggested_block=str(entry.get("suggested_block", "")).strip(),
            confidence=_require_confidence(entry.get("confidence", 0.0), subject),
            evidence=_require_str_list(entry.get("evidence"), "evidence", subject),
            uncertainties=_require_str_list(
                entry.get("uncertainties"), "uncertainties", subject
            ),
            requires_review=bool(entry.get("requires_review", True)),
        ))

    block_notes = data.get("block_notes", [])
    if block_notes is None:
        block_notes = []
    if not isinstance(block_notes, list):
        raise AIResponseError("'block_notes' must be a list.")
    analysis.block_notes = [n for n in block_notes if isinstance(n, dict)]

    questions = data.get("questions_for_designer", [])
    analysis.questions_for_designer = _require_str_list(
        questions, "questions_for_designer", "response"
    )
    return analysis
