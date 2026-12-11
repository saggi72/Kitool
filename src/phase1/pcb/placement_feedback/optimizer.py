"""Multi-objective candidate optimization and ranking (M25.5).

Scores valid candidates with a weighted objective and keeps a Pareto
front. Hard constraints are evaluated separately (Phase 4) and never
traded against soft objectives.

Objectives:

  - grouping: mean distance of the moved component to its group members
  - routing: estimated airwire length change for the affected nets
  - congestion: local component density around the candidate position
  - region: distance to the target functional region centre
  - visual: deviation from the reference layout, when available

An objective without data stays NOT_VERIFIED and is excluded from the
weighted sum; it is never assigned an arbitrary score.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import CANDIDATE_VALID, PlacementCandidate

# Default objective weights. Lower cost is better.
DEFAULT_WEIGHTS = {
    "grouping": 1.0,
    "routing": 1.0,
    "congestion": 0.5,
    "region": 1.0,
    "visual": 0.3,
}

# Normalisation distances, in mm.
GROUPING_SCALE_MM = 30.0
ROUTING_SCALE_MM = 100.0
REGION_SCALE_MM = 50.0

# Congestion: components within this radius count as neighbours.
CONGESTION_RADIUS_MM = 10.0
CONGESTION_SCALE = 10.0


@dataclass
class OptimizationConfig:
    """Optimization parameters."""

    weights: dict = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    max_candidates: int = 200
    keep_pareto: bool = True


@dataclass
class ScoredCandidate:
    """One candidate with its objective breakdown."""

    candidate: PlacementCandidate
    objectives: dict = field(default_factory=dict)
    total: float = 0.0

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate.candidate_id,
            "component_reference": self.candidate.component_reference,
            "objectives": dict(self.objectives),
            "total": round(self.total, 4),
        }


@dataclass
class RankingResult:
    """Ranked candidates and the Pareto front."""

    ranked: list[ScoredCandidate] = field(default_factory=list)
    pareto_front: list[str] = field(default_factory=list)
    best_candidate_id: str = ""
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "ranked_count": len(self.ranked),
            "best_candidate_id": self.best_candidate_id,
            "pareto_front": list(self.pareto_front),
            "ranked": [r.to_dict() for r in self.ranked],
        }


def _distance(x0: float, y0: float, x1: float, y1: float) -> float:
    return math.hypot(x1 - x0, y1 - y0)


def _grouping_cost(
    candidate: PlacementCandidate,
    positions: dict[str, tuple[float, float]],
    groups: dict[str, list[str]],
) -> float | None:
    """Mean distance from the candidate position to its group members."""
    reference = candidate.component_reference
    members = groups.get(reference, [])
    others = [m for m in members if m != reference and m in positions]
    if not others:
        return None
    total = sum(
        _distance(candidate.candidate_x_mm, candidate.candidate_y_mm,
                  *positions[m])
        for m in others
    )
    return min(1.0, total / len(others) / GROUPING_SCALE_MM)


def _routing_cost(
    candidate: PlacementCandidate,
    positions: dict[str, tuple[float, float]],
    nets_by_ref: dict[str, set[str]],
) -> float | None:
    """Airwire length change for the nets of the moved component."""
    reference = candidate.component_reference
    nets = nets_by_ref.get(reference, set())
    if not nets:
        return None
    total_before = 0.0
    total_after = 0.0
    for other, other_nets in nets_by_ref.items():
        if other == reference or other not in positions:
            continue
        if not (nets & other_nets):
            continue
        ox, oy = positions[other]
        total_before += _distance(
            candidate.original_x_mm, candidate.original_y_mm, ox, oy
        )
        total_after += _distance(
            candidate.candidate_x_mm, candidate.candidate_y_mm, ox, oy
        )
    if total_before == 0.0 and total_after == 0.0:
        return None
    # Positive when the candidate shortens the airwires.
    improvement = (total_before - total_after) / ROUTING_SCALE_MM
    return max(0.0, min(1.0, 0.5 - improvement / 2.0))


def _congestion_cost(
    candidate: PlacementCandidate,
    positions: dict[str, tuple[float, float]],
) -> float | None:
    """Local component density around the candidate position."""
    if not positions:
        return None
    neighbours = sum(
        1 for ref, (x, y) in positions.items()
        if ref != candidate.component_reference
        and _distance(candidate.candidate_x_mm, candidate.candidate_y_mm,
                      x, y) <= CONGESTION_RADIUS_MM
    )
    return min(1.0, neighbours / CONGESTION_SCALE)


def _region_cost(
    candidate: PlacementCandidate,
    region_centres: dict[str, tuple[float, float]],
    target_region: str,
) -> float | None:
    """Distance to the target functional region centre."""
    centre = region_centres.get(target_region)
    if centre is None:
        return None
    distance = _distance(
        candidate.candidate_x_mm, candidate.candidate_y_mm, *centre
    )
    return min(1.0, distance / REGION_SCALE_MM)


def _visual_cost(
    candidate: PlacementCandidate,
    reference_positions: dict[str, tuple[float, float]],
) -> float | None:
    """Deviation from the reference layout, when a reference exists."""
    expected = reference_positions.get(candidate.component_reference)
    if expected is None:
        return None
    distance = _distance(
        candidate.candidate_x_mm, candidate.candidate_y_mm, *expected
    )
    return min(1.0, distance / GROUPING_SCALE_MM)


def score_candidate(
    candidate: PlacementCandidate,
    positions: dict[str, tuple[float, float]],
    groups: dict[str, list[str]],
    nets_by_ref: dict[str, set[str]],
    region_centres: dict[str, tuple[float, float]] | None = None,
    target_region: str = "",
    reference_positions: dict[str, tuple[float, float]] | None = None,
    config: OptimizationConfig | None = None,
    visual_costs: dict[str, float] | None = None,
) -> ScoredCandidate:
    """Score one candidate with every objective that has data.

    ``visual_costs`` maps a candidate id to the OpenCV visual cost. When
    it is given, the visual objective comes from the OpenCV analysis;
    otherwise it falls back to the reference layout deviation.
    """
    config = config or OptimizationConfig()
    objectives: dict = {}

    grouping = _grouping_cost(candidate, positions, groups)
    if grouping is not None:
        objectives["grouping"] = grouping
    routing = _routing_cost(candidate, positions, nets_by_ref)
    if routing is not None:
        objectives["routing"] = routing
    congestion = _congestion_cost(candidate, positions)
    if congestion is not None:
        objectives["congestion"] = congestion
    region = _region_cost(candidate, region_centres or {}, target_region)
    if region is not None:
        objectives["region"] = region
    if visual_costs is not None:
        visual = visual_costs.get(candidate.candidate_id)
    else:
        visual = _visual_cost(candidate, reference_positions or {})
    if visual is not None:
        objectives["visual"] = visual

    total = sum(
        config.weights.get(name, 0.0) * value
        for name, value in objectives.items()
    )
    candidate.objective_scores = dict(objectives)
    candidate.total_score = total
    return ScoredCandidate(candidate=candidate, objectives=objectives,
                           total=total)


def _dominates(a: ScoredCandidate, b: ScoredCandidate) -> bool:
    """True when a is no worse than b on every shared objective."""
    shared = set(a.objectives) & set(b.objectives)
    if not shared:
        return False
    no_worse = all(a.objectives[k] <= b.objectives[k] for k in shared)
    better = any(a.objectives[k] < b.objectives[k] for k in shared)
    return no_worse and better


def pareto_front(scored: list[ScoredCandidate]) -> list[str]:
    """Candidate ids that are not dominated by any other candidate."""
    front: list[str] = []
    for candidate in scored:
        if not any(
            _dominates(other, candidate)
            for other in scored if other is not candidate
        ):
            front.append(candidate.candidate.candidate_id)
    return front


def rank_candidates(
    candidates: list[PlacementCandidate],
    positions: dict[str, tuple[float, float]],
    groups: dict[str, list[str]] | None = None,
    nets_by_ref: dict[str, set[str]] | None = None,
    region_centres: dict[str, tuple[float, float]] | None = None,
    target_regions: dict[str, str] | None = None,
    reference_positions: dict[str, tuple[float, float]] | None = None,
    config: OptimizationConfig | None = None,
    visual_costs: dict[str, float] | None = None,
) -> RankingResult:
    """Score and rank the valid candidates.

    Invalid candidates never enter the ranking. The best candidate is the
    lowest total score; the Pareto front keeps the non-dominated ones.
    ``visual_costs`` feeds the OpenCV visual objective when available.
    """
    config = config or OptimizationConfig()
    result = RankingResult()
    groups = groups or {}
    nets_by_ref = nets_by_ref or {}
    target_regions = target_regions or {}

    scored: list[ScoredCandidate] = []
    for candidate in candidates:
        if candidate.status != CANDIDATE_VALID:
            continue
        scored.append(score_candidate(
            candidate, positions, groups, nets_by_ref,
            region_centres=region_centres,
            target_region=target_regions.get(candidate.candidate_id, ""),
            reference_positions=reference_positions,
            config=config,
            visual_costs=visual_costs,
        ))
        if len(scored) >= config.max_candidates:
            break

    if not scored:
        result.status = "NOT_VERIFIED"
        return result

    scored.sort(key=lambda s: s.total)
    result.ranked = scored
    result.best_candidate_id = scored[0].candidate.candidate_id
    if config.keep_pareto:
        result.pareto_front = pareto_front(scored)
    return result


def best_by_objective(
    ranking: RankingResult,
    objective: str,
) -> ScoredCandidate | None:
    """The best candidate for one objective, when it has data."""
    candidates = [
        s for s in ranking.ranked if objective in s.objectives
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda s: s.objectives[objective])
