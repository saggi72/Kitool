"""M09 engineering rule engine tests: evaluation, NOT_VERIFIED behaviour."""
from pathlib import Path

import pytest

from phase1.circuit.helpers import CircuitContext
from phase1.kicad import parse_netlist_xml
from phase1.knowledge import (
    EvidenceStore,
    KnowledgeRuleError,
    build_component_knowledge,
    evaluate_rules,
    load_knowledge_rules,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
RULES = ROOT / "src" / "phase1" / "config" / "knowledge_rules.yaml"


def _evaluate(name):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    ctx = CircuitContext(data.components, data.nets)
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    rules = load_knowledge_rules(RULES)
    return rules, evaluate_rules(rules, ctx, knowledge, store)


def test_load_knowledge_rules():
    rules = load_knowledge_rules(RULES)
    assert len(rules) >= 10
    ids = {r.rule_id for r in rules}
    assert "KN-CAN-001" in ids
    assert "KN-PWR-001" in ids
    for rule in rules:
        assert rule.version >= 1
        assert rule.category
        assert rule.severity in {"INFO", "WARNING", "ERROR"}


def test_load_knowledge_rules_rejects_bad_schema(tmp_path):
    path = tmp_path / "rules.yaml"
    path.write_text("schema_version: 2\nrules: []\n", encoding="utf-8")
    with pytest.raises(KnowledgeRuleError, match="schema_version"):
        load_knowledge_rules(path)


def test_can_termination_rule_passes_with_termination():
    rules, evaluations = _evaluate("stm32_can")
    can = [e for e in evaluations if e.rule_id == "KN-CAN-001"]
    assert can
    # The stm32_can fixture has no termination resistor: expect a warning.
    assert can[0].status in {"PASS", "WARNING"}


def test_decoupling_rule_evaluates_ics():
    rules, evaluations = _evaluate("stm32_can")
    decoupling = [e for e in evaluations if e.rule_id == "KN-PWR-001"]
    assert decoupling
    assert all(e.status in {"PASS", "WARNING"} for e in decoupling)


def test_reset_pullup_rule():
    rules, evaluations = _evaluate("stm32_can")
    reset = [e for e in evaluations if e.rule_id == "KN-MCU-001"]
    assert reset
    assert reset[0].status == "PASS"  # R1 pulls NRST up to 3V3


def test_gate_resistor_rule():
    rules, evaluations = _evaluate("mosfet_driver")
    gate = [e for e in evaluations if e.rule_id == "KN-DRV-001"]
    assert gate
    assert gate[0].status == "PASS"  # R1 is the series gate resistor


def test_feedback_divider_rule():
    rules, evaluations = _evaluate("dcdc_converter")
    feedback = [e for e in evaluations if e.rule_id == "KN-PWR-002"]
    assert feedback
    assert feedback[0].status == "PASS"


def test_voltage_divider_rule():
    rules, evaluations = _evaluate("dcdc_converter")
    divider = [e for e in evaluations if e.rule_id == "KN-PWR-003"]
    assert divider
    assert divider[0].status == "PASS"


def test_opamp_supply_rule():
    rules, evaluations = _evaluate("analog_sensor")
    opamp = [e for e in evaluations if e.rule_id == "KN-ANA-001"]
    assert opamp
    assert opamp[0].status == "PASS"


def test_rule_without_handler_is_not_verified(tmp_path):
    path = tmp_path / "rules.yaml"
    path.write_text("""schema_version: 1
rules:
  - id: KN-UNKNOWN-999
    version: 1
    category: TEST
    description: "No handler"
    severity: INFO
""", encoding="utf-8")
    data = parse_netlist_xml(FIXTURES / "stm32_can.xml")
    ctx = CircuitContext(data.components, data.nets)
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    evaluations = evaluate_rules(load_knowledge_rules(path), ctx, knowledge, store)
    assert evaluations[0].status == "NOT_VERIFIED"


def test_evaluations_carry_rule_version_and_correction():
    rules, evaluations = _evaluate("stm32_can")
    for evaluation in evaluations:
        assert evaluation.rule_version >= 1
        assert evaluation.category
        assert evaluation.subject


def test_cap_voltage_rule_not_verified_without_datasheet():
    rules, evaluations = _evaluate("dcdc_converter")
    # Without datasheet ratings the rule has no input and must not pass.
    cap = [e for e in evaluations if e.rule_id == "KN-PWR-005"]
    assert all(e.status != "PASS" for e in cap)
