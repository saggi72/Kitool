"""Placement optimizer (M14.9, M14.10).

Simulated annealing over component positions and rotations. Hard constraint
violations make a candidate invalid; soft costs drive the search. The search is
deterministic for a given seed and bounded by iterations and a time limit.
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from .constraints import (
    ConstraintEvaluation,
    evaluate_hard_constraints,
    evaluate_soft_constraints,
)
from .geometry import Rect
from .initial import placements_to_rects
from .models import (
    CandidateScore,
    ComponentPlacement,
    OptimizationConfig,
    PlacementComponent,
)


@dataclass
class OptimizationResult:
    status: str = "COMPLETED"
    best_placements: list[ComponentPlacement] = field(default_factory=list)
    best_score: CandidateScore = field(default_factory=CandidateScore)
    best_evaluation: ConstraintEvaluation = field(
        default_factory=ConstraintEvaluation
    )
    iterations_run: int = 0
    accepted_moves: int = 0
    rejected_moves: int = 0
    elapsed_s: float = 0.0
    stopping_reason: str = ""
    seed: int = 42

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "iterations_run": self.iterations_run,
            "accepted_moves": self.accepted_moves,
            "rejected_moves": self.rejected_moves,
            "elapsed_s": round(self.elapsed_s, 3),
            "stopping_reason": self.stopping_reason,
            "seed": self.seed,
            "best_score": self.best_score.to_dict(),
            "best_evaluation": self.best_evaluation.to_dict(),
            "placement_count": len(self.best_placements),
        }


def _score_from_evaluation(
    evaluation: ConstraintEvaluation,
    config: OptimizationConfig,
) -> CandidateScore:
    score = CandidateScore(
        hard_violations=evaluation.hard_violations,
        group_dispersion=evaluation.soft_penalty("GROUP_DISPERSION"),
        zone=evaluation.soft_penalty("ZONE_COMPLIANCE"),
        weights=dict(config.weights),
    )
    score.compute_total()
    return score


def _clone(placements: list[ComponentPlacement]) -> list[ComponentPlacement]:
    return [
        ComponentPlacement(
            reference=p.reference, x_mm=p.x_mm, y_mm=p.y_mm,
            rotation=p.rotation, side=p.side, zone_id=p.zone_id,
            group_id=p.group_id, locked=p.locked, fixed=p.fixed,
            placement_reason=p.placement_reason, provenance=p.provenance,
        )
        for p in placements
    ]


def optimize_placement(
    initial_placements: list[ComponentPlacement],
    components: list[PlacementComponent],
    groups,
    zone_allocation,
    board: Rect,
    config: OptimizationConfig | None = None,
    keepouts: list[Rect] | None = None,
) -> OptimizationResult:
    """Run simulated annealing over the movable components."""
    config = config or OptimizationConfig()
    random.seed(config.seed)
    by_ref = {c.reference: c for c in components}
    movable = [
        p for p in initial_placements
        if not p.locked and not p.fixed
        and by_ref.get(p.reference) is not None
        and by_ref[p.reference].has_geometry
    ]

    def evaluate(placements: list[ComponentPlacement]) -> ConstraintEvaluation:
        rects = placements_to_rects(placements, components)
        evaluation = evaluate_hard_constraints(
            rects, by_ref, board, keepouts
        )
        evaluation.soft_results = evaluate_soft_constraints(
            rects, by_ref, groups, zone_allocation
        )
        return evaluation

    current = _clone(initial_placements)
    current_eval = evaluate(current)
    current_score = _score_from_evaluation(current_eval, config)

    best = _clone(current)
    best_eval = current_eval
    best_score = current_score

    started = time.monotonic()
    temperature = config.initial_temperature
    accepted = 0
    rejected = 0
    iterations = 0
    stopping = "ITERATIONS"

    for iteration in range(config.iterations):
        iterations = iteration + 1
        if time.monotonic() - started > config.time_limit_s:
            stopping = "TIME_LIMIT"
            break
        if not movable:
            stopping = "NO_MOVABLE_COMPONENTS"
            break

        candidate = _clone(current)
        target = random.choice(movable)
        index = next(
            i for i, p in enumerate(candidate) if p.reference == target.reference
        )
        placement = candidate[index]

        # Move or rotate.
        if random.random() < 0.7:
            placement.x_mm += random.uniform(-config.move_step_mm,
                                             config.move_step_mm)
            placement.y_mm += random.uniform(-config.move_step_mm,
                                             config.move_step_mm)
            placement.x_mm = min(max(placement.x_mm, board.x_mm + 1.0),
                                 board.right - 1.0)
            placement.y_mm = min(max(placement.y_mm, board.y_mm + 1.0),
                                 board.bottom - 1.0)
        else:
            placement.rotation = (
                placement.rotation + config.rotation_step_deg
            ) % 360.0

        candidate_eval = evaluate(candidate)
        candidate_score = _score_from_evaluation(candidate_eval, config)

        # Hard violations dominate: a move that reduces them is always taken.
        current_hard = current_eval.hard_violations
        candidate_hard = candidate_eval.hard_violations
        if candidate_hard < current_hard:
            current = candidate
            current_eval = candidate_eval
            current_score = candidate_score
            accepted += 1
            if (candidate_hard, candidate_score.total) < (
                best_eval.hard_violations, best_score.total
            ):
                best = _clone(candidate)
                best_eval = candidate_eval
                best_score = candidate_score
            continue

        # A move that keeps or adds hard violations is rejected.
        if candidate_hard > current_hard or not candidate_eval.valid:
            rejected += 1
            continue

        delta = candidate_score.total - current_score.total
        if delta <= 0 or random.random() < math.exp(-delta / max(temperature, 1e-6)):
            current = candidate
            current_eval = candidate_eval
            current_score = candidate_score
            accepted += 1
            if candidate_score.total < best_score.total:
                best = _clone(candidate)
                best_eval = candidate_eval
                best_score = candidate_score
        else:
            rejected += 1

        temperature *= config.cooling_rate

    return OptimizationResult(
        status="COMPLETED" if best_eval.valid else "INFEASIBLE",
        best_placements=best,
        best_score=best_score,
        best_evaluation=best_eval,
        iterations_run=iterations,
        accepted_moves=accepted,
        rejected_moves=rejected,
        elapsed_s=time.monotonic() - started,
        stopping_reason=stopping,
        seed=config.seed,
    )
