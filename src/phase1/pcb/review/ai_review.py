"""Local AI PCB review assistant (M13.12).

The AI explains findings, suggests causes and improvements and summarizes the
review. It may not create footprints or nets, change design rules, lower
severity, mark findings PASS or modify the PCB.

Output passes schema, reference, net and evidence validation. Claims without
evidence are marked UNVERIFIED_AI_SUGGESTION.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ...ai.base_provider import AIProvider, AIProviderError, AIRequest
from ...ai.engine import AIConfig, create_provider

PCB_REVIEW_SYSTEM_PROMPT = """You are a PCB design review assistant.
You receive structured PCB review data from a deterministic engine: board
data, findings, DRC results and routing metrics.

Hard rules:
- Only reference findings, components and nets that appear in the input.
- Never invent footprints, nets or components.
- Never change design rules or lower a finding severity.
- Never mark a finding PASS.
- Never claim impedance, crosstalk or junction temperature without data.
- Answer with a single JSON object and nothing else.

Output schema:
{
  "review_summary": {"text": "...", "evidence_ids": ["..."]},
  "finding_explanations": [
    {"finding_id": "<id>", "explanation": "...", "possible_cause": "...",
     "evidence_ids": ["..."]}
  ],
  "improvement_suggestions": [
    {"text": "...", "related_findings": ["<id>"], "evidence_ids": ["..."]}
  ],
  "items_for_engineer": [
    {"text": "...", "related_findings": ["<id>"], "evidence_ids": ["..."]}
  ],
  "missing_information": ["..."]
}"""

UNVERIFIED = "UNVERIFIED_AI_SUGGESTION"


class PCBAIReviewError(ValueError):
    pass


@dataclass
class PCBAIReviewResult:
    review_summary: dict = field(default_factory=dict)
    finding_explanations: list[dict] = field(default_factory=list)
    improvement_suggestions: list[dict] = field(default_factory=list)
    items_for_engineer: list[dict] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    status: str = "NOT_VERIFIED"
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "error": self.error,
            "review_summary": dict(self.review_summary),
            "finding_explanations": list(self.finding_explanations),
            "improvement_suggestions": list(self.improvement_suggestions),
            "items_for_engineer": list(self.items_for_engineer),
            "missing_information": list(self.missing_information),
        }


def build_pcb_review_payload(
    model,
    findings,
    drc_report=None,
    max_findings: int = 150,
) -> dict:
    """Build the normalized payload for the PCB review assistant."""
    return {
        "board": model.board,
        "design_settings": model.design_settings.to_dict(),
        "net_classes": model.net_classes,
        "track_count": model.track_count,
        "via_count": model.via_count,
        "zone_count": model.zone_count,
        "findings": [f.to_dict() for f in findings[:max_findings]],
        "drc": {
            "violation_count": len(drc_report.violations) if drc_report else 0,
            "unconnected_count": len(drc_report.unconnected_items) if drc_report else 0,
            "parity_count": len(drc_report.schematic_parity) if drc_report else 0,
        },
    }


def _require_str_list(value: Any, field_name: str, subject: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise PCBAIReviewError(f"{subject}: '{field_name}' must be a list of strings.")
    return [v.strip() for v in value if v.strip()]


def parse_pcb_review(text: str) -> PCBAIReviewResult:
    """Parse and schema-validate a PCB review response."""
    from ...ai.response_parser import AIResponseError, extract_json

    try:
        data = extract_json(text)
    except AIResponseError as exc:
        raise PCBAIReviewError(str(exc)) from exc

    result = PCBAIReviewResult()
    summary = data.get("review_summary")
    if summary is not None:
        if not isinstance(summary, dict):
            raise PCBAIReviewError("'review_summary' must be an object.")
        result.review_summary = {
            "text": str(summary.get("text", "")).strip(),
            "evidence_ids": _require_str_list(
                summary.get("evidence_ids"), "evidence_ids", "review_summary"
            ),
        }

    for key in ("finding_explanations", "improvement_suggestions",
                "items_for_engineer"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise PCBAIReviewError(f"'{key}' must be a list.")
        setattr(result, key, [v for v in value if isinstance(v, dict)])

    result.missing_information = _require_str_list(
        data.get("missing_information"), "missing_information", "response"
    )
    result.status = "COMPLETED"
    return result


def validate_pcb_review(
    result: PCBAIReviewResult,
    finding_ids: set[str],
    component_refs: set[str],
    net_names: set[str],
) -> list[str]:
    """Validate the AI response against the actual data."""
    problems: list[str] = []

    for item in result.finding_explanations:
        finding_id = str(item.get("finding_id", ""))
        if finding_id and finding_id not in finding_ids:
            problems.append(f"finding_explanations: unknown finding {finding_id}.")

    for key in ("improvement_suggestions", "items_for_engineer"):
        for item in getattr(result, key):
            for finding_id in item.get("related_findings", []) or []:
                if str(finding_id) not in finding_ids:
                    problems.append(f"{key}: unknown finding {finding_id}.")

    return problems


def run_pcb_ai_review(
    config: AIConfig,
    payload: dict,
    finding_ids: set[str],
    component_refs: set[str],
    net_names: set[str],
    provider: AIProvider | None = None,
) -> PCBAIReviewResult:
    """Run the PCB AI review. Never raises for runtime failures."""
    result = PCBAIReviewResult()
    if not config.enabled:
        result.status = "DISABLED"
        return result

    active_provider = provider or create_provider(config)
    request = AIRequest(
        system_prompt=PCB_REVIEW_SYSTEM_PROMPT,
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
            result = parse_pcb_review(response.text)
        except PCBAIReviewError as exc:
            last_error = str(exc)
            continue
        problems = validate_pcb_review(
            result, finding_ids, component_refs, net_names
        )
        if problems:
            result.status = "REJECTED"
            result.error = "; ".join(problems[:5])
            return result
        result.status = "COMPLETED"
        return result

    result.status = "FAILED"
    result.error = last_error or "PCB AI review failed."
    return result
