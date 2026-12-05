"""Review service (M11.7).

Wraps the review workflow so the GUI can list findings, apply decisions and
persist the decision history.
"""
from __future__ import annotations

from pathlib import Path

from ...review import (
    ReviewWorkflow,
    load_decisions,
    save_decisions,
)
from .log import LogService


class ReviewService:
    """Manages findings and review decisions for the GUI."""

    def __init__(self, log: LogService | None = None) -> None:
        self.log = log or LogService()
        self.workflow = ReviewWorkflow()
        self._findings: list = []

    def load_findings(self, findings) -> None:
        """Register findings with the workflow."""
        self._findings = list(findings)
        for finding in self._findings:
            self.workflow.register(finding)

    @property
    def findings(self) -> list:
        return list(self._findings)

    def findings_by_severity(self, severity: str) -> list:
        return [f for f in self._findings if f.severity == severity]

    def findings_by_category(self, category: str) -> list:
        return [f for f in self._findings if f.category == category]

    def findings_by_status(self, status: str) -> list:
        return [
            f for f in self._findings
            if self.workflow.status_of(f.finding_id) == status
        ]

    def severity_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self._findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def status_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for finding in self._findings:
            status = self.workflow.status_of(finding.finding_id)
            counts[status] = counts.get(status, 0) + 1
        return counts

    def decide(
        self,
        finding_id: str,
        decision: str,
        comment: str = "",
        reviewer: str = "",
        verified: bool = False,
    ):
        record = self.workflow.decide(
            finding_id, decision, comment=comment,
            reviewer=reviewer, verified=verified,
        )
        self.log.info(
            "review", "decision",
            finding_id=finding_id,
            decision=decision,
            new_status=record.new_status,
        )
        return record

    def history(self, finding_id: str | None = None):
        return self.workflow.history(finding_id)

    def save(self, path: Path) -> None:
        save_decisions(path, self.workflow)
        self.log.info("review", "decisions_saved", path=str(path))

    def load(self, path: Path) -> None:
        decisions = load_decisions(path)
        from ...review import apply_saved_decisions

        apply_saved_decisions(self.workflow, decisions)
        self.log.info("review", "decisions_loaded", count=len(decisions))
