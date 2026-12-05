"""Engineering recommendation engine (M10.9).

Each finding can carry one or more recommendations. Recommendations never
change component values or connections; they describe what a human should
review or change.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Recommendation classes.
REQUIRED_REVIEW = "REQUIRED_REVIEW"
RECOMMENDED = "RECOMMENDED"
OPTIONAL = "OPTIONAL"
INFORMATIONAL = "INFORMATIONAL"

RECOMMENDATION_CLASSES = {REQUIRED_REVIEW, RECOMMENDED, OPTIONAL, INFORMATIONAL}

# Finding severity -> recommendation class.
_CLASS_BY_SEVERITY = {
    "CRITICAL": REQUIRED_REVIEW,
    "HIGH": REQUIRED_REVIEW,
    "MEDIUM": RECOMMENDED,
    "LOW": OPTIONAL,
    "INFO": INFORMATIONAL,
}


@dataclass
class Recommendation:
    recommendation_id: str
    finding_id: str
    proposed_action: str
    technical_reason: str
    expected_benefit: str = ""
    potential_side_effects: list[str] = field(default_factory=list)
    required_verification: list[str] = field(default_factory=list)
    datasheet_evidence: list[str] = field(default_factory=list)
    human_approval_required: bool = True
    recommendation_class: str = RECOMMENDED

    def to_dict(self) -> dict:
        return {
            "recommendation_id": self.recommendation_id,
            "finding_id": self.finding_id,
            "proposed_action": self.proposed_action,
            "technical_reason": self.technical_reason,
            "expected_benefit": self.expected_benefit,
            "potential_side_effects": list(self.potential_side_effects),
            "required_verification": list(self.required_verification),
            "datasheet_evidence": list(self.datasheet_evidence),
            "human_approval_required": self.human_approval_required,
            "recommendation_class": self.recommendation_class,
        }


class RecommendationCollector:
    """Collects recommendations and assigns stable IDs."""

    def __init__(self) -> None:
        self._recommendations: list[Recommendation] = []
        self._ids: set[str] = set()

    def add(self, finding, proposed_action: str, technical_reason: str,
            **kwargs) -> Recommendation:
        base = f"REC-{finding.finding_id}"
        recommendation_id = base
        counter = 2
        while recommendation_id in self._ids:
            recommendation_id = f"{base}-{counter}"
            counter += 1
        self._ids.add(recommendation_id)
        recommendation = Recommendation(
            recommendation_id=recommendation_id,
            finding_id=finding.finding_id,
            proposed_action=proposed_action,
            technical_reason=technical_reason,
            recommendation_class=_CLASS_BY_SEVERITY.get(
                finding.severity, RECOMMENDED
            ),
            **kwargs,
        )
        self._recommendations.append(recommendation)
        return recommendation

    def all(self) -> list[Recommendation]:
        return list(self._recommendations)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "recommendation_count": len(self._recommendations),
            "recommendations": [r.to_dict() for r in self._recommendations],
        }


def build_recommendations(findings, collector: RecommendationCollector) -> None:
    """Create a recommendation for every finding that has a suggested action."""
    for finding in findings:
        if not finding.suggested_action:
            continue
        collector.add(
            finding,
            proposed_action=finding.suggested_action,
            technical_reason=finding.description,
            expected_benefit=_benefit_for(finding.category),
            required_verification=[
                "Confirm the change against the component datasheet.",
                "Re-run the analysis after the schematic is updated.",
            ],
            datasheet_evidence=list(finding.datasheet_references),
        )


def _benefit_for(category: str) -> str:
    return {
        "ELECTRICAL": "Prevents logic-level and rating violations.",
        "POWER": "Improves power path robustness and regulation margin.",
        "SIGNAL": "Improves signal integrity and interface reliability.",
        "PROTECTION": "Reduces the risk of damage from fault conditions.",
        "THERMAL": "Reduces the risk of overheating and thermal shutdown.",
        "DFM": "Improves manufacturability and BOM completeness.",
        "DFT": "Improves production testability and debug access.",
        "AI": "Adds a semantic cross-check to the rule-based review.",
    }.get(category, "Improves design robustness.")
