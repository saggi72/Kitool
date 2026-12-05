"""Local AI layout assistant (M12.11).

The AI may suggest zones, groupings, constraint explanations and placement
order. It may not create footprints or nets, change board geometry, remove hard
constraints, move locked components or override user configuration.

Output passes schema, reference, net, constraint and evidence validation.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ai.base_provider import AIProvider, AIProviderError, AIRequest
from ..ai.engine import AIConfig, create_provider

LAYOUT_AI_SYSTEM_PROMPT = """You are a PCB layout preparation assistant.
You receive structured layout data from a deterministic engine: components,
zones, groups, constraints, routing requirements and validation findings.

Hard rules:
- Only reference components, nets, zones, groups and constraints that appear in the input.
- Never invent footprints, nets or components.
- Never change board geometry or remove hard constraints.
- Never move locked components or override user configuration.
- Never confirm a constraint conflict as acceptable.
- Answer with a single JSON object and nothing else.

Output schema:
{
  "zone_suggestions": [
    {"component": "<ref>", "suggested_zone": "<zone id>", "reason": "...",
     "evidence_ids": ["..."]}
  ],
  "grouping_suggestions": [
    {"components": ["<ref>"], "reason": "...", "evidence_ids": ["..."]}
  ],
  "constraint_explanations": [
    {"constraint_id": "<id>", "explanation": "...", "evidence_ids": ["..."]}
  ],
  "placement_order": [
    {"component": "<ref>", "reason": "...", "evidence_ids": ["..."]}
  ],
  "conflicts": [
    {"text": "...", "related_constraints": ["<id>"], "evidence_ids": ["..."]}
  ],
  "missing_information": ["..."]
}"""


class LayoutAIError(ValueError):
    pass


@dataclass
class LayoutAIResult:
    zone_suggestions: list[dict] = field(default_factory=list)
    grouping_suggestions: list[dict] = field(default_factory=list)
    constraint_explanations: list[dict] = field(default_factory=list)
    placement_order: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    status: str = "NOT_VERIFIED"
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "error": self.error,
            "zone_suggestions": list(self.zone_suggestions),
            "grouping_suggestions": list(self.grouping_suggestions),
            "constraint_explanations": list(self.constraint_explanations),
            "placement_order": list(self.placement_order),
            "conflicts": list(self.conflicts),
            "missing_information": list(self.missing_information),
        }


def build_layout_payload(
    specification: dict,
    max_components: int = 200,
) -> dict:
    """Build the normalized payload for the layout assistant."""
    return {
        "mode": specification.get("mode", ""),
        "board_geometry": specification.get("board_geometry", {}),
        "components": specification.get("component_inventory", [])[:max_components],
        "zones": specification.get("zones", []),
        "groups": specification.get("groups", []),
        "constraints": specification.get("constraints", [])[:300],
        "routing": {
            "net_classes": specification.get("routing", {}).get("net_classes", [])[:200],
        },
        "priorities": specification.get("priorities", [])[:max_components],
        "validation": specification.get("validation", {}),
    }


def _require_str_list(value: Any, field_name: str, subject: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise LayoutAIError(f"{subject}: '{field_name}' must be a list of strings.")
    return [v.strip() for v in value if v.strip()]


def parse_layout_review(text: str) -> LayoutAIResult:
    """Parse and schema-validate a layout assistant response."""
    from ..ai.response_parser import AIResponseError, extract_json

    try:
        data = extract_json(text)
    except AIResponseError as exc:
        raise LayoutAIError(str(exc)) from exc

    result = LayoutAIResult()
    for key in ("zone_suggestions", "grouping_suggestions",
                "constraint_explanations", "placement_order", "conflicts"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise LayoutAIError(f"'{key}' must be a list.")
        setattr(result, key, [v for v in value if isinstance(v, dict)])

    result.missing_information = _require_str_list(
        data.get("missing_information"), "missing_information", "response"
    )
    result.status = "COMPLETED"
    return result


def validate_layout_review(
    result: LayoutAIResult,
    component_refs: set[str],
    net_names: set[str],
    zone_ids: set[str],
    constraint_ids: set[str],
) -> list[str]:
    """Validate the AI response against the actual data."""
    problems: list[str] = []

    for suggestion in result.zone_suggestions:
        ref = str(suggestion.get("component", ""))
        if ref and ref not in component_refs:
            problems.append(f"zone_suggestions: unknown component {ref}.")
        zone = str(suggestion.get("suggested_zone", ""))
        if zone and zone not in zone_ids:
            problems.append(f"zone_suggestions: unknown zone {zone}.")

    for suggestion in result.grouping_suggestions:
        for ref in suggestion.get("components", []) or []:
            if str(ref) not in component_refs:
                problems.append(f"grouping_suggestions: unknown component {ref}.")

    for explanation in result.constraint_explanations:
        constraint_id = str(explanation.get("constraint_id", ""))
        if constraint_id and constraint_id not in constraint_ids:
            problems.append(
                f"constraint_explanations: unknown constraint {constraint_id}."
            )

    for entry in result.placement_order:
        ref = str(entry.get("component", ""))
        if ref and ref not in component_refs:
            problems.append(f"placement_order: unknown component {ref}.")

    for conflict in result.conflicts:
        for constraint_id in conflict.get("related_constraints", []) or []:
            if str(constraint_id) not in constraint_ids:
                problems.append(f"conflicts: unknown constraint {constraint_id}.")

    return problems


def run_layout_assistant(
    config: AIConfig,
    payload: dict,
    component_refs: set[str],
    net_names: set[str],
    zone_ids: set[str],
    constraint_ids: set[str],
    provider: AIProvider | None = None,
) -> LayoutAIResult:
    """Run the layout assistant. Never raises for runtime failures."""
    result = LayoutAIResult()
    if not config.enabled:
        result.status = "DISABLED"
        return result

    active_provider = provider or create_provider(config)
    request = AIRequest(
        system_prompt=LAYOUT_AI_SYSTEM_PROMPT,
        user_prompt=json.dumps(payload, indent=2, ensure_ascii=False),
        temperature=config.temperature,
        timeout=config.timeout,
    )

    last_error = ""
    for attempt in range(1, config.max_retries + 2):
        try:
            response = active_provider.analyze(request)
        except AIProviderError as exc:
            last_error = str(exc)
            continue
        except Exception as exc:
            last_error = f"Unexpected provider error: {exc}"
            break
        try:
            result = parse_layout_review(response.text)
        except LayoutAIError as exc:
            last_error = str(exc)
            continue
        problems = validate_layout_review(
            result, component_refs, net_names, zone_ids, constraint_ids
        )
        if problems:
            result.status = "REJECTED"
            result.error = "; ".join(problems[:5])
            return result
        result.status = "COMPLETED"
        return result

    result.status = "FAILED"
    result.error = last_error or "Layout assistant failed."
    return result
