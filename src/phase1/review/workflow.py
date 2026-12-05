"""Human review workflow (M10.12).

Reviewers can confirm, reject, comment, waive, mark fixed or request
re-analysis. Every decision is appended to a history that is never
overwritten. A user-declared FIXED is kept distinct from a verified fix.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .findings import (
    CONFIRMED,
    FIXED,
    OPEN,
    REJECTED,
    REVIEW_STATUSES,
    WAIVED,
)

DECISION_CONFIRM = "CONFIRM"
DECISION_REJECT = "REJECT"
DECISION_COMMENT = "COMMENT"
DECISION_WAIVE = "WAIVE"
DECISION_FIXED = "MARK_FIXED"
DECISION_REANALYZE = "REQUEST_REANALYSIS"

DECISIONS = {
    DECISION_CONFIRM, DECISION_REJECT, DECISION_COMMENT,
    DECISION_WAIVE, DECISION_FIXED, DECISION_REANALYZE,
}

# Decision -> new review status (COMMENT and REANALYZE keep the status).
_STATUS_BY_DECISION = {
    DECISION_CONFIRM: CONFIRMED,
    DECISION_REJECT: REJECTED,
    DECISION_WAIVE: WAIVED,
    DECISION_FIXED: FIXED,
}


class WorkflowError(ValueError):
    pass


@dataclass
class ReviewDecision:
    finding_id: str
    decision: str
    previous_status: str
    new_status: str
    comment: str = ""
    reviewer: str = ""
    timestamp: str = ""
    verified: bool = False

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "decision": self.decision,
            "previous_status": self.previous_status,
            "new_status": self.new_status,
            "comment": self.comment,
            "reviewer": self.reviewer,
            "timestamp": self.timestamp,
            "verified": self.verified,
        }


class ReviewWorkflow:
    """Applies review decisions and keeps an append-only history."""

    def __init__(self) -> None:
        self._history: list[ReviewDecision] = []
        self._status: dict[str, str] = {}

    def register(self, finding) -> None:
        self._status.setdefault(finding.finding_id, finding.review_status)

    def status_of(self, finding_id: str) -> str:
        return self._status.get(finding_id, OPEN)

    def decide(
        self,
        finding_id: str,
        decision: str,
        comment: str = "",
        reviewer: str = "",
        verified: bool = False,
    ) -> ReviewDecision:
        decision = decision.upper()
        if decision not in DECISIONS:
            raise WorkflowError(f"Unknown decision: {decision}")
        if finding_id not in self._status:
            raise WorkflowError(f"Unknown finding: {finding_id}")
        if decision == DECISION_WAIVE and not comment.strip():
            raise WorkflowError("A waiver requires a reason.")

        previous = self._status[finding_id]
        new_status = _STATUS_BY_DECISION.get(decision, previous)
        if new_status not in REVIEW_STATUSES:
            raise WorkflowError(f"Invalid new status: {new_status}")

        # A user-declared FIXED is not a verified fix.
        if decision == DECISION_FIXED and not verified:
            new_status = FIXED

        record = ReviewDecision(
            finding_id=finding_id,
            decision=decision,
            previous_status=previous,
            new_status=new_status,
            comment=comment,
            reviewer=reviewer,
            timestamp=datetime.now(timezone.utc).isoformat(),
            verified=verified,
        )
        self._history.append(record)
        self._status[finding_id] = new_status
        return record

    def history(self, finding_id: str | None = None) -> list[ReviewDecision]:
        if finding_id is None:
            return list(self._history)
        return [d for d in self._history if d.finding_id == finding_id]

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "decision_count": len(self._history),
            "statuses": dict(self._status),
            "decisions": [d.to_dict() for d in self._history],
        }


def load_decisions(path: Path | None) -> list[dict]:
    """Load previously saved review decisions."""
    if path is None or not Path(path).is_file():
        return []
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowError(f"Cannot read review decisions: {exc}") from exc
    if data.get("schema_version") != 1:
        raise WorkflowError("Review decisions must declare schema_version: 1.")
    return list(data.get("decisions", []))


def save_decisions(path: Path, workflow: ReviewWorkflow) -> None:
    Path(path).write_text(
        json.dumps(workflow.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def apply_saved_decisions(workflow: ReviewWorkflow, decisions: list[dict]) -> None:
    """Replay saved decisions onto a fresh workflow."""
    for entry in decisions:
        finding_id = str(entry.get("finding_id", ""))
        decision = str(entry.get("decision", ""))
        if not finding_id or decision not in DECISIONS:
            continue
        if finding_id not in workflow._status:
            continue
        workflow.decide(
            finding_id,
            decision,
            comment=str(entry.get("comment", "")),
            reviewer=str(entry.get("reviewer", "")),
            verified=bool(entry.get("verified", False)),
        )
