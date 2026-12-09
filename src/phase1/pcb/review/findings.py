"""PCB review findings (M13.10).

A PCB finding is one review conclusion with a stable ID, rule ID, category,
severity, status, affected objects, coordinates, evidence, engineering
rationale, recommended action, confidence, verification method and provenance.

NOT_VERIFIED is never turned into PASS.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Severity levels.
CRITICAL = "CRITICAL"
ERROR = "ERROR"
WARNING = "WARNING"
INFO = "INFO"

SEVERITIES = {CRITICAL, ERROR, WARNING, INFO}

# Statuses.
PASS = "PASS"
FAIL = "FAIL"
STATUS_WARNING = "WARNING"
STATUS_INFO = "INFO"
NOT_VERIFIED = "NOT_VERIFIED"
NEEDS_REVIEW = "NEEDS_REVIEW"
NOT_APPLICABLE = "NOT_APPLICABLE"
WAIVED = "WAIVED"

STATUSES = {
    PASS, FAIL, STATUS_WARNING, STATUS_INFO, NOT_VERIFIED,
    NEEDS_REVIEW, NOT_APPLICABLE, WAIVED,
}

# Categories.
CAT_ELECTRICAL = "ELECTRICAL"
CAT_CONNECTIVITY = "CONNECTIVITY"
CAT_PLACEMENT = "PLACEMENT"
CAT_ZONE = "FUNCTIONAL_ZONE"
CAT_POWER = "POWER_INTEGRITY"
CAT_THERMAL = "THERMAL"
CAT_ROUTING = "ROUTING"
CAT_SIGNAL = "SIGNAL_INTEGRITY"
CAT_MECHANICAL = "MECHANICAL"
CAT_DFM = "DFM"
CAT_DRC = "KICAD_DRC"
CAT_TRACK_SIZING = "TRACK_SIZING"
CAT_USER = "USER_CUSTOM"

CATEGORIES = {
    CAT_ELECTRICAL, CAT_CONNECTIVITY, CAT_PLACEMENT, CAT_ZONE,
    CAT_POWER, CAT_THERMAL, CAT_ROUTING, CAT_SIGNAL, CAT_MECHANICAL,
    CAT_DFM, CAT_DRC, CAT_TRACK_SIZING, CAT_USER,
}

# Verification methods.
VERIFY_GEOMETRY = "GEOMETRY"
VERIFY_RULE = "RULE"
VERIFY_DRC = "KICAD_DRC"
VERIFY_CALCULATION = "CALCULATION"
VERIFY_MANUAL = "MANUAL"
VERIFY_NONE = "NONE"


@dataclass
class PCBFinding:
    finding_id: str
    rule_id: str
    category: str
    severity: str
    status: str
    description: str
    component: str = ""
    net: str = ""
    footprint: str = ""
    layer: str = ""
    coordinates: dict = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    rationale: str = ""
    recommended_action: str = ""
    confidence: float = 0.0
    verification_method: str = VERIFY_NONE
    provenance: str = ""

    def __post_init__(self) -> None:
        self.severity = str(self.severity).upper()
        self.status = str(self.status).upper()
        if self.severity not in SEVERITIES:
            raise ValueError(f"Unknown severity: {self.severity}")
        if self.status not in STATUSES:
            raise ValueError(f"Unknown status: {self.status}")
        if self.category not in CATEGORIES:
            raise ValueError(f"Unknown category: {self.category}")

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "status": self.status,
            "description": self.description,
            "component": self.component,
            "net": self.net,
            "footprint": self.footprint,
            "layer": self.layer,
            "coordinates": dict(self.coordinates),
            "evidence": list(self.evidence),
            "rationale": self.rationale,
            "recommended_action": self.recommended_action,
            "confidence": round(self.confidence, 3),
            "verification_method": self.verification_method,
            "provenance": self.provenance,
        }


class PCBFindingCollector:
    """Collects PCB findings and assigns unique IDs."""

    def __init__(self) -> None:
        self._findings: list[PCBFinding] = []
        self._ids: set[str] = set()

    def add(
        self,
        rule_id: str,
        category: str,
        severity: str,
        status: str,
        description: str,
        subject: str = "",
        **kwargs,
    ) -> PCBFinding:
        base = f"PCB-{rule_id}-{subject}" if subject else f"PCB-{rule_id}"
        finding_id = base
        counter = 2
        while finding_id in self._ids:
            finding_id = f"{base}-{counter}"
            counter += 1
        self._ids.add(finding_id)
        finding = PCBFinding(
            finding_id=finding_id,
            rule_id=rule_id,
            category=category,
            severity=severity,
            status=status,
            description=description,
            **kwargs,
        )
        self._findings.append(finding)
        return finding

    def all(self) -> list[PCBFinding]:
        return list(self._findings)

    def by_category(self, category: str) -> list[PCBFinding]:
        return [f for f in self._findings if f.category == category]

    def by_severity(self, severity: str) -> list[PCBFinding]:
        return [f for f in self._findings if f.severity == severity]

    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self._findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self._findings:
            counts[finding.status] = counts.get(finding.status, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "finding_count": len(self._findings),
            "severity_counts": self.counts(),
            "status_counts": self.status_counts(),
            "findings": [f.to_dict() for f in self._findings],
        }
