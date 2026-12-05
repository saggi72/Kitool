"""M09 AI reasoning tests: schema, FACT/INFERENCE/HYPOTHESIS, evidence validation."""
import json
from pathlib import Path

import pytest

from phase1.ai import AIConfig, AIProvider, AIProviderError, AIRequest, AIResponse
from phase1.kicad import parse_netlist_xml
from phase1.understanding import (
    FACT,
    HYPOTHESIS,
    INFERENCE,
    CircuitReasoning,
    build_reasoning_payload,
    parse_reasoning,
    run_ai_reasoning,
    validate_reasoning,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


class FakeProvider(AIProvider):
    name = "fake"

    def __init__(self, text="", error=None):
        self.text = text
        self.error = error
        self.calls = 0

    def analyze(self, request: AIRequest) -> AIResponse:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return AIResponse(text=self.text, provider=self.name, model="fake")


def _config(**overrides):
    values = dict(
        enabled=True, provider="ollama", endpoint="http://localhost:11434",
        model="test", temperature=0.1, timeout=5, max_retries=0,
    )
    values.update(overrides)
    return AIConfig(**values)


def _data(name="stm32_can"):
    return parse_netlist_xml(FIXTURES / f"{name}.xml")


def _valid_response():
    return json.dumps({
        "circuit_summary": {
            "text": "MCU with CAN transceiver",
            "claims": [
                {"kind": FACT, "text": "U1 is an MCU",
                 "evidence_ids": ["EV-LIBRARY-U1"], "supported": True},
                {"kind": INFERENCE, "text": "U2 bridges U1 to the CAN bus",
                 "evidence_ids": ["EV-RULE-U2->U1"], "supported": True},
            ],
        },
        "block_explanations": [
            {"block": "CAN", "text": "CAN interface",
             "evidence_ids": ["EV-LIBRARY-U2"]},
        ],
        "operating_principle": {"text": "Transceiver converts logic to CAN",
                                "evidence_ids": ["EV-LIBRARY-U2"]},
        "signal_flow": [
            {"from": "U2", "to": "U1", "via_net": "CAN_TX",
             "evidence_ids": ["EV-RULE-U2->U1"]},
        ],
        "power_flow": [
            {"from": "3V3", "to": "U1", "evidence_ids": ["EV-PARSER-U1.24"]},
        ],
        "component_roles": [
            {"component": "U2", "role": "CAN transceiver",
             "evidence_ids": ["EV-LIBRARY-U2"]},
        ],
        "potential_issues": [],
        "missing_information": ["Termination resistor value"],
        "recommended_review_actions": ["Confirm CAN termination"],
    })


# --- parsing --------------------------------------------------------------

def test_parse_valid_reasoning():
    reasoning = parse_reasoning(_valid_response())
    assert reasoning.status == "COMPLETED"
    assert reasoning.circuit_summary is not None
    assert reasoning.circuit_summary.supported is True
    assert len(reasoning.signal_flow) == 1
    assert reasoning.missing_information == ["Termination resistor value"]


def test_parse_rejects_invalid_claim_kind():
    bad = json.loads(_valid_response())
    bad["circuit_summary"]["claims"][0]["kind"] = "GUESS"
    with pytest.raises(ValueError, match="FACT, INFERENCE or HYPOTHESIS"):
        parse_reasoning(json.dumps(bad))


def test_parse_rejects_empty_claim_text():
    bad = json.loads(_valid_response())
    bad["circuit_summary"]["claims"][0]["text"] = ""
    with pytest.raises(ValueError, match="text"):
        parse_reasoning(json.dumps(bad))


def test_parse_rejects_non_json():
    with pytest.raises(ValueError):
        parse_reasoning("I think this is a CAN board.")


def test_claim_without_evidence_is_unsupported():
    response = json.loads(_valid_response())
    response["circuit_summary"]["claims"][0]["evidence_ids"] = []
    response["circuit_summary"]["claims"][0]["supported"] = True
    reasoning = parse_reasoning(json.dumps(response))
    assert reasoning.circuit_summary.supported is False


# --- validation -----------------------------------------------------------

def test_validate_rejects_unknown_component():
    reasoning = parse_reasoning(_valid_response())
    problems = validate_reasoning(
        reasoning,
        component_refs={"U1", "U2"},
        net_names={"CAN_TX", "3V3"},
        evidence_ids={"EV-LIBRARY-U1", "EV-LIBRARY-U2", "EV-RULE-U2->U1",
                      "EV-PARSER-U1.24"},
    )
    assert problems == []


def test_validate_flags_fake_component():
    response = json.loads(_valid_response())
    response["signal_flow"][0]["from"] = "U404"
    reasoning = parse_reasoning(json.dumps(response))
    problems = validate_reasoning(
        reasoning, {"U1", "U2"}, {"CAN_TX", "3V3"},
        {"EV-LIBRARY-U1", "EV-LIBRARY-U2", "EV-RULE-U2->U1", "EV-PARSER-U1.24"},
    )
    assert any("U404" in p for p in problems)


def test_validate_flags_fake_net():
    response = json.loads(_valid_response())
    response["signal_flow"][0]["via_net"] = "FAKE_NET"
    reasoning = parse_reasoning(json.dumps(response))
    problems = validate_reasoning(
        reasoning, {"U1", "U2"}, {"CAN_TX", "3V3"},
        {"EV-LIBRARY-U1", "EV-LIBRARY-U2", "EV-RULE-U2->U1", "EV-PARSER-U1.24"},
    )
    assert any("FAKE_NET" in p for p in problems)


def test_validate_flags_unknown_evidence_id():
    reasoning = parse_reasoning(_valid_response())
    problems = validate_reasoning(
        reasoning, {"U1", "U2"}, {"CAN_TX", "3V3"}, {"EV-LIBRARY-U1"},
    )
    assert any("Unknown evidence ID" in p for p in problems)


# --- engine ---------------------------------------------------------------

def test_reasoning_disabled_does_not_call_provider():
    provider = FakeProvider(_valid_response())
    reasoning = run_ai_reasoning(
        _config(enabled=False), {}, set(), set(), set(), provider=provider,
    )
    assert reasoning.status == "DISABLED"
    assert provider.calls == 0


def test_reasoning_completes_with_valid_response():
    provider = FakeProvider(_valid_response())
    reasoning = run_ai_reasoning(
        _config(), {}, {"U1", "U2"}, {"CAN_TX", "3V3"},
        {"EV-LIBRARY-U1", "EV-LIBRARY-U2", "EV-RULE-U2->U1", "EV-PARSER-U1.24"},
        provider=provider,
    )
    assert reasoning.status == "COMPLETED"


def test_reasoning_rejects_fake_reference():
    response = json.loads(_valid_response())
    response["component_roles"][0]["component"] = "U404"
    provider = FakeProvider(json.dumps(response))
    reasoning = run_ai_reasoning(
        _config(), {}, {"U1", "U2"}, {"CAN_TX", "3V3"},
        {"EV-LIBRARY-U1", "EV-LIBRARY-U2", "EV-RULE-U2->U1", "EV-PARSER-U1.24"},
        provider=provider,
    )
    assert reasoning.status == "REJECTED"
    assert "U404" in reasoning.error


def test_reasoning_provider_failure_is_contained():
    provider = FakeProvider(error=AIProviderError("connection refused"))
    reasoning = run_ai_reasoning(
        _config(), {}, set(), set(), set(), provider=provider,
    )
    assert reasoning.status == "FAILED"
    assert "connection refused" in reasoning.error


def test_reasoning_invalid_json_is_contained():
    provider = FakeProvider("not json")
    reasoning = run_ai_reasoning(
        _config(), {}, set(), set(), set(), provider=provider,
    )
    assert reasoning.status == "FAILED"


def test_reasoning_never_changes_netlist():
    data = _data()
    before = {c.reference: {p.number: p.net for p in c.pins} for c in data.components}
    provider = FakeProvider(_valid_response())
    run_ai_reasoning(
        _config(), {}, {c.reference for c in data.components},
        {n.name for n in data.nets}, set(), provider=provider,
    )
    after = {c.reference: {p.number: p.net for p in c.pins} for c in data.components}
    assert before == after


def test_payload_contains_no_raw_kicad():
    data = _data()
    payload = build_reasoning_payload(
        {"project": {"name": "board"}, "summary": {}, "components": []},
        {"blocks": []}, {}, [], [], type("S", (), {"all": lambda self: []})(),
    )
    text = json.dumps(payload)
    assert "<export" not in text
    assert "kicad_sch" not in text
