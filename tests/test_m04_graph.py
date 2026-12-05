from pathlib import Path

from phase1.circuit import analyze_topology
from phase1.graph import build_connectivity_graph
from phase1.graph_analyzer import (
    analyze_graph,
    connected_components,
    feedback_loops,
    isolated_components,
    net_fanout,
    power_distribution_paths,
    signal_path,
)
from phase1.kicad import parse_netlist_xml

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _graph(name: str, with_topology: bool = True):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    topology = analyze_topology(data.components, data.nets) if with_topology else None
    return data, build_connectivity_graph(data.components, data.nets, topology)


def _edge_types(graph):
    return {e["type"] for e in graph["edges"]}


def test_graph_has_all_node_types():
    _, graph = _graph("stm32_can")
    types = {n["type"] for n in graph["nodes"]}
    assert {"component", "pin", "net", "block"} <= types


def test_graph_has_all_edge_types():
    _, graph = _graph("stm32_can")
    types = _edge_types(graph)
    assert {"HAS_PIN", "CONNECTED_TO", "BELONGS_TO", "POWERED_BY",
            "DEPENDS_ON", "SIGNAL_TO"} <= types


def test_connected_to_only_uses_real_net_nodes():
    data, graph = _graph("stm32_can")
    pin_ids = {n["id"] for n in graph["nodes"] if n["type"] == "pin"}
    net_ids = {n["id"] for n in graph["nodes"] if n["type"] == "net"}
    for edge in graph["edges"]:
        if edge["type"] == "CONNECTED_TO":
            assert edge["source"] in pin_ids
            assert edge["target"] in net_ids

    # Every netlist node must produce exactly one CONNECTED_TO edge.
    expected = sum(len(n.nodes) for n in data.nets)
    actual = sum(1 for e in graph["edges"] if e["type"] == "CONNECTED_TO")
    assert actual == expected


def test_belongs_to_edges_match_component_blocks():
    data, graph = _graph("mixed_signal")
    blocks = {c.reference: c.block for c in data.components}
    belongs = {
        e["source"].split(":", 1)[1]: e["target"].split(":", 1)[1]
        for e in graph["edges"] if e["type"] == "BELONGS_TO"
    }
    assert belongs == blocks


def test_powered_by_edges_point_to_power_nets():
    _, graph = _graph("stm32_can")
    powered = [e for e in graph["edges"] if e["type"] == "POWERED_BY"]
    assert powered
    for edge in powered:
        assert edge["target"].startswith("net:")
        assert edge["target"].split(":", 2)[-1] in {"3V3", "GND"}


def test_functional_edges_carry_evidence():
    _, graph = _graph("mixed_signal")
    functional = [e for e in graph["edges"]
                  if e["type"] in {"DEPENDS_ON", "SIGNAL_TO"}]
    assert functional
    for edge in functional:
        assert edge["evidence"]
        assert edge["via_net"]


def test_net_fanout_counts_pins():
    _, graph = _graph("stm32_can")
    fanout = net_fanout(graph)
    assert fanout["net:1:3V3"] == 5
    assert fanout["net:2:GND"] == 4


def test_isolated_component_detection():
    _, graph = _graph("stm32_can")
    isolated = isolated_components(graph)
    # SWDIO/SWCLK single-node nets do not connect U1 to another component.
    assert "U1" not in isolated
    assert isolated == []


def test_connected_components_grouping():
    _, graph = _graph("stm32_can")
    groups = connected_components(graph)
    assert len(groups) == 1
    assert set(groups[0]) == {"U1", "U2", "Y1", "C1", "R1", "J1"}


def test_signal_path_between_mcu_and_transceiver():
    _, graph = _graph("stm32_can")
    path = signal_path(graph, "U1", "U2")
    assert path[0] == "U1"
    assert path[-1] == "U2"
    assert len(path) == 2


def test_signal_path_returns_empty_for_unknown_reference():
    _, graph = _graph("stm32_can")
    assert signal_path(graph, "U1", "U99") == []


def test_power_distribution_paths():
    _, graph = _graph("mixed_signal")
    paths = power_distribution_paths(graph)
    assert "3V3" in paths
    assert "U1" in paths["3V3"]


def test_feedback_loops():
    _, graph = _graph("dcdc_converter")
    loops = feedback_loops(graph)
    assert loops
    assert all(loop["source"] == "U1" for loop in loops)


def test_analyze_graph_summary_is_json_friendly():
    import json
    _, graph = _graph("mixed_signal")
    summary = analyze_graph(graph)
    json.dumps(summary)
    assert summary["analysis_note"]
    assert summary["connected_component_groups"]


def test_graph_without_topology_has_no_functional_edges():
    _, graph = _graph("stm32_can", with_topology=False)
    types = _edge_types(graph)
    assert "DEPENDS_ON" not in types
    assert "SIGNAL_TO" not in types
    assert "BELONGS_TO" in types
