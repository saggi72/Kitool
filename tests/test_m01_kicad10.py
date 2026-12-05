"""Tests for KiCad 10 netlist format features (M01 extension).

KiCad 10 exports:
- unconnected pins as nets named 'unconnected-(REF-PIN-PadN)'
- pin electrical types with a '+no_connect' suffix
- per-unit pin membership in <comp><units><unit name=...>
"""
from pathlib import Path

from phase1.enums import PinStatus
from phase1.kicad import is_unconnected_net_name, parse_netlist_xml
from phase1.parser_validator import validate_netlist

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def test_unconnected_net_name_detection():
    assert is_unconnected_net_name("unconnected-(J1-P6-Pad6)")
    assert is_unconnected_net_name("unconnected-(U1-Pad1)")
    assert not is_unconnected_net_name("GND")
    assert not is_unconnected_net_name("Net-(C1-Pad1)")


def test_kicad10_unconnected_marker_nets_are_not_connected():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    by_ref = {c.reference: c for c in data.components}

    j1 = by_ref["J1"]
    pins = {p.number: p for p in j1.pins}
    # Pin 1 is on an unconnected-marker net with +no_connect.
    assert pins["1"].status == PinStatus.UNCONNECTED.value
    assert pins["1"].status_basis == "UNCONNECTED_NET_MARKER"
    assert pins["1"].no_connect is True
    assert pins["1"].net is None
    # Pin 2 is a real connection.
    assert pins["2"].status == PinStatus.CONNECTED.value
    assert pins["2"].net == "SIG_A"

    # Marker nets are separated from real nets.
    assert len(data.unconnected_nets) == 1
    assert data.unconnected_nets[0].name == "unconnected-(J1-P1-Pad1)"


def test_kicad10_units_are_parsed():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    by_ref = {c.reference: c for c in data.components}
    u1 = by_ref["U1"]
    # Only unit A is placed in this design.
    assert u1.units == ["A"]
    assert u1.pin_units["1"] == ["A"]
    assert u1.pin_units["8"] == ["A"]


def test_kicad10_unit_not_placed_pin_is_unknown():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    by_ref = {c.reference: c for c in data.components}
    u1 = by_ref["U1"]
    pins = {p.number: p for p in u1.pins}
    # Unit A is placed; unit B pins are not placed -> UNKNOWN, not UNCONNECTED.
    assert pins["3"].status == PinStatus.UNKNOWN.value
    assert pins["3"].status_basis == "UNIT_NOT_PLACED"
    # Unit A pin 2 is placed but absent from nets -> UNCONNECTED.
    assert pins["2"].status == PinStatus.UNCONNECTED.value
    assert pins["2"].status_basis == "PLACED_PIN_ABSENT_FROM_NETS"


def test_kicad10_no_connect_suffix_is_stripped_from_type():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    by_ref = {c.reference: c for c in data.components}
    j1 = by_ref["J1"]
    pins = {p.number: p for p in j1.pins}
    assert pins["1"].electrical_type == "passive"
    assert pins["1"].no_connect is True


def test_kicad10_validator_ignores_marker_nets_for_single_node_rule():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    findings = validate_netlist(data)
    # The unconnected marker net must not trigger INP-009/INP-014.
    subjects = {f.subject for f in findings if f.rule_id in {"INP-009", "INP-014"}}
    assert "unconnected-(J1-P1-Pad1)" not in subjects


def test_kicad10_unconnected_pins_reported_as_info():
    data = parse_netlist_xml(FIXTURES / "kicad10_format.xml")
    findings = validate_netlist(data)
    unconnected = [f for f in findings if f.rule_id == "INP-005"]
    assert any(f.subject == "J1" for f in unconnected)
