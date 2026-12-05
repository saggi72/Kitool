"""M10 recommendation, AI review and workflow tests."""
import json
from pathlib import Path

import pytest

from phase1.ai import AIConfig, AIProvider, AIProviderError, AIRequest, AIResponse
from phase1.review import (
    AIReviewError,
    INFORMATIONAL,
    OPTIONAL,
    RECOMMENDED,
    REQUIRED_REVIEW,
    RecommendationCollector,
    ReviewFinding,
    ReviewWorkflow,
    WorkflowError,
    build_recommendations,
    build_review_payload,
    load_decisions,
    parse_review,
    run_ai_review,
    save_decisions,
    validate_review,
)

ROOT = Path(__file__).resolve().parents[1]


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


def _finding(severity="HIGH", category="ELECTRICAL", action="Fix it"):
    return ReviewFinding(
        "F1", "R1", category, "title", "description", severity,
        suggested_action=action, evidence_ids=["EV-1"],
    )


# --- recommendations ------------------------------------------------------

def test_recommendation_class_from_severity():
    collector = RecommendationCollector()
    findings = [
        _finding("CRITICAL"), _finding("HIGH"), _finding("MEDIUM"),
        _finding("LOW"), _finding("INFO"),
    ]
    build_recommendations(findings, collector)
    classes = [r.recommendation_class for r in collector.all()]
    assert classes == [REQUIRED_REVIEW, REQUIRED_REVIEW, RECOMMENDED,
                       OPTIONAL, INFORMATIONAL]


def test_recommendation_requires_human_approval():
    collector = RecommendationCollector()
    build_recommendations([_finding()], collector)
    assert collector.all()[0].human_approval_required is True


def test_recommendation_skips_findings_without_action():
    collector = RecommendationCollector()
    build_recommendations([_finding(action="")], collector)
    assert collector.all() == []


def test_recommendation_ids_are_unique():
    collector = RecommendationCollector()
    finding = _finding()
    collector.add(finding, "a", "b")
    collector.add(finding, "c", "d")
    ids = [r.recommendation_id for r in collector.all()]
    assert len(ids) == len(set(ids))


# --- AI review ------------------------------------------------------------

def _valid_review():
    return json.dumps({
        "review_summary": {"text": "Two findings need attention",
                           "evidence_ids": ["EV-1"]},
        "finding_explanations": [
            {"finding_id": "F1", "explanation": "Level mismatch",
             "impact": "Receiver may not detect the signal",
             "evidence_ids": ["EV-1"]},
        ],
        "additional_checks": [
            {"text": "Check the receiver VIH", "related_findings": ["F1"],
             "evidence_ids": ["EV-1"]},
        ],
        "items_for_engineer": [
            {"text": "Confirm the logic family", "related_findings": ["F1"],
             "evidence_ids": ["EV-1"]},
        ],
        "missing_information": ["Receiver datasheet"],
    })


def test_parse_valid_review():
    result = parse_review(_valid_review())
    assert result.status == "COMPLETED"
    assert result.review_summary["text"]
    assert len(result.finding_explanations) == 1


def test_parse_rejects_non_json():
    with pytest.raises(AIReviewError):
        parse_review("not json")


def test_parse_rejects_empty_summary_text():
    bad = json.loads(_valid_review())
    bad["review_summary"]["text"] = ""
    with pytest.raises(AIReviewError, match="text"):
        parse_review(json.dumps(bad))


def test_validate_rejects_unknown_finding():
    result = parse_review(_valid_review())
    problems = validate_review(result, {"F2"}, {"U1"}, {"EV-1"})
    assert any("unknown finding F1" in p for p in problems)


def test_validate_rejects_unknown_evidence():
    result = parse_review(_valid_review())
    problems = validate_review(result, {"F1"}, {"U1"}, {"EV-OTHER"})
    assert any("Unknown evidence ID" in p for p in problems)


def test_ai_review_disabled_does_not_call_provider():
    provider = FakeProvider(_valid_review())
    result = run_ai_review(
        _config(enabled=False), {}, {"F1"}, {"U1"}, {"EV-1"}, provider=provider,
    )
    assert result.status == "DISABLED"
    assert provider.calls == 0


def test_ai_review_completes():
    provider = FakeProvider(_valid_review())
    result = run_ai_review(
        _config(), {}, {"F1"}, {"U1"}, {"EV-1"}, provider=provider,
    )
    assert result.status == "COMPLETED"


def test_ai_review_rejects_hallucination():
    bad = json.loads(_valid_review())
    bad["finding_explanations"][0]["finding_id"] = "F404"
    provider = FakeProvider(json.dumps(bad))
    result = run_ai_review(
        _config(), {}, {"F1"}, {"U1"}, {"EV-1"}, provider=provider,
    )
    assert result.status == "REJECTED"
    assert "F404" in result.error


def test_ai_review_provider_failure_is_contained():
    provider = FakeProvider(error=AIProviderError("connection refused"))
    result = run_ai_review(
        _config(), {}, {"F1"}, {"U1"}, {"EV-1"}, provider=provider,
    )
    assert result.status == "FAILED"


def test_review_payload_has_no_raw_kicad():
    payload = build_review_payload(
        {"project": {"name": "board"}, "summary": {}}, [], {},
        [], type("S", (), {"all": lambda self: []})(),
    )
    text = json.dumps(payload)
    assert "<export" not in text
    assert "kicad_sch" not in text


# --- workflow -------------------------------------------------------------

def test_workflow_confirm():
    workflow = ReviewWorkflow()
    finding = _finding()
    workflow.register(finding)
    decision = workflow.decide("F1", "CONFIRM", comment="agreed", reviewer="eng")
    assert decision.previous_status == "OPEN"
    assert decision.new_status == "CONFIRMED"
    assert workflow.status_of("F1") == "CONFIRMED"


def test_workflow_reject():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    decision = workflow.decide("F1", "REJECT", comment="false positive")
    assert decision.new_status == "REJECTED"


def test_workflow_waive_requires_reason():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    with pytest.raises(WorkflowError, match="reason"):
        workflow.decide("F1", "WAIVE")


def test_workflow_waive_with_reason():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    decision = workflow.decide("F1", "WAIVE", comment="accepted risk")
    assert decision.new_status == "WAIVED"


def test_workflow_fixed_is_user_declared():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    decision = workflow.decide("F1", "MARK_FIXED", comment="changed R1")
    assert decision.new_status == "FIXED"
    assert decision.verified is False


def test_workflow_fixed_verified():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    decision = workflow.decide("F1", "MARK_FIXED", verified=True)
    assert decision.verified is True


def test_workflow_history_is_append_only():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    workflow.decide("F1", "COMMENT", comment="first")
    workflow.decide("F1", "CONFIRM", comment="second")
    history = workflow.history("F1")
    assert len(history) == 2
    assert history[0].comment == "first"
    assert history[1].comment == "second"


def test_workflow_unknown_finding():
    workflow = ReviewWorkflow()
    with pytest.raises(WorkflowError, match="Unknown finding"):
        workflow.decide("F404", "CONFIRM")


def test_workflow_unknown_decision():
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    with pytest.raises(WorkflowError, match="Unknown decision"):
        workflow.decide("F1", "APPROVE")


def test_workflow_save_and_load(tmp_path):
    workflow = ReviewWorkflow()
    workflow.register(_finding())
    workflow.decide("F1", "CONFIRM", comment="ok", reviewer="eng")
    path = tmp_path / "decisions.json"
    save_decisions(path, workflow)
    loaded = load_decisions(path)
    assert len(loaded) == 1
    assert loaded[0]["decision"] == "CONFIRM"


def test_workflow_load_missing_returns_empty(tmp_path):
    assert load_decisions(tmp_path / "missing.json") == []
