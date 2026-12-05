"""Local AI circuit reasoning (M09.6).

The AI receives the unified model, functional blocks, knowledge graph,
component knowledge, datasheet excerpts, rule results and evidence records.
It must answer with schema-valid JSON that separates FACT, INFERENCE and
HYPOTHESIS, cites evidence IDs, and marks unsupported claims.

AI output never changes connectivity, pin status or rule conclusions.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..ai.base_provider import AIProvider, AIProviderError, AIRequest
from ..ai.engine import AIConfig, create_provider

FACT = "FACT"
INFERENCE = "INFERENCE"
HYPOTHESIS = "HYPOTHESIS"
UNSUPPORTED = "UNSUPPORTED"

CLAIM_KINDS = {FACT, INFERENCE, HYPOTHESIS}

REASONING_SYSTEM_PROMPT = """You are a circuit understanding assistant.
You receive structured data from a deterministic analysis engine: components,
nets, functional blocks, topology matches, component knowledge, datasheet
parameters, engineering rule results and evidence records.

Hard rules:
- Only reference components, pins, nets and evidence IDs that appear in the input.
- Never invent datasheet values, components, pins or nets.
- Never claim electrical correctness, safety or simulation results.
- Classify every claim as FACT (directly supported by input data),
  INFERENCE (reasoned from input data) or HYPOTHESIS (plausible but unproven).
- Every claim must cite at least one evidence ID from the input.
- If a claim has no supporting evidence, mark it UNSUPPORTED.
- Answer with a single JSON object and nothing else.

Output schema:
{
  "circuit_summary": {"text": "...", "claims": [{"kind": "FACT|INFERENCE|HYPOTHESIS",
     "text": "...", "evidence_ids": ["EV-..."], "supported": true}]},
  "block_explanations": [
    {"block": "<block or function id>", "text": "...", "evidence_ids": ["EV-..."]}
  ],
  "operating_principle": {"text": "...", "evidence_ids": ["EV-..."]},
  "signal_flow": [{"from": "<ref>", "to": "<ref>", "via_net": "<net>",
     "evidence_ids": ["EV-..."]}],
  "power_flow": [{"from": "<net>", "to": "<ref>", "evidence_ids": ["EV-..."]}],
  "component_roles": [{"component": "<ref>", "role": "...", "evidence_ids": ["EV-..."]}],
  "potential_issues": [{"text": "...", "severity": "INFO|WARNING|ERROR",
     "evidence_ids": ["EV-..."]}],
  "missing_information": ["..."],
  "recommended_review_actions": ["..."]
}"""


class AIReasoningError(ValueError):
    pass


@dataclass
class ReasoningClaim:
    kind: str
    text: str
    evidence_ids: list[str] = field(default_factory=list)
    supported: bool = True

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "text": self.text,
            "evidence_ids": list(self.evidence_ids),
            "supported": self.supported,
        }


@dataclass
class CircuitReasoning:
    circuit_summary: ReasoningClaim | None = None
    block_explanations: list[dict] = field(default_factory=list)
    operating_principle: dict = field(default_factory=dict)
    signal_flow: list[dict] = field(default_factory=list)
    power_flow: list[dict] = field(default_factory=list)
    component_roles: list[dict] = field(default_factory=list)
    potential_issues: list[dict] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    recommended_review_actions: list[str] = field(default_factory=list)
    status: str = "NOT_VERIFIED"
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "error": self.error,
            "circuit_summary": self.circuit_summary.to_dict() if self.circuit_summary else None,
            "block_explanations": list(self.block_explanations),
            "operating_principle": dict(self.operating_principle),
            "signal_flow": list(self.signal_flow),
            "power_flow": list(self.power_flow),
            "component_roles": list(self.component_roles),
            "potential_issues": list(self.potential_issues),
            "missing_information": list(self.missing_information),
            "recommended_review_actions": list(self.recommended_review_actions),
        }


def build_reasoning_payload(
    unified_model: dict,
    functional_blocks: dict,
    knowledge_graph: dict,
    component_knowledge,
    rule_evaluations,
    evidence_store,
    max_components: int = 150,
) -> dict:
    """Build the normalized payload for AI reasoning."""
    return {
        "project": unified_model.get("project", {}),
        "summary": unified_model.get("summary", {}),
        "components": unified_model.get("components", [])[:max_components],
        "functional_blocks": functional_blocks.get("blocks", []),
        "topology_matches": knowledge_graph.get("topology_matches", []),
        "knowledge_relationships": knowledge_graph.get("knowledge_graph", {}).get("edges", [])[:300],
        "component_knowledge": [
            {
                "reference": k.reference,
                "value": k.value,
                "category": k.category,
                "provenance": k.provenance,
                "recommended_operating": [p.to_dict() for p in k.recommended_operating],
                "absolute_maximum_ratings": [p.to_dict() for p in k.absolute_maximum_ratings],
            }
            for k in component_knowledge[:max_components]
        ],
        "rule_evaluations": [e.to_dict() for e in rule_evaluations],
        "evidence_records": [r.to_dict() for r in evidence_store.all()[:400]],
    }


def _require_claim(entry: Any, subject: str) -> ReasoningClaim:
    if not isinstance(entry, dict):
        raise AIReasoningError(f"{subject} must be an object.")
    kind = str(entry.get("kind", "")).upper()
    if kind not in CLAIM_KINDS:
        raise AIReasoningError(f"{subject}: kind must be FACT, INFERENCE or HYPOTHESIS.")
    text = str(entry.get("text", "")).strip()
    if not text:
        raise AIReasoningError(f"{subject}: text must not be empty.")
    evidence_ids = entry.get("evidence_ids", [])
    if not isinstance(evidence_ids, list) or not all(isinstance(e, str) for e in evidence_ids):
        raise AIReasoningError(f"{subject}: evidence_ids must be a list of strings.")
    supported = bool(entry.get("supported", bool(evidence_ids)))
    return ReasoningClaim(
        kind=kind, text=text, evidence_ids=evidence_ids,
        supported=supported and bool(evidence_ids),
    )


def parse_reasoning(text: str) -> CircuitReasoning:
    """Parse and schema-validate an AI reasoning response."""
    from ..ai.response_parser import AIResponseError, extract_json

    try:
        data = extract_json(text)
    except AIResponseError as exc:
        raise AIReasoningError(str(exc)) from exc

    reasoning = CircuitReasoning()
    summary = data.get("circuit_summary")
    if summary is not None:
        if isinstance(summary, dict) and "claims" in summary:
            claims = summary.get("claims", [])
            if not isinstance(claims, list):
                raise AIReasoningError("circuit_summary.claims must be a list.")
            parsed = [_require_claim(c, f"circuit_summary.claims[{i}]")
                      for i, c in enumerate(claims)]
            reasoning.circuit_summary = ReasoningClaim(
                kind=FACT,
                text=str(summary.get("text", "")),
                evidence_ids=sorted({e for c in parsed for e in c.evidence_ids}),
                supported=all(c.supported for c in parsed) if parsed else False,
            )
        else:
            reasoning.circuit_summary = _require_claim(summary, "circuit_summary")

    for key in ("block_explanations", "signal_flow", "power_flow",
                "component_roles", "potential_issues"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list):
            raise AIReasoningError(f"'{key}' must be a list.")
        setattr(reasoning, key, [v for v in value if isinstance(v, dict)])

    principle = data.get("operating_principle", {})
    if principle is not None and not isinstance(principle, dict):
        raise AIReasoningError("'operating_principle' must be an object.")
    reasoning.operating_principle = principle or {}

    for key in ("missing_information", "recommended_review_actions"):
        value = data.get(key, [])
        if value is None:
            value = []
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise AIReasoningError(f"'{key}' must be a list of strings.")
        setattr(reasoning, key, [v.strip() for v in value if v.strip()])

    reasoning.status = "COMPLETED"
    return reasoning


def validate_reasoning(
    reasoning: CircuitReasoning,
    component_refs: set[str],
    net_names: set[str],
    evidence_ids: set[str],
) -> list[str]:
    """Validate AI reasoning against the actual data. Returns rejection reasons."""
    problems: list[str] = []

    def check_refs(items: list[dict], ref_key: str, subject: str) -> None:
        for item in items:
            ref = str(item.get(ref_key, ""))
            if ref and ref not in component_refs:
                problems.append(f"{subject}: unknown component {ref}.")

    check_refs(reasoning.signal_flow, "from", "signal_flow")
    check_refs(reasoning.signal_flow, "to", "signal_flow")
    check_refs(reasoning.power_flow, "to", "power_flow")
    check_refs(reasoning.component_roles, "component", "component_roles")

    for item in reasoning.signal_flow:
        net = str(item.get("via_net", ""))
        if net and net not in net_names:
            problems.append(f"signal_flow: unknown net {net}.")

    # Every cited evidence ID must exist.
    cited: set[str] = set()
    if reasoning.circuit_summary:
        cited.update(reasoning.circuit_summary.evidence_ids)
    for key in ("block_explanations", "signal_flow", "power_flow",
                "component_roles", "potential_issues"):
        for item in getattr(reasoning, key):
            ids = item.get("evidence_ids", [])
            if isinstance(ids, list):
                cited.update(str(e) for e in ids)
    for evidence_id in sorted(cited):
        if evidence_id not in evidence_ids:
            problems.append(f"Unknown evidence ID {evidence_id}.")

    return problems


def run_ai_reasoning(
    config: AIConfig,
    payload: dict,
    component_refs: set[str],
    net_names: set[str],
    evidence_ids: set[str],
    provider: AIProvider | None = None,
) -> CircuitReasoning:
    """Run AI circuit reasoning. Never raises for runtime failures."""
    reasoning = CircuitReasoning()
    if not config.enabled:
        reasoning.status = "DISABLED"
        return reasoning

    active_provider = provider or create_provider(config)
    request = AIRequest(
        system_prompt=REASONING_SYSTEM_PROMPT,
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
            reasoning = parse_reasoning(response.text)
        except AIReasoningError as exc:
            last_error = str(exc)
            continue
        problems = validate_reasoning(reasoning, component_refs, net_names, evidence_ids)
        if problems:
            reasoning.status = "REJECTED"
            reasoning.error = "; ".join(problems[:5])
            return reasoning
        reasoning.status = "COMPLETED"
        return reasoning

    reasoning.status = "FAILED"
    reasoning.error = last_error or "AI reasoning failed."
    return reasoning
