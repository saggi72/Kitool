from pathlib import Path

import pytest

from phase1.analysis import classify_components, load_rules
from phase1.kicad import parse_netlist_xml
from phase1.pin_logic import (
    PinLogicError,
    apply_pin_logic,
    check_block_hint_conflicts,
    load_pin_logic,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _write(tmp_path, text: str) -> Path:
    path = tmp_path / "pin_logic.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _load_stm32():
    return parse_netlist_xml(FIXTURES / "stm32_can.xml")


def test_load_pin_logic_none_returns_empty_document():
    doc = load_pin_logic(None)
    assert doc.components == {}
    assert doc.provenance["path"] is None


def test_load_pin_logic_records_provenance(tmp_path):
    path = _write(tmp_path, "schema_version: 1\ncomponents: {}\n")
    doc = load_pin_logic(path)
    assert doc.provenance["path"] == str(path.resolve())
    assert len(doc.provenance["sha256"]) == 64


def test_load_pin_logic_rejects_wrong_schema_version(tmp_path):
    path = _write(tmp_path, "schema_version: 2\ncomponents: {}\n")
    with pytest.raises(PinLogicError, match="schema_version"):
        load_pin_logic(path)


def test_load_pin_logic_rejects_non_mapping(tmp_path):
    path = _write(tmp_path, "- just\n- a list\n")
    with pytest.raises(PinLogicError, match="mapping"):
        load_pin_logic(path)


def test_load_pin_logic_rejects_invalid_yaml(tmp_path):
    path = _write(tmp_path, "schema_version: 1\ncomponents: [unclosed\n")
    with pytest.raises(PinLogicError, match="Cannot parse"):
        load_pin_logic(path)


def test_duplicate_yaml_keys_are_reported(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U1:\n"
        "    pins:\n"
        "      '1': {role: POWER_IN}\n"
        "      '1': {role: GROUND}\n"
    ))
    doc = load_pin_logic(path)
    assert "1" in doc.duplicate_keys
    data = _load_stm32()
    result = apply_pin_logic(data.components, doc)
    assert any(i.rule_id == "PIN-005" for i in result.issues)


def test_apply_pin_logic_sets_logic_and_never_changes_net(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    description: CAN transceiver\n"
        "    block_hint: COMMUNICATION\n"
        "    pins:\n"
        "      '1': {role: DIGITAL_INPUT, signal: CAN_TX}\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    u2 = next(c for c in data.components if c.reference == "U2")
    nets_before = {p.number: p.net for p in u2.pins}

    result = apply_pin_logic(data.components, doc)

    assert result.applied_components == 1
    assert result.applied_pins == 1
    assert result.issues == []
    pin1 = next(p for p in u2.pins if p.number == "1")
    assert pin1.logic["role"] == "DIGITAL_INPUT"
    assert pin1.logic["signal"] == "CAN_TX"
    assert {p.number: p.net for p in u2.pins} == nets_before
    assert u2.fields["block_hint"] == "COMMUNICATION"


def test_unknown_component_and_pin_are_reported(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U99:\n"
        "    pins: {}\n"
        "  U2:\n"
        "    pins:\n"
        "      '99': {role: PASSIVE}\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    result = apply_pin_logic(data.components, doc)
    subjects = {i.subject for i in result.issues if i.rule_id == "PIN-001"}
    assert subjects == {"U99", "U2.99"}


def test_invalid_role_is_rejected(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    pins:\n"
        "      '1': {role: SUPER_POWER}\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    result = apply_pin_logic(data.components, doc)
    assert any(i.rule_id == "PIN-003" for i in result.issues)
    u2 = next(c for c in data.components if c.reference == "U2")
    pin1 = next(p for p in u2.pins if p.number == "1")
    assert pin1.logic == {}


def test_invalid_pin_spec_structure_is_reported(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    pins:\n"
        "      '1': just-a-string\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    result = apply_pin_logic(data.components, doc)
    assert any(i.rule_id == "PIN-002" for i in result.issues)


def test_block_hint_conflict_with_rule_engine(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    block_hint: POWER\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    apply_pin_logic(data.components, doc)
    rules = load_rules(ROOT / "src" / "phase1" / "config" / "block_rules.yaml")
    classify_components(data.components, rules)

    u2 = next(c for c in data.components if c.reference == "U2")
    assert u2.block == "POWER"  # Pin Logic wins for the block value
    assert any("CONFLICT" in e for e in u2.block_evidence)

    conflicts = check_block_hint_conflicts(data.components)
    assert any(i.rule_id == "PIN-004" and i.subject == "U2" for i in conflicts)


def test_no_conflict_when_hint_matches_rule(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    block_hint: COMMUNICATION\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    apply_pin_logic(data.components, doc)
    classify_components(data.components, load_rules(ROOT / "src" / "phase1" / "config" / "block_rules.yaml"))
    assert check_block_hint_conflicts(data.components) == []


def test_pin_logic_does_not_override_net_assignment_even_for_unconnected(tmp_path):
    path = _write(tmp_path, (
        "schema_version: 1\n"
        "components:\n"
        "  U2:\n"
        "    pins:\n"
        "      '5': {role: ANALOG_OUTPUT}\n"
    ))
    doc = load_pin_logic(path)
    data = _load_stm32()
    u2 = next(c for c in data.components if c.reference == "U2")
    pin5 = next(p for p in u2.pins if p.number == "5")
    assert pin5.net is None
    assert pin5.status == "UNCONNECTED"

    apply_pin_logic(data.components, doc)

    assert pin5.net is None
    assert pin5.status == "UNCONNECTED"
    assert pin5.logic["role"] == "ANALOG_OUTPUT"
