"""Normalized validation findings (M07).

A finding always carries a rule ID, severity, subject, evidence and a review
status. Statuses follow the Phase 1 contract.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

PASS = "PASS"
FAIL = "FAIL"
WARNING = "WARNING"
INFO = "INFO"
NOT_VERIFIED = "NOT_VERIFIED"
NEEDS_REVIEW = "NEEDS_REVIEW"
WAIVED = "WAIVED"
ACCEPTED = "ACCEPTED"
REJECTED = "REJECTED"

# Severities accepted on a finding (ERROR is the input severity that maps to FAIL).
SEVERITIES = {PASS, FAIL, WARNING, INFO, NOT_VERIFIED, NEEDS_REVIEW, WAIVED, "ERROR"}
# Review statuses. ACCEPTED/REJECTED are used for AI conclusions.
STATUSES = {PASS, FAIL, WARNING, INFO, NOT_VERIFIED, NEEDS_REVIEW, WAIVED,
            ACCEPTED, REJECTED}

# Severity -> status used when a finding does not declare one.
_STATUS_BY_SEVERITY = {
    "ERROR": FAIL,
    "WARNING": WARNING,
    "INFO": INFO,
}


@dataclass
class ValidationFinding:
    rule_id: str
    severity: str
    message: str
    subject: str = ""
    evidence: Any = field(default_factory=dict)
    status: str = NOT_VERIFIED
    source: str = ""
    rule_version: int = 1
    suggested_action: str = ""
    related_components: list[str] = field(default_factory=list)
    related_nets: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.severity = str(self.severity).upper()
        self.status = str(self.status).upper()
        if self.severity not in SEVERITIES:
            raise ValueError(f"Unknown severity: {self.severity}")
        if self.status not in STATUSES:
            raise ValueError(f"Unknown status: {self.status}")

    def to_dict(self) -> dict:
        return asdict(self)


def from_engine_finding(finding, source: str = "engine") -> ValidationFinding:
    """Convert a models.Finding into a ValidationFinding."""
    status = getattr(finding, "status", "") or _STATUS_BY_SEVERITY.get(
        finding.severity.upper(), NOT_VERIFIED
    )
    evidence = finding.evidence if isinstance(finding.evidence, dict) else {}
    related_components = []
    related_nets = []
    if finding.subject:
        related_components.append(finding.subject.split(".", 1)[0])
    for key in ("net", "nets"):
        value = evidence.get(key)
        if isinstance(value, str):
            related_nets.append(value)
        elif isinstance(value, list):
            related_nets.extend(str(v) for v in value)
    return ValidationFinding(
        rule_id=finding.rule_id,
        severity=finding.severity,
        message=finding.message,
        subject=finding.subject,
        evidence=finding.evidence,
        status=status,
        source=source,
        related_components=related_components,
        related_nets=related_nets,
    )
