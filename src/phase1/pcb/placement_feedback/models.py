"""Placement feedback data model (M25.1).

Structured models for the intelligent placement feedback engine. Every
model carries its source, confidence and status. Coordinates are
millimetres in the KiCad board frame (Y grows downward), the same frame
the M14 auto-layout engine uses.

The models never claim an improvement: a metric that was not measured
stays NOT_VERIFIED.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# Feedback classification.
ACTIONABLE = "ACTIONABLE"
INFORMATIONAL = "INFORMATIONAL"
MANUAL_REVIEW = "MANUAL_REVIEW"
BLOCKED = "BLOCKED"
NOT_ACTIONABLE = "NOT_ACTIONABLE"

FEEDBACK_CLASSES = {
    ACTIONABLE, INFORMATIONAL, MANUAL_REVIEW, BLOCKED, NOT_ACTIONABLE,
}

# Candidate statuses.
CANDIDATE_VALID = "VALID"
CANDIDATE_REJECTED = "REJECTED"
CANDIDATE_NOT_VERIFIED = "NOT_VERIFIED"

CANDIDATE_STATUSES = {
    CANDIDATE_VALID, CANDIDATE_REJECTED, CANDIDATE_NOT_VERIFIED,
}

# Optimization execution statuses.
EXEC_COMPLETED = "COMPLETED"
EXEC_PARTIAL = "PARTIAL"
EXEC_NO_IMPROVEMENT = "NO_IMPROVEMENT"
EXEC_INFEASIBLE = "INFEASIBLE"
EXEC_NOT_VERIFIED = "NOT_VERIFIED"

EXECUTION_STATUSES = {
    EXEC_COMPLETED, EXEC_PARTIAL, EXEC_NO_IMPROVEMENT,
    EXEC_INFEASIBLE, EXEC_NOT_VERIFIED,
}

# Controller modes.
MODE_RECOMMEND_ONLY = "RECOMMEND_ONLY"
MODE_PREVIEW = "PREVIEW"
MODE_APPLY_TO_WORKING_COPY = "APPLY_TO_WORKING_COPY"
MODE_VALIDATE_ONLY = "VALIDATE_ONLY"

MODES = {
    MODE_RECOMMEND_ONLY, MODE_PREVIEW,
    MODE_APPLY_TO_WORKING_COPY, MODE_VALIDATE_ONLY,
}

# Candidate kinds.
KIND_LOCAL_TRANSLATION = "LOCAL_TRANSLATION"
KIND_GROUP_TRANSLATION = "GROUP_TRANSLATION"
KIND_GROUP_REPOSITION = "GROUP_REPOSITION"
KIND_ROTATION = "ROTATION"
KIND_REGION_ASSIGNMENT = "REGION_ASSIGNMENT"

CANDIDATE_KINDS = {
    KIND_LOCAL_TRANSLATION, KIND_GROUP_TRANSLATION,
    KIND_GROUP_REPOSITION, KIND_ROTATION, KIND_REGION_ASSIGNMENT,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PlacementFeedback:
    """One actionable placement feedback derived from an inspection finding."""

    feedback_id: str
    source_inspection_id: str = ""
    affected_components: list[str] = field(default_factory=list)
    failure_category: str = ""
    severity: str = ""
    description: str = ""
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    target_region: str = ""
    suggested_action: str = ""
    classification: str = NOT_ACTIONABLE
    status: str = "SUGGESTED"

    def __post_init__(self) -> None:
        if self.classification not in FEEDBACK_CLASSES:
            raise ValueError(
                f"Unknown feedback classification: {self.classification}"
            )

    @property
    def actionable(self) -> bool:
        return self.classification == ACTIONABLE

    def to_dict(self) -> dict:
        return {
            "feedback_id": self.feedback_id,
            "source_inspection_id": self.source_inspection_id,
            "affected_components": list(self.affected_components),
            "failure_category": self.failure_category,
            "severity": self.severity,
            "description": self.description,
            "evidence": list(self.evidence),
            "confidence": round(self.confidence, 3),
            "target_region": self.target_region,
            "suggested_action": self.suggested_action,
            "classification": self.classification,
            "status": self.status,
        }


@dataclass
class PlacementCandidate:
    """One candidate placement change for one component or group."""

    candidate_id: str
    component_reference: str
    kind: str = KIND_LOCAL_TRANSLATION
    original_x_mm: float = 0.0
    original_y_mm: float = 0.0
    candidate_x_mm: float = 0.0
    candidate_y_mm: float = 0.0
    original_rotation: float = 0.0
    candidate_rotation: float = 0.0
    affected_components: list[str] = field(default_factory=list)
    triggering_findings: list[str] = field(default_factory=list)
    constraint_results: list[dict] = field(default_factory=list)
    objective_scores: dict = field(default_factory=dict)
    total_score: float = 0.0
    confidence: float = 0.0
    status: str = CANDIDATE_NOT_VERIFIED
    rejection_reason: str = ""

    def __post_init__(self) -> None:
        if self.kind not in CANDIDATE_KINDS:
            raise ValueError(f"Unknown candidate kind: {self.kind}")
        if self.status not in CANDIDATE_STATUSES:
            raise ValueError(f"Unknown candidate status: {self.status}")

    @property
    def delta_mm(self) -> float:
        dx = self.candidate_x_mm - self.original_x_mm
        dy = self.candidate_y_mm - self.original_y_mm
        return (dx * dx + dy * dy) ** 0.5

    @property
    def valid(self) -> bool:
        return self.status == CANDIDATE_VALID

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "component_reference": self.component_reference,
            "kind": self.kind,
            "original_x_mm": round(self.original_x_mm, 4),
            "original_y_mm": round(self.original_y_mm, 4),
            "candidate_x_mm": round(self.candidate_x_mm, 4),
            "candidate_y_mm": round(self.candidate_y_mm, 4),
            "original_rotation": round(self.original_rotation, 3),
            "candidate_rotation": round(self.candidate_rotation, 3),
            "delta_mm": round(self.delta_mm, 4),
            "affected_components": list(self.affected_components),
            "triggering_findings": list(self.triggering_findings),
            "constraint_results": [dict(r) for r in self.constraint_results],
            "objective_scores": dict(self.objective_scores),
            "total_score": round(self.total_score, 4),
            "confidence": round(self.confidence, 3),
            "status": self.status,
            "rejection_reason": self.rejection_reason,
        }


@dataclass
class PlacementChangeSet:
    """A set of placement changes with its validation and rollback reference."""

    changeset_id: str
    source_board_hash: str = ""
    candidate_board_hash: str = ""
    changes: list[dict] = field(default_factory=list)
    validation_results: list[dict] = field(default_factory=list)
    rollback_reference: str = ""
    creation_timestamp: str = ""
    status: str = "SUGGESTED"

    def __post_init__(self) -> None:
        if not self.creation_timestamp:
            self.creation_timestamp = _utc_now()

    @property
    def change_count(self) -> int:
        return len(self.changes)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "changeset_id": self.changeset_id,
            "source_board_hash": self.source_board_hash,
            "candidate_board_hash": self.candidate_board_hash,
            "change_count": self.change_count,
            "changes": [dict(c) for c in self.changes],
            "validation_results": [dict(v) for v in self.validation_results],
            "rollback_reference": self.rollback_reference,
            "creation_timestamp": self.creation_timestamp,
            "status": self.status,
        }


@dataclass
class PlacementOptimizationResult:
    """Result of one placement feedback optimization run."""

    optimization_id: str
    input_board: str = ""
    input_findings: list[str] = field(default_factory=list)
    feedbacks: list[PlacementFeedback] = field(default_factory=list)
    generated_candidates: list[PlacementCandidate] = field(default_factory=list)
    rejected_candidates: list[PlacementCandidate] = field(default_factory=list)
    selected_candidate: PlacementCandidate | None = None
    pareto_front: list[str] = field(default_factory=list)
    changeset: PlacementChangeSet | None = None
    baseline_metrics: dict = field(default_factory=dict)
    optimized_metrics: dict = field(default_factory=dict)
    improvement_summary: dict = field(default_factory=dict)
    unresolved_findings: list[str] = field(default_factory=list)
    execution_status: str = EXEC_NOT_VERIFIED
    mode: str = MODE_RECOMMEND_ONLY
    elapsed_s: float = 0.0
    stopping_reason: str = ""

    def __post_init__(self) -> None:
        if self.execution_status not in EXECUTION_STATUSES:
            raise ValueError(
                f"Unknown execution status: {self.execution_status}"
            )
        if self.mode not in MODES:
            raise ValueError(f"Unknown mode: {self.mode}")

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "optimization_id": self.optimization_id,
            "input_board": self.input_board,
            "input_findings": list(self.input_findings),
            "mode": self.mode,
            "execution_status": self.execution_status,
            "feedback_count": len(self.feedbacks),
            "feedbacks": [f.to_dict() for f in self.feedbacks],
            "generated_count": len(self.generated_candidates),
            "generated_candidates": [
                c.to_dict() for c in self.generated_candidates
            ],
            "rejected_count": len(self.rejected_candidates),
            "rejected_candidates": [
                c.to_dict() for c in self.rejected_candidates
            ],
            "selected_candidate": (
                self.selected_candidate.to_dict()
                if self.selected_candidate else None
            ),
            "pareto_front": list(self.pareto_front),
            "changeset": self.changeset.to_dict() if self.changeset else None,
            "baseline_metrics": dict(self.baseline_metrics),
            "optimized_metrics": dict(self.optimized_metrics),
            "improvement_summary": dict(self.improvement_summary),
            "unresolved_findings": list(self.unresolved_findings),
            "elapsed_s": round(self.elapsed_s, 3),
            "stopping_reason": self.stopping_reason,
        }
