"""Candidate comparison and ranking (M14.14).

Ranks candidates by their soft score. A candidate with hard violations is
INVALID and never wins, even with a better soft score. Trade-offs stay visible
in the breakdown.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import SOLUTION_INVALID, SOLUTION_VALID, PlacementSolution


@dataclass
class RankedCandidate:
    solution_id: str
    rank: int
    valid: bool
    total_score: float
    breakdown: dict = field(default_factory=dict)
    blocking_findings: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "solution_id": self.solution_id,
            "rank": self.rank,
            "valid": self.valid,
            "total_score": round(self.total_score, 4),
            "breakdown": dict(self.breakdown),
            "blocking_findings": self.blocking_findings,
            "warnings": list(self.warnings),
        }


@dataclass
class RankingResult:
    ranked: list[RankedCandidate] = field(default_factory=list)
    best_solution_id: str = ""
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "candidate_count": len(self.ranked),
            "best_solution_id": self.best_solution_id,
            "reason": self.reason,
            "ranked": [c.to_dict() for c in self.ranked],
        }


def rank_candidates(solutions: list[PlacementSolution]) -> RankingResult:
    """Rank solutions: valid candidates first, then by soft score."""
    result = RankingResult()
    if not solutions:
        result.reason = "No candidates to rank."
        return result

    entries: list[tuple[bool, float, PlacementSolution]] = []
    for solution in solutions:
        valid = (
            solution.status == SOLUTION_VALID
            and solution.score.hard_violations == 0
        )
        blocking = solution.m13_review_reference.get("blocking_count", 0)
        if blocking:
            valid = False
        entries.append((valid, solution.score.total, solution))

    entries.sort(key=lambda item: (not item[0], item[1]))

    for rank, (valid, total, solution) in enumerate(entries, start=1):
        warnings = []
        if not valid:
            warnings.append("Candidate has hard violations or blocking findings.")
        routing = solution.routing_estimation.get("warnings", [])
        warnings.extend(routing)
        thermal = solution.thermal_estimation.get("warnings", [])
        warnings.extend(thermal)
        result.ranked.append(RankedCandidate(
            solution_id=solution.solution_id,
            rank=rank,
            valid=valid,
            total_score=total,
            breakdown=solution.score.to_dict(),
            blocking_findings=solution.m13_review_reference.get(
                "blocking_count", 0
            ),
            warnings=warnings,
        ))

    best = next((c for c in result.ranked if c.valid), None)
    if best is not None:
        result.best_solution_id = best.solution_id
        result.reason = "Best valid candidate by soft score."
    else:
        result.best_solution_id = ""
        result.reason = "No valid candidate; every candidate has hard violations."

    return result


def compare_by_metric(
    solutions: list[PlacementSolution],
    metric: str,
) -> list[PlacementSolution]:
    """Sort solutions by one named soft metric."""
    def value(solution: PlacementSolution) -> float:
        return getattr(solution.score, metric, 0.0)

    return sorted(solutions, key=value)
