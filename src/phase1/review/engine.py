"""Design review orchestrator (M10.1).

Runs every review module, collects findings, assesses risk, builds
recommendations and optionally runs the AI review. Each module is independent
so new review groups can be added without touching the others.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import CircuitContext
from .ai_review import AIReviewResult, build_review_payload, run_ai_review
from .dft import run_dft_review
from .dfm import run_dfm_review
from .electrical import run_electrical_review
from .findings import FindingCollector
from .power import run_power_review
from .protection import run_protection_review
from .recommendations import RecommendationCollector, build_recommendations
from .risk import assess_all
from .signal import run_signal_review
from .thermal import run_thermal_review

# Review modules in execution order: (name, runner).
REVIEW_MODULES = [
    ("electrical", run_electrical_review),
    ("power", run_power_review),
    ("signal", run_signal_review),
    ("protection", run_protection_review),
    ("thermal", run_thermal_review),
    ("dfm", run_dfm_review),
    ("dft", run_dft_review),
]


@dataclass
class ReviewResult:
    findings: list = field(default_factory=list)
    risk_assessment: dict = field(default_factory=dict)
    recommendations: list = field(default_factory=list)
    ai_review: AIReviewResult | None = None
    module_findings: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "finding_count": len(self.findings),
            "module_findings": dict(self.module_findings),
            "risk_assessment": self.risk_assessment,
            "recommendation_count": len(self.recommendations),
            "ai_review_status": self.ai_review.status if self.ai_review else "DISABLED",
        }


def run_design_review(
    components,
    nets,
    component_knowledge,
    evidence_store,
    unified_model: dict | None = None,
    ai_config=None,
    ai_provider=None,
) -> ReviewResult:
    """Run the full design review."""
    ctx = CircuitContext(components=components, nets=nets)
    collector = FindingCollector()
    module_findings: dict[str, int] = {}

    for name, runner in REVIEW_MODULES:
        before = len(collector.all())
        runner(ctx, component_knowledge, collector)
        module_findings[name] = len(collector.all()) - before

    findings = collector.all()
    risk_assessment = assess_all(findings)

    recommendation_collector = RecommendationCollector()
    build_recommendations(findings, recommendation_collector)

    ai_review = None
    if ai_config is not None and ai_config.enabled:
        payload = build_review_payload(
            unified_model or {}, findings, risk_assessment,
            component_knowledge, evidence_store,
        )
        ai_review = run_ai_review(
            ai_config,
            payload,
            finding_ids={f.finding_id for f in findings},
            component_refs={c.reference for c in components},
            evidence_ids={r.evidence_id for r in evidence_store.all()},
            provider=ai_provider,
        )

    return ReviewResult(
        findings=findings,
        risk_assessment=risk_assessment,
        recommendations=recommendation_collector.all(),
        ai_review=ai_review,
        module_findings=module_findings,
    )
