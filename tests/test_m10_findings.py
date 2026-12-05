"""M10 finding, risk and value parsing tests."""
from pathlib import Path

import pytest

from phase1.review import (
    CRITICAL,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
    OPEN,
    FindingCollector,
    ReviewFinding,
    assess_all,
    assess_risk,
    format_value,
    parse_capacitance,
    parse_inductance,
    parse_resistance,
    parse_value,
)

ROOT = Path(__file__).resolve().parents[1]


# --- findings -------------------------------------------------------------

def test_finding_requires_valid_severity():
    with pytest.raises(ValueError, match="severity"):
        ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", "CATASTROPHE")


def test_finding_requires_valid_status():
    with pytest.raises(ValueError, match="review status"):
        ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", HIGH, review_status="MAYBE")


def test_finding_requires_valid_category():
    with pytest.raises(ValueError, match="category"):
        ReviewFinding("F1", "R1", "NONSENSE", "t", "d", HIGH)


def test_finding_serializes():
    finding = ReviewFinding(
        "F1", "R1", "ELECTRICAL", "title", "desc", HIGH,
        related_components=["U1"], evidence_ids=["EV-1"],
    )
    data = finding.to_dict()
    assert data["finding_id"] == "F1"
    assert data["severity"] == HIGH
    assert data["review_status"] == OPEN


def test_collector_assigns_unique_ids():
    collector = FindingCollector()
    first = collector.add("R1", "ELECTRICAL", "t", "d", HIGH, subject="U1")
    second = collector.add("R1", "ELECTRICAL", "t", "d", HIGH, subject="U1")
    assert first.finding_id != second.finding_id
    assert len(collector.all()) == 2


def test_collector_counts_and_filters():
    collector = FindingCollector()
    collector.add("R1", "ELECTRICAL", "t", "d", HIGH, subject="U1")
    collector.add("R2", "POWER", "t", "d", MEDIUM, subject="U2")
    collector.add("R3", "POWER", "t", "d", HIGH, subject="U3")
    assert collector.counts() == {HIGH: 2, MEDIUM: 1}
    assert len(collector.by_severity(HIGH)) == 2
    assert len(collector.by_category("POWER")) == 2


# --- risk -----------------------------------------------------------------

def test_risk_from_severity():
    finding = ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", CRITICAL,
                            evidence_ids=["EV-1"])
    assessment = assess_risk(finding)
    assert assessment.risk_level == "CRITICAL"
    assert assessment.evidence_strength == "EVIDENCE"


def test_risk_escalates_without_evidence():
    finding = ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", MEDIUM)
    assessment = assess_risk(finding)
    assert assessment.risk_level == "HIGH"
    assert assessment.data_completeness == "INCOMPLETE"


def test_risk_uses_datasheet_evidence():
    finding = ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", HIGH,
                            evidence_ids=["EV-1"],
                            datasheet_references=["mcp2551.pdf"])
    assessment = assess_risk(finding)
    assert assessment.evidence_strength == "DATASHEET"


def test_assess_all_overall_risk():
    findings = [
        ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", LOW, evidence_ids=["EV-1"]),
        ReviewFinding("F2", "R2", "POWER", "t", "d", HIGH, evidence_ids=["EV-2"]),
    ]
    result = assess_all(findings)
    assert result["overall_risk"] == "HIGH"
    assert result["risk_counts"]["HIGH"] == 1


def test_assess_all_info_only():
    findings = [ReviewFinding("F1", "R1", "DFT", "t", "d", INFO, evidence_ids=["EV-1"])]
    assert assess_all(findings)["overall_risk"] == "INFO"


# --- value parsing --------------------------------------------------------

def test_parse_resistance_formats():
    assert parse_resistance("10K").value == 10000.0
    assert parse_resistance("5,1K").value == 5100.0
    assert parse_resistance("4R7").value == 4.7
    assert parse_resistance("1K2").value == 1200.0
    assert parse_resistance("220").value == 220.0


def test_parse_capacitance_with_voltage_rating():
    parsed = parse_capacitance("22uF/25V")
    assert parsed.value == pytest.approx(22e-6)
    assert parsed.voltage_rating == 25.0
    assert parsed.voltage_unit == "V"


def test_parse_inductance():
    parsed = parse_inductance("22uH")
    assert parsed.value == pytest.approx(22e-6)
    assert parsed.kind == "inductance"


def test_parse_rejects_broken_encoding():
    parsed = parse_value("100\ufffdF")
    assert not parsed.ok
    assert "invalid characters" in parsed.parse_error


def test_parse_rejects_non_numeric():
    assert not parse_value("BAT43").ok
    assert not parse_value("").ok


def test_parse_does_not_guess_kind():
    # Without an expected kind a bare number is not assumed to be ohms.
    assert not parse_value("220").ok
    assert parse_value("220", "resistance").value == 220.0


def test_format_value():
    assert format_value(10000.0, "OHM") == "10kOHM"
    assert format_value(22e-6, "F") == "22uF"
    assert format_value(None, "F") == "UNKNOWN"
