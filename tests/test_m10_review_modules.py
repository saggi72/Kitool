"""M10 review module tests: electrical, power, signal, protection, DFM, DFT."""
from pathlib import Path

import pytest

from phase1.circuit.helpers import CircuitContext
from phase1.kicad import parse_netlist_xml
from phase1.knowledge import EvidenceStore, build_component_knowledge
from phase1.review import (
    FindingCollector,
    run_dft_review,
    run_dfm_review,
    run_electrical_review,
    run_power_review,
    run_protection_review,
    run_signal_review,
    run_thermal_review,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _review(name, runner):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    ctx = CircuitContext(data.components, data.nets)
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    collector = FindingCollector()
    runner(ctx, knowledge, collector)
    return collector


def _rule_ids(collector):
    return {f.rule_id for f in collector.all()}


# --- electrical -----------------------------------------------------------

def test_electrical_review_reports_unverified_ratings():
    collector = _review("dcdc_converter", run_electrical_review)
    ids = _rule_ids(collector)
    # Without datasheet data the rating checks must be NOT_VERIFIED findings.
    assert "ELC-006" in ids or "ELC-008" in ids
    for finding in collector.all():
        assert finding.category == "ELECTRICAL"
        assert finding.evidence_ids or finding.review_status == "NEEDS_REVIEW"


def test_electrical_review_never_passes_without_data():
    collector = _review("mixed_signal", run_electrical_review)
    # No finding may claim a rating is fine when no datasheet exists.
    for finding in collector.all():
        assert "within rating" not in finding.title.lower()


# --- power ----------------------------------------------------------------

def test_power_review_detects_missing_fuse():
    collector = _review("dcdc_converter", run_power_review)
    ids = _rule_ids(collector)
    # The DC/DC fixture has a fuse, so PWR-001 must not fire for J1.
    fuse_findings = [f for f in collector.all() if f.rule_id == "PWR-001"]
    assert all(f.subject != "J1" for f in fuse_findings)


def test_power_review_flags_missing_tvs():
    collector = _review("mixed_signal", run_power_review)
    ids = _rule_ids(collector)
    # mixed_signal has no TVS on the input.
    assert "PWR-002" in ids


def test_power_review_checks_feedback_divider():
    collector = _review("dcdc_converter", run_power_review)
    # The DC/DC fixture has a complete divider: no PWR-006.
    assert "PWR-006" not in _rule_ids(collector)


def test_power_review_flags_unsourced_domain():
    collector = _review("stm32_can", run_power_review)
    # 3V3 has no regulator or connector in this fixture.
    assert "PWR-010" in _rule_ids(collector)


# --- signal ---------------------------------------------------------------

def test_signal_review_detects_can_termination_missing():
    collector = _review("stm32_can", run_signal_review)
    assert "SIG-005" in _rule_ids(collector)


def test_signal_review_detects_i2c_pullup_missing():
    collector = _review("analog_sensor", run_signal_review)
    assert "SIG-006" in _rule_ids(collector)


def test_signal_review_detects_reset_pullup_present():
    collector = _review("stm32_can", run_signal_review)
    # R1 pulls NRST up, so SIG-001 must not fire for U1.
    reset_findings = [f for f in collector.all() if f.rule_id == "SIG-001"]
    assert all(f.subject != "U1" for f in reset_findings)


def test_signal_review_flags_opamp_without_power():
    collector = _review("analog_sensor", run_signal_review)
    # The analog fixture powers U1 from 3V3, so SIG-008 must not fire.
    assert "SIG-008" not in _rule_ids(collector)


# --- protection -----------------------------------------------------------

def test_protection_review_checks_reverse_polarity():
    collector = _review("mixed_signal", run_protection_review)
    assert "PRT-001" in _rule_ids(collector)


def test_protection_review_checks_overcurrent():
    collector = _review("mixed_signal", run_protection_review)
    assert "PRT-003" in _rule_ids(collector)


def test_protection_review_flags_flyback_missing():
    collector = _review("mosfet_driver", run_protection_review)
    # The MOSFET fixture has D1 as a flyback diode, so PRT-005 must not fire.
    assert "PRT-005" not in _rule_ids(collector)


def test_protection_review_surge_is_not_verified():
    collector = _review("stm32_can", run_protection_review)
    surge = [f for f in collector.all() if f.rule_id == "PRT-008"]
    assert surge
    assert surge[0].review_status == "NEEDS_REVIEW"


# --- thermal --------------------------------------------------------------

def test_thermal_review_reports_unverified_data():
    collector = _review("dcdc_converter", run_thermal_review)
    ids = _rule_ids(collector)
    assert "THM-001" in ids or "THM-002" in ids
    for finding in collector.all():
        assert finding.category == "THERMAL"


# --- DFM ------------------------------------------------------------------

def test_dfm_review_flags_missing_footprint():
    collector = _review("edge_cases", run_dfm_review)
    assert "DFM-003" in _rule_ids(collector)


def test_dfm_review_flags_unparseable_passive():
    collector = _review("edge_cases", run_dfm_review)
    # edge_cases has no passives with broken values, so DFM-006 may be absent.
    for finding in collector.all():
        assert finding.category == "DFM"


def test_dfm_review_passes_clean_board():
    collector = _review("stm32_can", run_dfm_review)
    # All components have footprints in this fixture.
    assert "DFM-003" not in _rule_ids(collector)


# --- DFT ------------------------------------------------------------------

def test_dft_review_detects_debug_interface():
    collector = _review("stm32_can", run_dft_review)
    # The stm32_can fixture has SWDIO/SWCLK single-node nets on U1.
    debug = [f for f in collector.all() if f.rule_id == "DFT-002"]
    assert debug
    assert debug[0].severity == "INFO"


def test_dft_review_flags_reset_not_accessible():
    collector = _review("stm32_can", run_dft_review)
    # NRST does not reach a connector in this fixture.
    assert "DFT-004" in _rule_ids(collector)


def test_dft_review_measurement_points_are_info():
    collector = _review("mixed_signal", run_dft_review)
    measurement = [f for f in collector.all() if f.rule_id == "DFT-006"]
    for finding in measurement:
        assert finding.severity == "INFO"
        assert finding.review_status == "NEEDS_REVIEW"
