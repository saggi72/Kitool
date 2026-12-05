"""Connectivity graph construction (M04).

Nodes: component, pin, net and functional block.
Edges: HAS_PIN, CONNECTED_TO, BELONGS_TO, POWERED_BY, DEPENDS_ON, SIGNAL_TO.

Electrical edges (CONNECTED_TO, POWERED_BY) are only created from netlist
evidence. Functional edges (BELONGS_TO, DEPENDS_ON, SIGNAL_TO) are only
created from circuit analysis evidence; they never add electrical connections.
"""
from __future__ import annotations

from .circuit.helpers import CircuitContext
from .models import Component, Net

# Relationship kinds that map to graph edge types.
_RELATIONSHIP_EDGE_TYPES = {
    "SIGNAL_TO": "SIGNAL_TO",
    "DRIVES": "DEPENDS_ON",
    "CLOCKS": "DEPENDS_ON",
    "RESETS": "DEPENDS_ON",
    "FEEDBACK": "DEPENDS_ON",
    "SENSES": "DEPENDS_ON",
    "PROTECTS": "DEPENDS_ON",
}


def build_connectivity_graph(
    components: list[Component],
    nets: list[Net],
    topology=None,
) -> dict:
    """Build the multi-type connectivity graph.

    topology is an optional circuit.TopologyResult; when provided, block nodes,
    BELONGS_TO edges and functional edges are added from its evidence.
    """
    nodes: list[dict] = []
    edges: list[dict] = []
    node_ids: set[str] = set()

    def add_node(node: dict) -> None:
        if node["id"] not in node_ids:
            node_ids.add(node["id"])
            nodes.append(node)

    def add_edge(source: str, target: str, edge_type: str, **extra) -> None:
        edge = {"source": source, "target": target, "type": edge_type}
        edge.update(extra)
        edges.append(edge)

    for c in components:
        add_node({
            "id": f"component:{c.reference}",
            "type": "component",
            "reference": c.reference,
            "value": c.value,
            "block": c.block,
        })
        for p in c.pins:
            add_node({
                "id": f"pin:{c.reference}:{p.number}",
                "type": "pin",
                "reference": c.reference,
                "number": p.number,
                "name": p.name,
                "net": p.net,
                "status": p.status,
                "logic": p.logic,
            })
            add_edge(f"component:{c.reference}", f"pin:{c.reference}:{p.number}", "HAS_PIN")

    for n in nets:
        net_id = f"net:{n.code}:{n.name}"
        add_node({"id": net_id, "type": "net", "name": n.name, "code": n.code})
        for nd in n.nodes:
            pin_id = f"pin:{nd['reference']}:{nd['pin']}"
            if pin_id in node_ids:
                add_edge(pin_id, net_id, "CONNECTED_TO")

    # Block nodes and BELONGS_TO edges from component classification.
    for c in components:
        block_id = f"block:{c.block}"
        add_node({"id": block_id, "type": "block", "name": c.block})
        add_edge(f"component:{c.reference}", block_id, "BELONGS_TO",
                 confidence=c.block_confidence, evidence=list(c.block_evidence))

    # POWERED_BY: component has a power_in pin on a power net.
    ctx = CircuitContext(components=components, nets=nets)
    power_nets = ctx.power_nets()
    for c in components:
        for p in c.pins:
            if p.electrical_type.strip().lower() != "power_in":
                continue
            net_name = ctx.pin_net.get((c.reference, p.number))
            if net_name and net_name in power_nets:
                add_edge(f"component:{c.reference}", f"net:{ctx.nets_by_name[net_name].code}:{net_name}",
                         "POWERED_BY", pin=p.number)

    # Functional edges from circuit analysis evidence.
    if topology is not None:
        for rel in topology.relationships:
            edge_type = _RELATIONSHIP_EDGE_TYPES.get(rel.kind)
            if edge_type is None:
                continue
            add_edge(f"component:{rel.source}", f"component:{rel.target}",
                     edge_type, via_net=rel.via_net,
                     relationship=rel.kind,
                     confidence=rel.confidence,
                     evidence=list(rel.evidence))

    return {
        "schema_version": 1,
        "nodes": nodes,
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }
