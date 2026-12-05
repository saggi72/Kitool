import json
from pathlib import Path

import pytest

from phase1.ai import (
    ACCEPTED,
    NEEDS_REVIEW,
    REJECTED,
    AIConfig,
    AIConfigError,
    AIProvider,
    AIProviderError,
    AIRequest,
    AIResponse,
    AIResponseError,
    FileProvider,
    build_payload,
    build_user_prompt,
    create_provider,
    load_ai_config,
    parse_analysis,
    run_ai_analysis,
    validate_ai_analysis,
)
from phase1.circuit import analyze_topology
from phase1.kicad import parse_netlist_xml

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


class FakeProvider(AIProvider):
    name = "fake"

    def __init__(self, text: str = "", error: Exception | None = None):
        self.text = text
        self.error = error
        self.calls = 0

    def analyze(self, request: AIRequest) -> AIResponse:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return AIResponse(text=self.text, provider=self.name, model="fake-model")


def _data(name="stm32_can"):
    return parse_netlist_xml(FIXTURES / f"{name}.xml")


def _config(**overrides):
    values = dict(
        enabled=True,
        provider="ollama",
        endpoint="http://localhost:11434",
        model="test-model",
        temperature=0.1,
        timeout=5,
        max_retries=1,
        analysis_mode="hybrid",
    )
    values.update(overrides)
    return AIConfig(**values)


def _suggestion(component="U2", block="CAN", confidence=0.9, review=False,
                evidence=None):
    return {
        "component": component,
        "suggested_role": "CAN_TRANSCEIVER",
        "suggested_block": block,
        "confidence": confidence,
        "evidence": evidence if evidence is not None else ["CAN pins present"],
        "uncertainties": [],
        "requires_review": review,
    }


def _response(*suggestions):
    return json.dumps({"components": list(suggestions)})


# --- config ---------------------------------------------------------------

def test_load_ai_config_defaults_disabled(tmp_path):
    config = load_ai_config(tmp_path / "missing.yaml")
    assert config.enabled is False


def test_load_ai_config_from_yaml(tmp_path):
    path = tmp_path / "ai.yaml"
    path.write_text(
        "local_ai:\n"
        "  enabled: true\n"
        "  provider: lmstudio\n"
        "  endpoint: http://localhost:1234/v1\n"
        "  model: local-model\n"
        "  temperature: 0.2\n"
        "  timeout: 30\n"
        "  max_retries: 0\n",
        encoding="utf-8",
    )
    config = load_ai_config(path)
    assert config.enabled is True
    assert config.provider == "lmstudio"
    assert config.model == "local-model"
    assert config.timeout == 30


def test_ai_config_rejects_unknown_provider():
    with pytest.raises(AIConfigError, match="Unsupported AI provider"):
        AIConfig.from_dict({"local_ai": {"provider": "cloud_magic", "model": "x"}})


def test_ai_config_file_provider_requires_path():
    with pytest.raises(AIConfigError, match="file_path"):
        AIConfig.from_dict({"local_ai": {"provider": "file"}})


def test_create_provider_types():
    assert create_provider(_config(provider="ollama")).name == "ollama"
    assert create_provider(_config(provider="lmstudio")).name == "lmstudio"
    assert create_provider(_config(provider="openai_compat")).name == "openai_compat"
    file_config = _config(provider="file", file_path="analysis.json")
    assert create_provider(file_config).name == "file"


# --- prompt payload -------------------------------------------------------

def test_payload_contains_normalized_data_not_raw_kicad():
    data = _data()
    topology = analyze_topology(data.components, data.nets)
    payload = build_payload(data.components, data.nets, topology)
    text = build_user_prompt(payload)
    assert '"reference": "U2"' in text
    assert "circuit_insights" in text
    assert "<export" not in text
    assert "kicad_sch" not in text


def test_payload_is_size_limited():
    data = _data()
    payload = build_payload(data.components, data.nets, max_components=2, max_nets=1)
    assert len(payload.components) == 2
    assert len(payload.nets) == 1


# --- response parsing -----------------------------------------------------

def test_parse_valid_response():
    analysis = parse_analysis(_response(_suggestion()))
    assert len(analysis.components) == 1
    assert analysis.components[0].component == "U2"
    assert analysis.components[0].confidence == 0.9


def test_parse_response_with_code_fence():
    text = "```json\n" + _response(_suggestion()) + "\n```"
    analysis = parse_analysis(text)
    assert analysis.components[0].component == "U2"


def test_parse_response_with_surrounding_text():
    text = "Here is the analysis:\n" + _response(_suggestion()) + "\nDone."
    analysis = parse_analysis(text)
    assert analysis.components[0].component == "U2"


def test_parse_rejects_empty_response():
    with pytest.raises(AIResponseError, match="empty"):
        parse_analysis("   ")


def test_parse_rejects_non_json_response():
    with pytest.raises(AIResponseError, match="JSON"):
        parse_analysis("I think U2 is a CAN transceiver.")


def test_parse_rejects_missing_components_list():
    with pytest.raises(AIResponseError, match="components"):
        parse_analysis('{"block_notes": []}')


def test_parse_rejects_invalid_confidence():
    with pytest.raises(AIResponseError, match="confidence"):
        parse_analysis(_response(_suggestion(confidence=1.5)))


def test_parse_rejects_non_string_evidence():
    bad = _suggestion()
    bad["evidence"] = [123]
    with pytest.raises(AIResponseError, match="evidence"):
        parse_analysis(_response(bad))


# --- validation -----------------------------------------------------------

def test_validation_accepts_consistent_suggestion():
    data = _data()
    analysis = parse_analysis(_response(_suggestion(block="COMMUNICATION")))
    result = validate_ai_analysis(analysis, data.components)
    assert result.suggestions[0].status == ACCEPTED
    assert result.accepted_count == 1


def test_validation_rejects_fake_component():
    data = _data()
    analysis = parse_analysis(_response(_suggestion(component="U99")))
    result = validate_ai_analysis(analysis, data.components)
    assert result.suggestions[0].status == REJECTED
    assert "does not exist" in result.suggestions[0].rejection_reason


def test_validation_rejects_fake_pin_in_evidence():
    data = _data()
    analysis = parse_analysis(_response(
        _suggestion(evidence=["Pin 99 carries CAN_TX"])
    ))
    result = validate_ai_analysis(analysis, data.components)
    assert result.suggestions[0].status == REJECTED
    assert "pin 99" in result.suggestions[0].rejection_reason.lower()


def test_validation_flags_rule_conflict():
    data = _data()
    analysis = parse_analysis(_response(_suggestion(block="POWER")))
    result = validate_ai_analysis(
        analysis, data.components, rule_blocks={"U2": "COMMUNICATION"}
    )
    suggestion = result.suggestions[0]
    assert suggestion.status == NEEDS_REVIEW
    assert suggestion.conflicts


def test_validation_flags_low_confidence():
    data = _data()
    analysis = parse_analysis(_response(_suggestion(confidence=0.3)))
    result = validate_ai_analysis(analysis, data.components)
    assert result.suggestions[0].status == NEEDS_REVIEW


def test_validation_flags_requires_review():
    data = _data()
    analysis = parse_analysis(_response(_suggestion(review=True)))
    result = validate_ai_analysis(analysis, data.components)
    assert result.suggestions[0].status == NEEDS_REVIEW


# --- engine ---------------------------------------------------------------

def test_engine_disabled_does_not_call_provider():
    provider = FakeProvider(_response(_suggestion()))
    result = run_ai_analysis(_config(enabled=False), *_data_pair(), provider=provider)
    assert result.status == "DISABLED"
    assert provider.calls == 0


def _data_pair():
    data = _data()
    return data.components, data.nets


def test_engine_completes_with_valid_response():
    provider = FakeProvider(_response(_suggestion(block="COMMUNICATION")))
    result = run_ai_analysis(_config(), *_data_pair(), provider=provider)
    assert result.status == "COMPLETED"
    assert result.validation.accepted_count == 1
    assert result.attempts == 1


def test_engine_retries_then_fails_on_provider_error():
    provider = FakeProvider(error=AIProviderError("connection refused"))
    result = run_ai_analysis(_config(max_retries=1), *_data_pair(), provider=provider)
    assert result.status == "FAILED"
    assert provider.calls == 2
    assert "connection refused" in result.error


def test_engine_retries_on_invalid_json():
    provider = FakeProvider("not json at all")
    result = run_ai_analysis(_config(max_retries=1), *_data_pair(), provider=provider)
    assert result.status == "FAILED"
    assert provider.calls == 2


def test_engine_timeout_is_contained():
    provider = FakeProvider(error=AIProviderError("request timed out"))
    result = run_ai_analysis(_config(max_retries=0), *_data_pair(), provider=provider)
    assert result.status == "FAILED"
    assert "timed out" in result.error


def test_engine_unexpected_provider_exception_is_contained():
    provider = FakeProvider(error=RuntimeError("boom"))
    result = run_ai_analysis(_config(max_retries=0), *_data_pair(), provider=provider)
    assert result.status == "FAILED"
    assert "Unexpected provider error" in result.error


def test_file_provider_feeds_same_validation_pipeline(tmp_path):
    path = tmp_path / "analysis.json"
    path.write_text(_response(_suggestion(component="U99")), encoding="utf-8")
    provider = FileProvider(path)
    result = run_ai_analysis(
        _config(provider="file", file_path=str(path)), *_data_pair(), provider=provider
    )
    assert result.status == "COMPLETED"
    assert result.validation.suggestions[0].status == REJECTED


def test_file_provider_missing_file_fails_cleanly(tmp_path):
    provider = FileProvider(tmp_path / "missing.json")
    result = run_ai_analysis(
        _config(provider="file", file_path="missing.json"), *_data_pair(), provider=provider
    )
    assert result.status == "FAILED"
    assert "Cannot read AI analysis file" in result.error


def test_ai_never_changes_netlist_data():
    data = _data()
    before = {
        c.reference: {p.number: p.net for p in c.pins} for c in data.components
    }
    provider = FakeProvider(_response(
        _suggestion(block="COMMUNICATION"),
        _suggestion(component="U1", block="MCU", confidence=0.95),
    ))
    run_ai_analysis(_config(), data.components, data.nets, provider=provider)
    after = {
        c.reference: {p.number: p.net for p in c.pins} for c in data.components
    }
    assert before == after
