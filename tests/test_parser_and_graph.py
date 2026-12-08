from pathlib import Path

import yaml

from phase1.analysis import classify_components
from phase1.graph import build_connectivity_graph
from phase1.kicad import parse_netlist_xml

ROOT = Path(__file__).resolve().parents[1]


def test_parse_netlist():
    data = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    comps, nets, meta = data.components, data.nets, data.meta
    assert len(comps) == 3
    assert len(nets) == 2
    assert meta["tool"] == "eeschema"
    u1 = next(c for c in comps if c.reference == "U1")
    assert any(p.net == "CAN_TX" for p in u1.pins)


def test_graph_contains_connectivity():
    data = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    graph = build_connectivity_graph(data.components, data.nets)
    assert any(n["id"] == "net:1:CAN_TX" for n in graph["nodes"])
    assert any(e["type"] == "CONNECTED_TO" for e in graph["edges"])


def test_classification_is_explainable():
    data = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    rules = yaml.safe_load((ROOT / "src/phase1/config/block_rules.yaml").read_text())["rules"]
    classify_components(data.components, rules)
    mapping = {c.reference: c.block for c in data.components}
    assert mapping["U1"] == "MCU"
    assert mapping["U2"] == "COMMUNICATION"
    assert mapping["J1"] == "CONNECTOR"
    assert all(c.block_evidence for c in data.components)
