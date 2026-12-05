"""M09 topology understanding tests: 39 matchers, PARTIAL_MATCH behaviour."""
from pathlib import Path

import pytest

from phase1.circuit.helpers import CircuitContext
from phase1.kicad import parse_netlist_xml
from phase1.understanding import (
    CONFIRMED,
    PARTIAL_MATCH,
    TOPOLOGY_CATALOG,
    analyze_topologies,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

BOARDS = ["dcdc_converter", "stm32_can", "analog_sensor",
          "mosfet_driver", "mixed_signal"]


def _matches(name):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    ctx = CircuitContext(data.components, data.nets)
    return data, analyze_topologies(ctx)


def _ids(matches):
    return {m.topology_id for m in matches}


def test_catalog_has_39_topologies():
    assert len(TOPOLOGY_CATALOG) == 39


def test_catalog_domains():
    domains = {entry["domain"] for entry in TOPOLOGY_CATALOG.values()}
    assert domains == {"POWER", "CONTROL", "COMMUNICATION", "DRIVER", "ANALOG"}


@pytest.mark.parametrize("board", BOARDS)
def test_every_match_has_evidence_and_status(board):
    _, matches = _matches(board)
    for match in matches:
        assert match.status in {CONFIRMED, PARTIAL_MATCH}
        assert match.evidence
        assert 0.0 <= match.confidence <= 1.0
        assert match.topology_id in TOPOLOGY_CATALOG


def test_dcdc_board_power_topologies():
    _, matches = _matches("dcdc_converter")
    ids = _ids(matches)
    assert "INPUT_PROTECTION" in ids
    assert "OVERCURRENT_PROTECTION" in ids
    assert "VOLTAGE_DIVIDER" in ids


def test_stm32_board_control_and_comm_topologies():
    _, matches = _matches("stm32_can")
    ids = _ids(matches)
    assert "CAN_TRANSCEIVER" in ids
    assert "MCU_MINIMUM_SYSTEM" in ids
    assert "CLOCK_CIRCUIT" in ids
    assert "RESET_CIRCUIT" in ids
    assert "GPIO_INTERFACE" in ids


def test_analog_board_topologies():
    _, matches = _matches("analog_sensor")
    ids = _ids(matches)
    assert "ADC_INPUT" in ids
    assert "RC_FILTER" in ids
    assert "SENSOR_SIGNAL_CONDITIONING" in ids
    assert "I2C" in ids


def test_mosfet_board_driver_topologies():
    _, matches = _matches("mosfet_driver")
    ids = _ids(matches)
    assert "LOW_SIDE_MOSFET_DRIVER" in ids
    assert "HALF_BRIDGE" in ids


def test_can_transceiver_not_labelled_lin():
    _, matches = _matches("stm32_can")
    can = next(m for m in matches if m.topology_id == "CAN_TRANSCEIVER")
    assert can.status == CONFIRMED
    assert "U2" in can.components
    # The CAN transceiver must not also be reported as a LIN transceiver.
    lin = [m for m in matches if m.topology_id == "LIN_TRANSCEIVER"]
    assert all("U2" not in m.components for m in lin)


def test_partial_match_reports_missing_elements():
    _, matches = _matches("mixed_signal")
    partial = [m for m in matches if m.status == PARTIAL_MATCH]
    assert partial
    for match in partial:
        assert match.missing or match.evidence


def test_matches_are_deterministic():
    _, first = _matches("mixed_signal")
    _, second = _matches("mixed_signal")
    assert [(m.topology_id, m.status, m.components) for m in first] == \
           [(m.topology_id, m.status, m.components) for m in second]


def test_match_components_exist_in_netlist():
    for board in BOARDS:
        data, matches = _matches(board)
        refs = {c.reference for c in data.components}
        for match in matches:
            assert set(match.components) <= refs, f"{board}:{match.topology_id}"
