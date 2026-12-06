"""M13 feedback integration (M14.13).

Runs the M13 PCB review on an exported candidate and maps its findings into
placement feedback. M13 stays an independent reviewer; the optimizer never
grades itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# Feedback severities.
BLOCKING = "BLOCKING"
WARNING = "WARNING"
INFO = "INFO"


@dataclass
class FeedbackFinding:
    rule_id: str
    category: str
    severity: str
    status: str
    description: str
    subject: str = ""
    blocking: bool = False

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "status": self.status,
            "description": self.description,
            "subject": self.subject,
            "blocking": self.blocking,
        }


@dataclass
class FeedbackResult:
    status: str = "NOT_RUN"
    findings: list[FeedbackFinding] = field(default_factory=list)
    blocking_count: int = 0
    warning_count: int = 0
    error: str = ""

    @property
    def acceptable(self) -> bool:
        return self.status == "COMPLETED" and self.blocking_count == 0

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "acceptable": self.acceptable,
            "blocking_count": self.blocking_count,
            "warning_count": self.warning_count,
            "error": self.error,
            "finding_count": len(self.findings),
            "findings": [f.to_dict() for f in self.findings],
        }


# Categories that block a candidate when they fail.
_BLOCKING_CATEGORIES = {"CONNECTIVITY", "PLACEMENT", "DFM", "KICAD_DRC"}


def review_candidate(
    pcb_path: Path,
    context=None,
    zones=None,
    groups=None,
    board=None,
    kicad_cli: str | None = None,
    run_drc: bool = False,
) -> FeedbackResult:
    """Run the M13 review on a candidate PCB and map the findings."""
    from ..review import run_pcb_review

    try:
        review = run_pcb_review(
            pcb_path,
            context=context,
            zones=zones,
            groups=groups,
            board=board,
            kicad_cli=kicad_cli,
            run_drc=run_drc,
        )
    except Exception as exc:
        return FeedbackResult(status="FAILED", error=str(exc))

    result = FeedbackResult(status="COMPLETED")
    for finding in review.findings:
        blocking = (
            finding.category in _BLOCKING_CATEGORIES
            and finding.status == "FAIL"
        )
        feedback = FeedbackFinding(
            rule_id=finding.rule_id,
            category=finding.category,
            severity=finding.severity,
            status=finding.status,
            description=finding.description,
            subject=finding.component or finding.net or "",
            blocking=blocking,
        )
        result.findings.append(feedback)
        if blocking:
            result.blocking_count += 1
        elif finding.severity in {"CRITICAL", "ERROR", "WARNING"}:
            result.warning_count += 1

    return result


def feedback_penalty(feedback: FeedbackResult) -> float:
    """Convert feedback into a soft penalty for ranking."""
    if feedback.status != "COMPLETED":
        return 0.0
    return feedback.blocking_count * 100.0 + feedback.warning_count * 1.0
