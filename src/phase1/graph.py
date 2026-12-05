def build_connectivity_graph(components, nets) -> dict:
    nodes, edges = [], []
    for c in components:
        nodes.append({
            "id": f"component:{c.reference}",
            "type": "component",
            "reference": c.reference,
            "value": c.value,
            "block": c.block,
        })
        for p in c.pins:
            nodes.append({
                "id": f"pin:{c.reference}:{p.number}",
                "type": "pin",
                "reference": c.reference,
                "number": p.number,
                "name": p.name,
                "net": p.net,
                "logic": p.logic,
            })
            edges.append({
                "source": f"component:{c.reference}",
                "target": f"pin:{c.reference}:{p.number}",
                "type": "HAS_PIN",
            })
    for n in nets:
        net_id = f"net:{n.code}:{n.name}"
        nodes.append({"id": net_id, "type": "net", "name": n.name, "code": n.code})
        for nd in n.nodes:
            pin_id = f"pin:{nd['reference']}:{nd['pin']}"
            edges.append({"source": pin_id, "target": net_id, "type": "CONNECTED_TO"})
    return {"schema_version": 1, "nodes": nodes, "edges": edges}
