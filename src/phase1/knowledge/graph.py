"""Circuit Knowledge Graph (M09.7).

Two separate layers:
- Electrical Graph: only real electrical connectivity from the netlist.
- Engineering Knowledge Graph: functions, relationships, datasheet parameters,
  rules and evidence inferred from topology and rules.

The two layers are never mixed: electrical edges come only from the parser,
knowledge edges only from analysis with evidence.
"""
from __future__ import annotations

ELECTRICAL_EDGE_TYPES = {"HAS_PIN", "CONNECTED_TO", "POWERED_BY_ELECTRICAL"}

KNOWLEDGE_NODE_TYPES = {
    "component", "pin", "net", "functional_block", "circuit_function",
    "datasheet_parameter", "engineering_rule", "evidence", "power_domain",
    "signal_path",
}

KNOWLEDGE_EDGE_TYPES = {
    "BELONGS_TO", "POWERED_BY", "CONTROLLED_BY", "SIGNAL_CONDITIONED_BY",
    "DRIVES", "PROTECTS", "MEASURES", "FEEDBACK_TO", "COMMUNICATES_WITH",
    "DEPENDS_ON", "CONVERTS_VOLTAGE", "CONVERTS_SIGNAL",
    "SHARES_REFERENCE_GROUND", "HAS_PARAMETER", "EVALUATED_BY", "SUPPORTED_BY",
}


def build_knowledge_graph(
    electrical_graph: dict,
    component_knowledge,
    functions,
    relationships,
    rule_evaluations,
    evidence_store,
) -> dict:
    """Build the two-layer knowledge graph."""
    electrical_nodes = list(electrical_graph.get("nodes", []))
    electrical_edges = [
        e for e in electrical_graph.get("edges", [])
        if e.get("type") in {"HAS_PIN", "CONNECTED_TO"}
    ]

    knowledge_nodes: list[dict] = []
    knowledge_edges: list[dict] = []
    node_ids: set[str] = set()

    def add_node(node: dict) -> None:
        if node["id"] not in node_ids:
            node_ids.add(node["id"])
            knowledge_nodes.append(node)

    def add_edge(source: str, target: str, edge_type: str, **extra) -> None:
        edge = {"source": source, "target": target, "type": edge_type}
        edge.update(extra)
        knowledge_edges.append(edge)

    # Circuit function nodes.
    for function in functions:
        function_node = f"function:{function.function_id}"
        add_node({
            "id": function_node,
            "type": "circuit_function",
            "function_id": function.function_id,
            "name": function.function_name,
            "category": function.category,
            "review_status": function.review_status,
        })
        for ref in function.main_components:
            add_edge(f"component:{ref}", function_node, "BELONGS_TO",
                     role="main", evidence_ids=function.evidence_ids)
        for ref in function.supporting_components:
            add_edge(f"component:{ref}", function_node, "BELONGS_TO",
                     role="supporting", evidence_ids=function.evidence_ids)

    # Knowledge relationship edges.
    for rel in relationships:
        add_edge(f"component:{rel.source}", f"component:{rel.target}",
                 rel.kind, via_net=rel.via_net,
                 evidence_ids=rel.evidence_ids, confidence=rel.confidence,
                 status=rel.status)

    # Datasheet parameter nodes.
    for knowledge in component_knowledge:
        params = (
            knowledge.electrical_characteristics
            + knowledge.absolute_maximum_ratings
            + knowledge.recommended_operating
        )
        for param in params:
            param_node = f"param:{knowledge.reference}:{param.name}"
            add_node({
                "id": param_node,
                "type": "datasheet_parameter",
                "name": param.name,
                "value": param.value,
                "unit": param.unit,
                "provenance": param.provenance,
                "source": param.source,
            })
            add_edge(f"component:{knowledge.reference}", param_node, "HAS_PARAMETER")

    # Engineering rule nodes and evaluations.
    for evaluation in rule_evaluations:
        rule_node = f"rule:{evaluation.rule_id}"
        add_node({
            "id": rule_node,
            "type": "engineering_rule",
            "rule_id": evaluation.rule_id,
            "category": evaluation.category,
            "severity": evaluation.severity,
        })
        add_edge(f"component:{evaluation.subject}", rule_node, "EVALUATED_BY",
                 status=evaluation.status, message=evaluation.message)

    # Evidence nodes.
    for record in evidence_store.all():
        evidence_node = f"evidence:{record.evidence_id}"
        add_node({
            "id": evidence_node,
            "type": "evidence",
            "kind": record.kind,
            "provenance": record.provenance,
            "description": record.description,
        })

    return {
        "schema_version": 1,
        "electrical_graph": {
            "node_count": len(electrical_nodes),
            "edge_count": len(electrical_edges),
            "nodes": electrical_nodes,
            "edges": electrical_edges,
        },
        "knowledge_graph": {
            "node_count": len(knowledge_nodes),
            "edge_count": len(knowledge_edges),
            "node_types": sorted({n["type"] for n in knowledge_nodes}),
            "edge_types": sorted({e["type"] for e in knowledge_edges}),
            "nodes": knowledge_nodes,
            "edges": knowledge_edges,
        },
    }


# --- queries --------------------------------------------------------------

def component_functions(graph: dict, reference: str) -> list[str]:
    """Functions a component belongs to."""
    return sorted({
        e["target"].split(":", 1)[1]
        for e in graph["knowledge_graph"]["edges"]
        if e["type"] == "BELONGS_TO" and e["source"] == f"component:{reference}"
    })


def function_components(graph: dict, function_id: str) -> dict:
    """Main and supporting components of a function."""
    main, supporting = [], []
    for edge in graph["knowledge_graph"]["edges"]:
        if edge["type"] != "BELONGS_TO" or edge["target"] != f"function:{function_id}":
            continue
        ref = edge["source"].split(":", 1)[1]
        if edge.get("role") == "main":
            main.append(ref)
        else:
            supporting.append(ref)
    return {"main": sorted(main), "supporting": sorted(supporting)}


def powered_components(graph: dict) -> dict[str, list[str]]:
    """Power net -> components powered from it."""
    result: dict[str, list[str]] = {}
    for edge in graph["knowledge_graph"]["edges"]:
        if edge["type"] != "POWERED_BY":
            continue
        ref = edge["source"].split(":", 1)[1]
        net = edge["target"]
        result.setdefault(net, []).append(ref)
    return {net: sorted(refs) for net, refs in sorted(result.items())}


def signal_destinations(graph: dict, source: str) -> list[dict]:
    """Signal relationships originating from a component."""
    kinds = {"COMMUNICATES_WITH", "DRIVES", "SIGNAL_CONDITIONED_BY"}
    return [
        {"target": e["target"].split(":", 1)[1], "kind": e["type"],
         "via_net": e.get("via_net", "")}
        for e in graph["knowledge_graph"]["edges"]
        if e["source"] == f"component:{source}" and e["type"] in kinds
    ]


def component_parameters(graph: dict, reference: str) -> list[dict]:
    """Datasheet parameters attached to a component."""
    param_ids = {
        e["target"] for e in graph["knowledge_graph"]["edges"]
        if e["type"] == "HAS_PARAMETER" and e["source"] == f"component:{reference}"
    }
    return [
        n for n in graph["knowledge_graph"]["nodes"]
        if n["id"] in param_ids
    ]


def rule_findings(graph: dict) -> list[dict]:
    """Rule evaluations that did not pass."""
    return [
        {"subject": e["source"].split(":", 1)[1], "rule": e["target"].split(":", 1)[1],
         "status": e.get("status", ""), "message": e.get("message", "")}
        for e in graph["knowledge_graph"]["edges"]
        if e["type"] == "EVALUATED_BY" and e.get("status") not in {"PASS"}
    ]
