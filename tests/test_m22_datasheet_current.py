"""M22.3 tests: datasheet current intelligence.

Covers the text extraction, the unit conversion, the current type
distinction (absolute maximum is never a design value), the confidence
model, the part number matching, the user confirmation and the integration
with the net class engine.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.knowledge.current import (  # noqa: E402
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    CONFIDENCE_UNVERIFIED,
    CURRENT_ABSOLUTE_MAX,
    CURRENT_CONTINUOUS,
    CURRENT_PEAK,
    CURRENT_RECOMMENDED,
    CURRENT_SUPPLY,
    STATUS_CONFIRMED,
    STATUS_REJECTED,
    STATUS_SUGGESTED,
    CurrentEvidence,
    DatasheetCurrentError,
    confirm_evidence,
    convert_to_a,
    design_currents,
    extract_currents_from_text,
    match_part_number,
    summarize,
)


# --- unit conversion ------------------------------------------------------

def test_convert_amps():
    assert convert_to_a(1.5, "A") == pytest.approx(1.5)
    assert convert_to_a(1.5, "amps") == pytest.approx(1.5)


def test_convert_milliamps():
    assert convert_to_a(250, "mA") == pytest.approx(0.25)


def test_convert_microamps():
    assert convert_to_a(800, "µA") == pytest.approx(0.0008)
    assert convert_to_a(800, "uA") == pytest.approx(0.0008)


def test_convert_rejects_unknown_unit():
    with pytest.raises(DatasheetCurrentError, match="unit"):
        convert_to_a(1.0, "furlongs")


# --- text extraction ------------------------------------------------------

def test_extract_continuous_current():
    records = extract_currents_from_text(
        "Continuous output current 3 A", reference="U1"
    )
    assert len(records) == 1
    assert records[0].current_type == CURRENT_CONTINUOUS
    assert records[0].value_a == pytest.approx(3.0)


def test_extract_absolute_maximum():
    records = extract_currents_from_text(
        "Absolute Maximum Ratings: output current 5 A"
    )
    assert records[0].current_type == CURRENT_ABSOLUTE_MAX


def test_extract_peak_current():
    records = extract_currents_from_text("Peak output current 5 A")
    assert records[0].current_type == CURRENT_PEAK


def test_extract_supply_current():
    records = extract_currents_from_text("Supply current 10 mA")
    assert records[0].current_type == CURRENT_SUPPLY
    assert records[0].value_a == pytest.approx(0.01)


def test_extract_recommended_current():
    records = extract_currents_from_text("Recommended operating current 2.5 A")
    assert records[0].current_type == CURRENT_RECOMMENDED


def test_extract_min_typ_max():
    records = extract_currents_from_text("Continuous current max 3 A")
    assert records[0].min_typ_max == "max"


def test_extract_keeps_source_text():
    line = "Continuous output current 3 A"
    records = extract_currents_from_text(line)
    assert records[0].source_text == line


def test_extract_keeps_page():
    records = extract_currents_from_text("Continuous current 3 A", page="7")
    assert records[0].page == "7"


def test_extract_without_type_is_unverified():
    records = extract_currents_from_text("Current 3 A")
    assert records[0].confidence == CONFIDENCE_UNVERIFIED


def test_extract_empty_text():
    assert extract_currents_from_text("") == []


def test_extract_multiple_values_on_one_line():
    records = extract_currents_from_text(
        "Continuous current 1 A to 3 A"
    )
    assert len(records) == 2


# --- evidence model -------------------------------------------------------

def test_evidence_rejects_unknown_type():
    with pytest.raises(DatasheetCurrentError, match="current type"):
        CurrentEvidence(current_type="magic")


def test_evidence_rejects_unknown_confidence():
    with pytest.raises(DatasheetCurrentError, match="confidence"):
        CurrentEvidence(confidence="CERTAIN")


def test_absolute_max_is_never_usable():
    record = CurrentEvidence(
        reference="U1",
        current_type=CURRENT_ABSOLUTE_MAX,
        value_a=5.0,
        confidence=CONFIDENCE_HIGH,
        validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    assert record.usable_as_design_current is False


def test_peak_is_never_usable():
    record = CurrentEvidence(
        reference="U1",
        current_type=CURRENT_PEAK,
        value_a=5.0,
        confidence=CONFIDENCE_HIGH,
        validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    assert record.usable_as_design_current is False


def test_supply_is_never_usable():
    record = CurrentEvidence(
        reference="U1",
        current_type=CURRENT_SUPPLY,
        value_a=0.01,
        confidence=CONFIDENCE_HIGH,
        validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    assert record.usable_as_design_current is False


def test_confirmed_continuous_is_usable():
    record = CurrentEvidence(
        reference="U1",
        current_type=CURRENT_CONTINUOUS,
        value_a=3.0,
        confidence=CONFIDENCE_HIGH,
        validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    assert record.usable_as_design_current is True


def test_evidence_to_dict():
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0
    )
    data = record.to_dict()
    assert data["reference"] == "U1"
    assert data["usable_as_design_current"] is False


# --- confirmation ---------------------------------------------------------

def test_confirm_continuous_high_confidence():
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0
    )
    confirm_evidence(record, True, CONFIDENCE_HIGH)
    assert record.validation_status == STATUS_CONFIRMED
    assert record.usable_as_design_current is True


def test_confirm_continuous_low_confidence_stays_suggested():
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0
    )
    confirm_evidence(record, True, CONFIDENCE_LOW)
    assert record.validation_status == STATUS_SUGGESTED
    assert record.usable_as_design_current is False


def test_confirm_absolute_max_stays_suggested():
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_ABSOLUTE_MAX, value_a=5.0
    )
    confirm_evidence(record, True, CONFIDENCE_HIGH)
    assert record.validation_status == STATUS_SUGGESTED
    assert record.usable_as_design_current is False


def test_reject_evidence():
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0
    )
    confirm_evidence(record, False)
    assert record.validation_status == STATUS_REJECTED
    assert record.usable_as_design_current is False


def test_confirm_rejects_unknown_confidence():
    record = CurrentEvidence(reference="U1")
    with pytest.raises(DatasheetCurrentError, match="confidence"):
        confirm_evidence(record, True, "CERTAIN")


# --- design currents ------------------------------------------------------

def test_design_currents_uses_confirmed_only():
    confirmed = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0,
        confidence=CONFIDENCE_HIGH, validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    unconfirmed = CurrentEvidence(
        reference="U2", current_type=CURRENT_CONTINUOUS, value_a=2.0,
    )
    result = design_currents([confirmed, unconfirmed])
    assert result == {"U1": 3.0}


def test_design_currents_takes_the_largest():
    a = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=2.0,
        confidence=CONFIDENCE_HIGH, validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    b = CurrentEvidence(
        reference="U1", current_type=CURRENT_RECOMMENDED, value_a=3.0,
        confidence=CONFIDENCE_HIGH, validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    assert design_currents([a, b]) == {"U1": 3.0}


def test_design_currents_empty():
    assert design_currents([]) == {}


# --- part number matching -------------------------------------------------

def test_match_exact():
    match, method = match_part_number("LM2596S-5", ["LM2596S-5", "LM7805"])
    assert match == "LM2596S-5"
    assert method == "exact"


def test_match_case_insensitive():
    match, method = match_part_number("lm2596s-5", ["LM2596S-5"])
    assert match == "LM2596S-5"
    assert method == "exact"


def test_match_alias():
    match, method = match_part_number("LM2596S-5", ["TI-LM2596S-5"])
    assert match == "TI-LM2596S-5"
    assert method == "alias"


def test_match_suffix():
    match, method = match_part_number("LM2596", ["LM2596S-5"])
    assert match == "LM2596S-5"
    assert method == "suffix"


def test_match_family():
    match, method = match_part_number("LM2596S-5", ["LM2596"])
    assert match == "LM2596"
    assert method == "family"


def test_match_none():
    match, method = match_part_number("LM2596", ["LM7805"])
    assert match is None
    assert method == "none"


def test_match_empty_wanted():
    match, method = match_part_number("", ["LM2596"])
    assert match is None


# --- summary --------------------------------------------------------------

def test_summarize():
    records = [
        CurrentEvidence(
            reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0,
            confidence=CONFIDENCE_HIGH, validation_status=STATUS_CONFIRMED,
            user_confirmed=True,
        ),
        CurrentEvidence(
            reference="U1", current_type=CURRENT_PEAK, value_a=5.0,
            confidence=CONFIDENCE_LOW,
        ),
    ]
    summary = summarize(records)
    assert summary["record_count"] == 2
    assert summary["usable_count"] == 1
    assert summary["by_type"][CURRENT_CONTINUOUS] == 1
    assert summary["by_type"][CURRENT_PEAK] == 1


# --- integration with the net class engine --------------------------------

def test_design_current_feeds_net_class():
    """A confirmed datasheet current becomes a net class current."""
    from phase1.pcb.net_class import (
        NC_HIGH_CURRENT,
        build_net_class,
        load_net_class_config,
    )

    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0,
        confidence=CONFIDENCE_HIGH, validation_status=STATUS_CONFIRMED,
        user_confirmed=True,
    )
    currents = design_currents([record])
    config = load_net_class_config(
        ROOT / "src" / "phase1" / "config" / "net_class_rules.yaml"
    )
    spec = build_net_class(
        NC_HIGH_CURRENT, ["/VIN"], currents["U1"], config, copper_oz="2oz"
    )
    assert spec.current_a == pytest.approx(3.0)
    assert spec.design_width_mm > 0
    assert spec.status == "SUGGESTED"


def test_unconfirmed_current_does_not_feed_net_class():
    """An unconfirmed datasheet value never becomes a design current."""
    record = CurrentEvidence(
        reference="U1", current_type=CURRENT_CONTINUOUS, value_a=3.0,
        confidence=CONFIDENCE_MEDIUM,
    )
    assert design_currents([record]) == {}


# --- PDF ------------------------------------------------------------------

def test_extract_pdf_missing_file(tmp_path):
    from phase1.knowledge.current import extract_pdf_currents

    with pytest.raises(DatasheetCurrentError, match="does not exist"):
        extract_pdf_currents(tmp_path / "missing.pdf")


def test_extract_pdf_invalid_file(tmp_path):
    from phase1.knowledge.current import extract_pdf_currents

    path = tmp_path / "bad.pdf"
    path.write_text("not a pdf", encoding="utf-8")
    with pytest.raises(DatasheetCurrentError, match="Cannot read"):
        extract_pdf_currents(path)
