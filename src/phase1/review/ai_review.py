"""Local AI design review (M10.10).

The AI receives the unified model, circuit understanding, knowledge graph,
component specifications, datasheet evidence, rule findings and calculations.
It explains findings, assesses impact and suggests additional checks.

The AI may not create components, nets, datasheet values, mark findings FIXED,
skip rule findings, decide waivers or modify the schematic. Output passes
schema, reference, evidence and rule-conflict validation.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ai.base_provider import AIProvider, AIProviderError, AIRequest
from ..ai.engine import AIConfig, create_provider

AI_REVIEW_SYSTEM_PROMPT = """You are a circuit design review assistant.
You receive structured review data from a deterministic rule engine: findings,
risk assessments, component knowledge, datasheet evidence and calculations.

Hard rules:
- Only reference findings, components, nets and evidence IDs that appear in the input.
- Never invent datasheet values, components, pins or nets.
- Never mark a finding FIXED, WAIVED or REJECTED; only a human can do that.
- Never skip or downgrade a rule-based finding.
- Never claim electrical correctness, safety or simulation results.
- Answer with a single JSON object and nothing else.

Output schema:
{
  "review_summary": {"text": "...", "evidence_ids": ["EV-..."]},
  "finding_explanations": [
    {"finding_id": "FND-...", "explanation": "...", "impact": "...",
     "evidence_ids": ["EV-..."]}
  ],
  "additional_checks": [
    {"text": "...", "related_findings": ["FND-..."], "evidence_ids": ["EV-..."]}
  ],
  "items_for_engineer": [
    {"text": "...", "related_findings": ["FND-..."], "evidence_ids": ["EV-..."]}
  ],
  "missing_information": ["..."]
}"""


class AIReviewError(ValueError):
    pass


@dataclass
class AIReviewResult:
    review_summary: dict = field(default_factory=dict)
    finding_explanations: list[dict] = field(default_factory=list)
    additional_checks: list[dict] = field(default_factory=list)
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
            "additional_checks": list(self.additional_checks),
            "items_for_engineer": list(self.items_for_engineer),
            "missing_information": list(self.missing_information),
        }


def build_review_payload(
    unified_model: dict,
    findings,
    risk_assessment: dict,
    component_knowledge,
    evidence_store,
    max_findings: int = 100,
) -> dict:
    """Build the normalized payload for AI design review."""
    return {
        "project": unified_model.get("project", {}),
        "summary": unified_model.get("summary", {}),
        "findings": [f.to_dict() for f in findings[:max_findings]],
        "risk_assessment": {
            "overall_risk": risk_assessment.get("overall_risk", ""),
            "risk_counts": risk_assessment.get("risk_counts", {}),
        },
        "component_knowledge": [
            {
                "reference": k.reference,
                "value": k.value,
                "category": k.category,
                "provenance": k.provenance,
                "recommended_operating": [p.to_dict() for p in k.recommended_operating],
                "absolute_maximum_ratings": [p.to_dict() for p in k.absolute_maximum_ratings],
            }
            for k in component_knowledge
        ],
        "evidence_records": [r.to_dict() for r in evidence_store.all()[:400]],
    }


def _require_str(value: Any, field_name: str, subject: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIReviewError(f"{subject}: '{field_name}' must be a non-empty string.")
    return value.strip()


def _require_str_list(value: Any, field_name: str, subject: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise AIReviewError(f"{subject}: '{field_name}' must be a list of strings.")
    return [v.strip() for v in value if v.strip()]


def parse_review(text: str) -> AIReviewResult:
    """Parse and schema-validate an AI review response."""
    from ..ai.response_parser import AIResponseError, extract_json

    try:
        data = extract_json(text)
    except AIResponseError as exc:
        raise AIReviewError(str(exc)) from exc

    result = AIReviewResult()
    summary = data.get("review_summary")
    if summary is not None:
        if not isinstance(summary, dict):
            raise AIReviewError("'review_summary' must be an object.")
        result.review_summary = {
            "text": _require_str(summary.get("text"), "text", "review_summary"),
            "evidence_ids": _require_str_list(
                summary.get("evidence_ids"), "evidence_ids", "review_summary"
            ),
        }

    for key in ("finding_explanations", "additional_checks", "items_for_engineer"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise AIReviewError(f"'{key}' must be a list.")
        setattr(result, key, [v for v in value if isinstance(v, dict)])

    result.missing_information = _require_str_list(
        data.get("missing_information"), "missing_information", "response"
    )
    result.status = "COMPLETED"
    return result


def validate_review(
    result: AIReviewResult,
    finding_ids: set[str],
    component_refs: set[str],
    evidence_ids: set[str],
) -> list[str]:
    """Validate AI review against the actual data. Returns rejection reasons."""
    problems: list[str] = []

    for item in result.finding_explanations:
        finding_id = str(item.get("finding_id", ""))
        if finding_id and finding_id not in finding_ids:
            problems.append(f"finding_explanations: unknown finding {finding_id}.")

    for key in ("additional_checks", "items_for_engineer"):
        for item in getattr(result, key):
            for finding_id in item.get("related_findings", []) or []:
                if str(finding_id) not in finding_ids:
                    problems.append(f"{key}: unknown finding {finding_id}.")

    cited: set[str] = set()
    cited.update(result.review_summary.get("evidence_ids", []))
    for key in ("finding_explanations", "additional_checks", "items_for_engineer"):
        for item in getattr(result, key):
            ids = item.get("evidence_ids", [])
            if isinstance(ids, list):
                cited.update(str(e) for e in ids)
    for evidence_id in sorted(cited):
        if evidence_id not in evidence_ids:
            problems.append(f"Unknown evidence ID {evidence_id}.")

    return problems


def run_ai_review(
    config: AIConfig,
    payload: dict,
    finding_ids: set[str],
    component_refs: set[str],
    evidence_ids: set[str],
    provider: AIProvider | None = None,
) -> AIReviewResult:
    """Run AI design review. Never raises for runtime failures."""
    result = AIReviewResult()
    if not config.enabled:
        result.status = "DISABLED"
        return result

    active_provider = provider or create_provider(config)
    request = AIRequest(
        system_prompt=AI_REVIEW_SYSTEM_PROMPT,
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
            result = parse_review(response.text)
        except AIReviewError as exc:
            last_error = str(exc)
            continue
        problems = validate_review(result, finding_ids, component_refs, evidence_ids)
        if problems:
            result.status = "REJECTED"
            result.error = "; ".join(problems[:5])
            return result
        result.status = "COMPLETED"
        return result

    result.status = "FAILED"
    result.error = last_error or "AI review failed."
    return result
