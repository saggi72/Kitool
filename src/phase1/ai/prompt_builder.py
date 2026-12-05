"""Prompt construction for circuit understanding (M06).

The AI receives a normalized payload built from parser and analyzer output:
components, pins, nets, Pin Logic, circuit insights, relationships and
functional blocks. Raw KiCad files are never sent.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..models import Component, Net

SYSTEM_PROMPT = """You are a PCB circuit analysis assistant.
You receive structured data extracted from a KiCad netlist by a deterministic
rule engine. Your job is to suggest semantic roles and functional blocks.

Hard rules:
- Only reference components and pins that appear in the input.
- Never invent nets, pins or components.
- Never claim electrical correctness, safety or simulation results.
- If the data is insufficient, set requires_review to true.
- Answer with a single JSON object and nothing else.

Output schema:
{
  "components": [
    {
      "component": "<reference from input>",
      "suggested_role": "<short role name>",
      "suggested_block": "<block id>",
      "confidence": <0.0-1.0>,
      "evidence": ["<reason>", ...],
      "uncertainties": ["<open question>", ...],
      "requires_review": <true|false>
    }
  ],
  "block_notes": [
    {"block": "<block id>", "note": "<observation>", "confidence": <0.0-1.0>}
  ],
  "questions_for_designer": ["<question>", ...]
}"""


@dataclass
class PromptPayload:
    components: list[dict] = field(default_factory=list)
    nets: list[dict] = field(default_factory=list)
    circuit_insights: list[dict] = field(default_factory=list)
    relationships: list[dict] = field(default_factory=list)
    functional_blocks: list[dict] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps({
            "components": self.components,
            "nets": self.nets,
            "circuit_insights": self.circuit_insights,
            "relationships": self.relationships,
            "functional_blocks": self.functional_blocks,
        }, indent=2, ensure_ascii=False)


def _component_payload(comp: Component) -> dict:
    return {
        "reference": comp.reference,
        "value": comp.value,
        "library_id": comp.library_id,
        "description": comp.description,
        "block": comp.block,
        "pins": [
            {
                "number": p.number,
                "name": p.name,
                "electrical_type": p.electrical_type,
                "net": p.net,
                "status": p.status,
                "logic": p.logic,
            }
            for p in comp.pins
        ],
    }


def _net_payload(net: Net) -> dict:
    return {
        "name": net.name,
        "nodes": [
            {"reference": n["reference"], "pin": n["pin"]}
            for n in net.nodes
        ],
    }


def build_payload(
    components: list[Component],
    nets: list[Net],
    topology=None,
    functional_blocks: dict | None = None,
    max_components: int = 200,
    max_nets: int = 400,
) -> PromptPayload:
    """Build a size-limited normalized payload for the AI."""
    payload = PromptPayload(
        components=[_component_payload(c) for c in components[:max_components]],
        nets=[_net_payload(n) for n in nets[:max_nets]],
    )
    if topology is not None:
        payload.circuit_insights = [
            {
                "insight_id": i.insight_id,
                "category": i.category,
                "kind": i.kind,
                "components": i.components,
                "nets": i.nets,
                "status": i.status,
                "confidence": i.confidence,
            }
            for i in topology.insights
        ]
        payload.relationships = [
            {
                "source": r.source,
                "target": r.target,
                "kind": r.kind,
                "via_net": r.via_net,
                "confidence": r.confidence,
            }
            for r in topology.relationships
        ]
    if functional_blocks is not None:
        payload.functional_blocks = [
            {
                "block_id": b.get("block_id"),
                "components": b.get("components", []),
                "review_status": b.get("review_status"),
            }
            for b in functional_blocks.get("blocks", [])
        ]
    return payload


def build_user_prompt(payload: PromptPayload) -> str:
    return (
        "Analyze the following KiCad netlist extract and suggest component "
        "roles and functional blocks.\n\n"
        f"{payload.to_json()}"
    )
