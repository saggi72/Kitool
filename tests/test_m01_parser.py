import shutil
from pathlib import Path

import pytest

import phase1.kicad as kicad_mod
from phase1.enums import PinDefinitionStatus, PinStatus
from phase1.kicad import KiCadError, export_netlist, parse_netlist_xml
from phase1.parser_validator import validate_netlist

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _rule_ids(findings):
    return {f.rule_id for f in findings}


def _findings_for(findings, rule_id):
    return [f for f in findings if f.rule_id == rule_id]


def test_parse_all_representative_fixtures():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        data = parse_netlist_xml(FIXTURES / f"{name}.xml")
        assert data.components, name
        assert data.nets, name
        assert data.libparts, name
        for comp in data.components:
            assert comp.libpart_found, f"{name}:{comp.reference}"


def test_pin_status_connected_unconnected_unknown():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    by_ref = {c.reference: c for c in data.components}

    u1 = by_ref["U1"]
    pins = {p.number: p for p in u1.pins}
    assert pins["1"].status == PinStatus.CONNECTED.value
    assert pins["2"].status == PinStatus.CONNECTED.value
    # Multi-unit library part: absent pin cannot be proven unconnected.
    assert pins["3"].status == PinStatus.UNKNOWN.value
    assert pins["3"].status_basis == "MULTI_UNIT_AMBIGUOUS"

    u1b = by_ref["U1B"]
    assert all(p.status == PinStatus.UNKNOWN.value for p in u1b.pins)

    u4 = by_ref["U4"]
    u4_pins = {p.number: p for p in u4.pins}
    assert u4_pins["1"].status == PinStatus.UNCONNECTED.value
    assert u4_pins["1"].status_basis == "LIBPART_PIN_ABSENT_FROM_NETS"
    # Connected pin absent from the library definition is still CONNECTED.
    assert u4_pins["5"].status == PinStatus.CONNECTED.value
    assert u4_pins["5"].library_defined is False


def test_component_metadata_properties_sheetpath_uuid():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    u1 = next(c for c in data.components if c.reference == "U1")
    assert u1.properties["MPN"] == "ABC123"
    assert u1.sheet_path == "/Main/"
    assert u1.sheet_path_tstamps == "/0001/"
    assert u1.uuid == "uuid-u1"
    assert u1.unit == "1"
    assert u1.description == "Multi unit part"


def test_duplicate_reference_is_reported_not_silently_dropped():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    assert data.duplicate_references == ["U2"]
    findings = validate_netlist(data)
    dup = _findings_for(findings, "INP-001")
    assert [f.subject for f in dup] == ["U2"]
    assert dup[0].severity == "ERROR"


def test_orphan_net_node_is_reported():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    assert any(n["reference"] == "U9" for n in data.orphan_net_nodes)
    findings = validate_netlist(data)
    orphan = _findings_for(findings, "INP-008")
    assert orphan and orphan[0].subject == "U9.1"


def test_net_with_fewer_than_two_nodes_and_driven_single_node():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    assert any(f.subject == "SOLO" for f in _findings_for(findings, "INP-009"))
    driven = _findings_for(findings, "INP-014")
    assert any(f.subject == "SOLO" for f in driven)


def test_pin_assigned_to_two_nets():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    multi = _findings_for(findings, "INP-010")
    assert any(f.subject == "U1.2" for f in multi)


def test_duplicate_library_pin_definition():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    dup = _findings_for(findings, "INP-011")
    assert any(f.subject == "Test:Dup" for f in dup)


def test_pin_absent_from_library_definition():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    missing = _findings_for(findings, "INP-007")
    assert any(f.subject == "U4" and "5" in f.evidence["pins"] for f in missing)


def test_missing_footprint_and_incomplete_pin_definition():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    assert any(f.subject == "U4" for f in _findings_for(findings, "INP-002"))
    incomplete = _findings_for(findings, "INP-013")
    assert any(f.subject == "U5" for f in incomplete)
    u5 = next(c for c in data.components if c.reference == "U5")
    assert u5.pin_definition_status == PinDefinitionStatus.PARTIAL.value


def test_unknown_pin_status_finding():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data)
    unknown = _findings_for(findings, "INP-012")
    assert any(f.subject == "U1" for f in unknown)


def test_severity_comes_from_configuration():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    findings = validate_netlist(data, {"INP-002": "ERROR"})
    assert all(f.severity == "ERROR" for f in _findings_for(findings, "INP-002"))


def test_missing_library_part_definition():
    data = parse_netlist_xml(FIXTURES / "edge_cases.xml")
    u6 = next(c for c in data.components if c.reference == "U6")
    assert u6.libpart_found is False
    assert u6.pin_definition_status == PinDefinitionStatus.MISSING.value
    findings = validate_netlist(data)
    assert any(f.subject == "U6" for f in _findings_for(findings, "INP-006"))


def test_export_netlist_requests_kicadxml_format(tmp_path, monkeypatch):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    calls = []

    class FakeProc:
        def __init__(self, cmd):
            self.returncode = 0
            self.stdout = "10.0.4" if cmd[1:] == ["version"] else ""
            self.stderr = ""

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if "netlist" in cmd:
            out = Path(cmd[cmd.index("-o") + 1])
            out.write_text("<export/>", encoding="utf-8")
        return FakeProc(cmd)

    monkeypatch.setattr(kicad_mod, "find_kicad_cli", lambda explicit=None: "kicad-cli")
    monkeypatch.setattr(kicad_mod.subprocess, "run", fake_run)

    out, version = export_netlist(schematic)
    try:
        export_cmd = calls[0]
        assert "--format" in export_cmd
        assert export_cmd[export_cmd.index("--format") + 1] == "kicadxml"
        assert version == "10.0.4"
    finally:
        shutil.rmtree(out.parent, ignore_errors=True)


def test_export_netlist_fails_clearly_on_missing_schematic(tmp_path):
    with pytest.raises(KiCadError, match="does not exist"):
        export_netlist(tmp_path / "missing.kicad_sch")


def test_parse_invalid_xml_raises_kicad_error(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<export><unclosed>", encoding="utf-8")
    with pytest.raises(KiCadError, match="Cannot parse"):
        parse_netlist_xml(bad)
