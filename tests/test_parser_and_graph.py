from pathlib import Path
from phase1.kicad import parse_netlist_xml
from phase1.graph import build_connectivity_graph
from phase1.analysis import classify_components, build_findings
import yaml

ROOT = Path(__file__).resolve().parents[1]

def test_parse_netlist():
    comps, nets, meta = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    assert len(comps) == 3
    assert len(nets) == 2
    assert meta["tool"] == "eeschema"
    u1 = next(c for c in comps if c.reference == "U1")
    assert u1.pins[0].net == "CAN_TX"

def test_graph_contains_connectivity():
    comps, nets, _ = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    graph = build_connectivity_graph(comps, nets)
    assert any(n["id"] == "net:1:CAN_TX" for n in graph["nodes"])
    assert any(e["type"] == "CONNECTED_TO" for e in graph["edges"])

def test_classification_is_explainable():
    comps, nets, _ = parse_netlist_xml(ROOT / "tests/fixtures/minimal_netlist.xml")
    rules = yaml.safe_load((ROOT / "config/block_rules.yaml").read_text())["rules"]
    classify_components(comps, rules)
    mapping = {c.reference: c.block for c in comps}
    assert mapping["U1"] == "MCU"
    assert mapping["U2"] == "COMMUNICATION"
    assert mapping["J1"] == "CONNECTOR"
    assert all(c.block_evidence for c in comps)
