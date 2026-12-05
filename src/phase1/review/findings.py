"""Design review findings (M10.8).

A finding is one review conclusion with a stable ID, category, severity, risk
level, related objects, evidence IDs, calculation details, assumptions,
confidence and review status. Findings are never merged across causes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Severity levels, strongest first.
CRITICAL = "CRITICAL"
HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"
INFO = "INFO"

SEVERITIES = {CRITICAL, HIGH, MEDIUM, LOW, INFO}

# Review statuses.
OPEN = "OPEN"
CONFIRMED = "CONFIRMED"
REJECTED = "REJECTED"
WAIVED = "WAIVED"
FIXED = "FIXED"
NEEDS_REVIEW = "NEEDS_REVIEW"

REVIEW_STATUSES = {OPEN, CONFIRMED, REJECTED, WAIVED, FIXED, NEEDS_REVIEW}

# Review categories.
CATEGORY_ELECTRICAL = "ELECTRICAL"
CATEGORY_POWER = "POWER"
CATEGORY_SIGNAL = "SIGNAL"
CATEGORY_PROTECTION = "PROTECTION"
CATEGORY_THERMAL = "THERMAL"
CATEGORY_DFM = "DFM"
CATEGORY_DFT = "DFT"
CATEGORY_AI = "AI"

CATEGORIES = {
    CATEGORY_ELECTRICAL, CATEGORY_POWER, CATEGORY_SIGNAL,
    CATEGORY_PROTECTION, CATEGORY_THERMAL, CATEGORY_DFM,
    CATEGORY_DFT, CATEGORY_AI,
}


@dataclass
class ReviewFinding:
    finding_id: str
    rule_id: str
    category: str
    title: str
    description: str
    severity: str
    risk_level: str = ""
    related_components: list[str] = field(default_factory=list)
    related_pins: list[str] = field(default_factory=list)
    related_nets: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    datasheet_references: list[str] = field(default_factory=list)
    calculation: dict[str, Any] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    confidence: float = 0.0
    review_status: str = OPEN
    suggested_action: str = ""
    source: str = ""

    def __post_init__(self) -> None:
        self.severity = str(self.severity).upper()
        self.review_status = str(self.review_status).upper()
        if self.severity not in SEVERITIES:
            raise ValueError(f"Unknown severity: {self.severity}")
        if self.review_status not in REVIEW_STATUSES:
            raise ValueError(f"Unknown review status: {self.review_status}")
        if self.category not in CATEGORIES:
            raise ValueError(f"Unknown category: {self.category}")

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "rule_id": self.rule_id,
            "category": self.category,
            "title": self.title,
            "description": self.description,
            "severity": self.severity,
            "risk_level": self.risk_level,
            "related_components": list(self.related_components),
            "related_pins": list(self.related_pins),
            "related_nets": list(self.related_nets),
            "evidence_ids": list(self.evidence_ids),
            "datasheet_references": list(self.datasheet_references),
            "calculation": dict(self.calculation),
            "assumptions": list(self.assumptions),
            "confidence": round(self.confidence, 3),
            "review_status": self.review_status,
            "suggested_action": self.suggested_action,
            "source": self.source,
        }


class FindingCollector:
    """Collects findings and assigns stable, unique finding IDs."""

    def __init__(self) -> None:
        self._findings: list[ReviewFinding] = []
        self._ids: set[str] = set()

    def add(
        self,
        rule_id: str,
        category: str,
        title: str,
        description: str,
        severity: str,
        subject: str = "",
        **kwargs,
    ) -> ReviewFinding:
        base = f"FND-{rule_id}-{subject}" if subject else f"FND-{rule_id}"
        finding_id = base
        counter = 2
        while finding_id in self._ids:
            finding_id = f"{base}-{counter}"
            counter += 1
        self._ids.add(finding_id)
        finding = ReviewFinding(
            finding_id=finding_id,
            rule_id=rule_id,
            category=category,
            title=title,
            description=description,
            severity=severity,
            **kwargs,
        )
        self._findings.append(finding)
        return finding

    def all(self) -> list[ReviewFinding]:
        return list(self._findings)

    def by_severity(self, severity: str) -> list[ReviewFinding]:
        return [f for f in self._findings if f.severity == severity]

    def by_category(self, category: str) -> list[ReviewFinding]:
        return [f for f in self._findings if f.category == category]

    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self._findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "finding_count": len(self._findings),
            "severity_counts": self.counts(),
            "findings": [f.to_dict() for f in self._findings],
        }
