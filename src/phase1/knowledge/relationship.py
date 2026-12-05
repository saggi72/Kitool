"""Circuit Relationship Knowledge (M09.1.C).

Twelve relationship kinds. A relationship is only created from netlist or
analysis evidence; hypotheses are marked NEEDS_REVIEW.
"""
from __future__ import annotations

from dataclasses import dataclass, field

RELATIONSHIP_KINDS = {
    "POWERED_BY",
    "CONTROLLED_BY",
    "SIGNAL_CONDITIONED_BY",
    "DRIVES",
    "PROTECTS",
    "MEASURES",
    "FEEDBACK_TO",
    "COMMUNICATES_WITH",
    "DEPENDS_ON",
    "CONVERTS_VOLTAGE",
    "CONVERTS_SIGNAL",
    "SHARES_REFERENCE_GROUND",
}

# M03 relationship kind -> M09 relationship kind.
_M03_TO_M09 = {
    "DRIVES": "DRIVES",
    "CLOCKS": "CONTROLLED_BY",
    "RESETS": "CONTROLLED_BY",
    "FEEDBACK": "FEEDBACK_TO",
    "SENSES": "SIGNAL_CONDITIONED_BY",
    "SIGNAL_TO": "COMMUNICATES_WITH",
    "PROTECTS": "PROTECTS",
}


@dataclass
class KnowledgeRelationship:
    source: str
    target: str
    kind: str
    via_net: str = ""
    evidence_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "SUGGESTED"

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "target": self.target,
            "kind": self.kind,
            "via_net": self.via_net,
            "evidence_ids": list(self.evidence_ids),
            "confidence": round(self.confidence, 3),
            "status": self.status,
        }


def build_relationships(topology, ctx, evidence_store) -> list[KnowledgeRelationship]:
    """Build knowledge relationships from M03 relationships plus structural rules."""
    relationships: list[KnowledgeRelationship] = []
    seen: set[tuple[str, str, str, str]] = set()

    def add(rel: KnowledgeRelationship) -> None:
        key = (rel.source, rel.target, rel.kind, rel.via_net)
        if key not in seen:
            seen.add(key)
            relationships.append(rel)

    # From M03 relationships.
    if topology is not None:
        for rel in topology.relationships:
            kind = _M03_TO_M09.get(rel.kind)
            if kind is None:
                continue
            evidence_id = evidence_store.add(
                kind="RULE",
                source_module="circuit",
                source_object_id=f"{rel.source}->{rel.target}",
                description=f"{rel.kind} via {rel.via_net}: " + "; ".join(rel.evidence[:2]),
                provenance="RULE_INFERRED",
                confidence=rel.confidence,
                data={"m03_kind": rel.kind, "via_net": rel.via_net},
            )
            add(KnowledgeRelationship(
                source=rel.source,
                target=rel.target,
                kind=kind,
                via_net=rel.via_net,
                evidence_ids=[evidence_id],
                confidence=rel.confidence,
            ))

    # POWERED_BY: component power_in pin on a power net.
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        for pin in comp.pins:
            if pin.electrical_type.strip().lower() != "power_in":
                continue
            net = ctx.pin_net.get((comp.reference, pin.number))
            if net and net in power_nets:
                evidence_id = evidence_store.add(
                    kind="PARSER",
                    source_module="kicad",
                    source_object_id=f"{comp.reference}.{pin.number}",
                    description=f"{comp.reference} pin {pin.number} ({pin.name}) is power_in on {net}",
                    provenance="LIBRARY_DERIVED",
                    confidence=0.9,
                    data={"net": net},
                )
                add(KnowledgeRelationship(
                    source=comp.reference,
                    target=net,
                    kind="POWERED_BY",
                    via_net=net,
                    evidence_ids=[evidence_id],
                    confidence=0.9,
                ))

    # SHARES_REFERENCE_GROUND: components on the same ground net.
    ground_nets = ctx.ground_nets()
    for net in sorted(ground_nets):
        refs = sorted(ctx.refs_on(net))
        if len(refs) < 2:
            continue
        evidence_id = evidence_store.add(
            kind="PARSER",
            source_module="kicad",
            source_object_id=net,
            description=f"Ground net {net} shared by {len(refs)} components",
            provenance="LIBRARY_DERIVED",
            confidence=0.85,
            data={"net": net, "components": refs},
        )
        for i, source in enumerate(refs):
            for target in refs[i + 1:]:
                add(KnowledgeRelationship(
                    source=source,
                    target=target,
                    kind="SHARES_REFERENCE_GROUND",
                    via_net=net,
                    evidence_ids=[evidence_id],
                    confidence=0.85,
                ))

    return relationships
