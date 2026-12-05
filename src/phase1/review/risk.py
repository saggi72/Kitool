"""Risk assessment (M10.8).

Risk level is derived from transparent rules: severity, evidence strength and
data completeness. AI confidence never decides the risk level.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .findings import CRITICAL, HIGH, INFO, LOW, MEDIUM

# Risk levels.
RISK_CRITICAL = "CRITICAL"
RISK_HIGH = "HIGH"
RISK_MEDIUM = "MEDIUM"
RISK_LOW = "LOW"
RISK_INFO = "INFO"

RISK_LEVELS = {RISK_CRITICAL, RISK_HIGH, RISK_MEDIUM, RISK_LOW, RISK_INFO}

# Base risk by severity.
_BASE_RISK = {
    CRITICAL: RISK_CRITICAL,
    HIGH: RISK_HIGH,
    MEDIUM: RISK_MEDIUM,
    LOW: RISK_LOW,
    INFO: RISK_INFO,
}

# Risk escalation when evidence is weak.
_ESCALATION = {
    RISK_CRITICAL: RISK_CRITICAL,
    RISK_HIGH: RISK_CRITICAL,
    RISK_MEDIUM: RISK_HIGH,
    RISK_LOW: RISK_MEDIUM,
    RISK_INFO: RISK_LOW,
}


@dataclass
class RiskAssessment:
    finding_id: str
    severity: str
    risk_level: str
    rationale: list[str] = field(default_factory=list)
    evidence_strength: str = ""
    data_completeness: str = ""

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "severity": self.severity,
            "risk_level": self.risk_level,
            "rationale": list(self.rationale),
            "evidence_strength": self.evidence_strength,
            "data_completeness": self.data_completeness,
        }


def assess_risk(finding) -> RiskAssessment:
    """Compute a transparent risk level for one finding.

    Rules:
    - Base risk comes from severity.
    - No evidence IDs -> escalate one level (unproven claim).
    - Calculation present with assumptions -> note it, keep base risk.
    - Datasheet reference present -> note stronger evidence.
    """
    rationale: list[str] = []
    base = _BASE_RISK.get(finding.severity, RISK_MEDIUM)
    rationale.append(f"Base risk from severity {finding.severity}: {base}.")

    evidence_strength = "NONE"
    if finding.evidence_ids:
        evidence_strength = "EVIDENCE"
        rationale.append(f"{len(finding.evidence_ids)} evidence record(s) cited.")
    if finding.datasheet_references:
        evidence_strength = "DATASHEET"
        rationale.append("Datasheet reference present.")

    data_completeness = "COMPLETE"
    if not finding.evidence_ids:
        data_completeness = "INCOMPLETE"
        base = _ESCALATION[base]
        rationale.append("No evidence cited: risk escalated one level.")

    if finding.calculation:
        rationale.append("Calculation details recorded.")
    if finding.assumptions:
        rationale.append(f"{len(finding.assumptions)} assumption(s) recorded.")

    return RiskAssessment(
        finding_id=finding.finding_id,
        severity=finding.severity,
        risk_level=base,
        rationale=rationale,
        evidence_strength=evidence_strength,
        data_completeness=data_completeness,
    )


def assess_all(findings) -> dict:
    """Assess every finding and summarize the review risk."""
    assessments = [assess_risk(f) for f in findings]
    counts: dict[str, int] = {}
    for assessment in assessments:
        counts[assessment.risk_level] = counts.get(assessment.risk_level, 0) + 1

    if counts.get(RISK_CRITICAL):
        overall = RISK_CRITICAL
    elif counts.get(RISK_HIGH):
        overall = RISK_HIGH
    elif counts.get(RISK_MEDIUM):
        overall = RISK_MEDIUM
    elif counts.get(RISK_LOW):
        overall = RISK_LOW
    else:
        overall = RISK_INFO

    return {
        "schema_version": 1,
        "overall_risk": overall,
        "risk_counts": counts,
        "assessments": [a.to_dict() for a in assessments],
    }
