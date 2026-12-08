"""M09 knowledge graph tests: two layers, queries, provenance."""
from pathlib import Path

from phase1.blocks import build_hierarchy, classify_blocks, load_block_config
from phase1.circuit import analyze_topology
from phase1.circuit.helpers import CircuitContext
from phase1.graph import build_connectivity_graph
from phase1.kicad import parse_netlist_xml
from phase1.knowledge import (
    EvidenceStore,
    build_component_knowledge,
    build_functions,
    build_knowledge_graph,
    build_relationships,
    component_functions,
    component_parameters,
    evaluate_rules,
    function_components,
    load_knowledge_rules,
    powered_components,
    rule_findings,
    signal_destinations,
)
from phase1.understanding import analyze_topologies

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _graph(name="stm32_can"):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    topology = analyze_topology(data.components, data.nets)
    ctx = CircuitContext(data.components, data.nets)
    config = load_block_config(ROOT / "src" / "phase1" / "config" / "block_hierarchy.yaml")
    assignments = classify_blocks(data.components, topology, config)
    blocks = build_hierarchy(data.components, data.nets, assignments, config)
    electrical = build_connectivity_graph(data.components, data.nets, topology)

    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    functions = build_functions(topology, blocks, store)
    relationships = build_relationships(topology, ctx, store)
    rules = load_knowledge_rules(ROOT / "src" / "phase1" / "config" / "knowledge_rules.yaml")
    evaluations = evaluate_rules(rules, ctx, knowledge, store)

    graph = build_knowledge_graph(
        electrical, knowledge, functions, relationships, evaluations, store
    )
    return data, graph, functions, relationships


def test_graph_has_two_separate_layers():
    _, graph, _, _ = _graph()
    assert "electrical_graph" in graph
    assert "knowledge_graph" in graph
    electrical_types = {e["type"] for e in graph["electrical_graph"]["edges"]}
    knowledge_types = {e["type"] for e in graph["knowledge_graph"]["edges"]}
    # Electrical edges never appear in the knowledge layer and vice versa.
    assert electrical_types <= {"HAS_PIN", "CONNECTED_TO"}
    assert not (knowledge_types & {"HAS_PIN", "CONNECTED_TO"})


def test_knowledge_graph_node_types():
    _, graph, _, _ = _graph()
    types = set(graph["knowledge_graph"]["node_types"])
    assert "circuit_function" in types
    assert "engineering_rule" in types
    assert "evidence" in types


def test_component_functions_query():
    _, graph, _, _ = _graph()
    functions = component_functions(graph, "U2")
    assert "CAN" in functions


def test_function_components_query():
    _, graph, _, _ = _graph()
    components = function_components(graph, "CAN")
    assert "U2" in components["main"]


def test_powered_components_query():
    _, graph, _, _ = _graph()
    powered = powered_components(graph)
    assert powered
    all_refs = {ref for refs in powered.values() for ref in refs}
    assert "U1" in all_refs


def test_signal_destinations_query():
    _, graph, _, _ = _graph()
    destinations = signal_destinations(graph, "U2")
    assert any(d["target"] == "U1" for d in destinations)


def test_component_parameters_empty_without_datasheet():
    _, graph, _, _ = _graph()
    assert component_parameters(graph, "U2") == []


def test_rule_findings_query():
    _, graph, _, _ = _graph()
    findings = rule_findings(graph)
    for finding in findings:
        assert finding["status"] != "PASS"


def test_graph_edges_carry_evidence_ids():
    _, graph, _, _ = _graph()
    for edge in graph["knowledge_graph"]["edges"]:
        if edge["type"] in {"BELONGS_TO", "POWERED_BY", "COMMUNICATES_WITH"}:
            assert edge.get("evidence_ids") is not None


def test_graph_is_json_serializable():
    import json
    _, graph, _, _ = _graph()
    json.dumps(graph)
