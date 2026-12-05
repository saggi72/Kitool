from pathlib import Path

from phase1.circuit import analyze_topology
from phase1.kicad import parse_netlist_xml

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _analyze(name: str):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    return data, analyze_topology(data.components, data.nets)


def _kinds(result):
    return {i.kind for i in result.insights}


def _insight(result, kind):
    return [i for i in result.insights if i.kind == kind]


def _rels(result, kind):
    return [r for r in result.relationships if r.kind == kind]


def _analysis(result, ref):
    return next(a for a in result.component_analysis if a.reference == ref)


def test_dcdc_converter_power_chain():
    _, result = _analyze("dcdc_converter")
    kinds = _kinds(result)
    assert "POWER_INPUT" in kinds
    assert "FUSE" in kinds
    assert "TVS_PROTECTION" in kinds
    assert "DC_DC_BUCK" in kinds
    assert "FEEDBACK_DIVIDER" in kinds

    buck = _insight(result, "DC_DC_BUCK")[0]
    assert "U1" in buck.components
    assert "L1" in buck.components
    assert buck.status == "SUGGESTED"
    assert buck.evidence

    divider = _insight(result, "FEEDBACK_DIVIDER")[0]
    assert set(divider.components) == {"R1", "R2", "U1"}


def test_dcdc_relationships_feedback_and_protection():
    _, result = _analyze("dcdc_converter")
    feedback = {(r.source, r.target) for r in _rels(result, "FEEDBACK")}
    assert ("U1", "R1") in feedback
    assert ("U1", "R2") in feedback
    protects = {(r.source, r.target) for r in _rels(result, "PROTECTS")}
    assert ("F1", "U1") in protects
    assert ("D1", "J1") in protects


def test_stm32_can_mcu_clock_reset_decoupling_comm():
    _, result = _analyze("stm32_can")
    kinds = _kinds(result)
    assert "MCU" in kinds
    assert "CLOCK" in kinds
    assert "RESET" in kinds
    assert "DECOUPLING" in kinds
    assert "CAN" in kinds
    assert "UART" not in kinds  # CAN transceiver must not be double-labelled UART

    clock = _insight(result, "CLOCK")[0]
    assert set(clock.components) == {"U1", "Y1"}

    can = _insight(result, "CAN")[0]
    assert can.components == ["U2"]

    clocks = {(r.source, r.target) for r in _rels(result, "CLOCKS")}
    assert ("U1", "Y1") in clocks
    signal = {(r.source, r.target) for r in _rels(result, "SIGNAL_TO")}
    assert ("U2", "U1") in signal


def test_analog_sensor_conditioning_chain():
    _, result = _analyze("analog_sensor")
    kinds = _kinds(result)
    assert "OPAMP" in kinds
    assert "ADC" in kinds
    assert "SENSOR" in kinds
    assert "RC_FILTER" in kinds

    sensor = _insight(result, "SENSOR")[0]
    assert sensor.components == ["R2"]  # NTC thermistor, not the pull-up resistor

    senses = {(r.source, r.target) for r in _rels(result, "SENSES")}
    assert ("R2", "U1") in senses


def test_mosfet_driver_chain():
    _, result = _analyze("mosfet_driver")
    kinds = _kinds(result)
    assert "GATE_DRIVER" in kinds
    assert "MOSFET" in kinds
    assert "GATE_NETWORK" in kinds

    drives = {(r.source, r.target) for r in _rels(result, "DRIVES")}
    assert ("U1", "Q1") in drives

    fet = _analysis(result, "Q1")
    assert "ACTUATOR_DRIVER" in fet.roles


def test_mixed_signal_board_has_all_domains():
    _, result = _analyze("mixed_signal")
    kinds = _kinds(result)
    for expected in ("POWER_INPUT", "DC_DC_BUCK", "FEEDBACK_DIVIDER", "MCU",
                     "DECOUPLING", "CAN", "ADC", "MOSFET"):
        assert expected in kinds, expected

    drives = {(r.source, r.target) for r in _rels(result, "DRIVES")}
    assert ("U1", "Q1") in drives


def test_every_insight_has_evidence_and_status():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        _, result = _analyze(name)
        for insight in result.insights:
            assert insight.evidence, f"{name}:{insight.insight_id}"
            assert insight.status in {"SUGGESTED", "NEEDS_REVIEW"}
            assert 0.0 <= insight.confidence <= 1.0


def test_component_analysis_marks_unknown_components_for_review():
    _, result = _analyze("analog_sensor")
    # R1 is a plain pull-up resistor with no detected circuit role.
    analysis = _analysis(result, "R1")
    assert analysis.status == "NEEDS_REVIEW"
    assert analysis.evidence


def test_component_analysis_assigns_roles_to_passives():
    _, result = _analyze("dcdc_converter")
    # L1 is part of the buck converter, C1 is a power capacitor.
    assert "POWER_CONVERSION" in _analysis(result, "L1").roles
    assert "POWER_DISTRIBUTION" in _analysis(result, "C1").roles


def test_relationships_only_use_existing_nets():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        data, result = _analyze(name)
        net_names = {n.name for n in data.nets}
        refs = {c.reference for c in data.components}
        for rel in result.relationships:
            assert rel.source in refs
            assert rel.target in refs
            assert rel.via_net in net_names
            assert rel.evidence


def test_insight_ids_are_unique():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        _, result = _analyze(name)
        ids = [i.insight_id for i in result.insights]
        assert len(ids) == len(set(ids)), name
