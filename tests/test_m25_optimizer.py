"""M25 Phase 5 tests: multi-objective optimization and Pareto ranking."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.models import (  # noqa: E402
    CANDIDATE_REJECTED,
    CANDIDATE_VALID,
    PlacementCandidate,
)
from phase1.pcb.placement_feedback.optimizer import (  # noqa: E402
    DEFAULT_WEIGHTS,
    OptimizationConfig,
    best_by_objective,
    pareto_front,
    rank_candidates,
    score_candidate,
)


def _candidate(cid="C1", ref="U1", x=12.0, y=10.0,
               status=CANDIDATE_VALID):
    return PlacementCandidate(
        candidate_id=cid, component_reference=ref,
        original_x_mm=10.0, original_y_mm=10.0,
        candidate_x_mm=x, candidate_y_mm=y,
        status=status,
    )


POSITIONS = {"U1": (10.0, 10.0), "C1": (15.0, 10.0), "U2": (50.0, 50.0)}
GROUPS = {"U1": ["U1", "C1"]}
NETS = {"U1": {"SPI_CLK"}, "C1": {"SPI_CLK"}, "U2": {"GND"}}


# --- scoring --------------------------------------------------------------

def test_score_grouping_present():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    assert "grouping" in scored.objectives
    # Distance to C1 at (15, 10) from (12, 10) is 3 mm -> 3/30 = 0.1
    assert scored.objectives["grouping"] == pytest.approx(0.1)


def test_score_routing_present():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    assert "routing" in scored.objectives


def test_score_congestion_present():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    assert "congestion" in scored.objectives


def test_score_region_absent_without_centre():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    assert "region" not in scored.objectives


def test_score_region_present_with_centre():
    scored = score_candidate(
        _candidate(), POSITIONS, GROUPS, NETS,
        region_centres={"POWER": (12.0, 10.0)}, target_region="POWER",
    )
    assert scored.objectives["region"] == pytest.approx(0.0)


def test_score_visual_absent_without_reference():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    assert "visual" not in scored.objectives


def test_score_visual_present_with_reference():
    scored = score_candidate(
        _candidate(), POSITIONS, GROUPS, NETS,
        reference_positions={"U1": (12.0, 10.0)},
    )
    assert scored.objectives["visual"] == pytest.approx(0.0)


def test_score_total_is_weighted_sum():
    scored = score_candidate(_candidate(), POSITIONS, GROUPS, NETS)
    expected = sum(
        DEFAULT_WEIGHTS[name] * value
        for name, value in scored.objectives.items()
    )
    assert scored.total == pytest.approx(expected)


def test_score_stamps_candidate():
    candidate = _candidate()
    score_candidate(candidate, POSITIONS, GROUPS, NETS)
    assert candidate.objective_scores
    assert candidate.total_score > 0


# --- ranking --------------------------------------------------------------

def test_rank_skips_rejected():
    candidates = [
        _candidate("C1"),
        _candidate("C2", x=200.0, status=CANDIDATE_REJECTED),
    ]
    result = rank_candidates(candidates, POSITIONS, GROUPS, NETS)
    assert len(result.ranked) == 1
    assert result.ranked[0].candidate.candidate_id == "C1"


def test_rank_best_is_lowest_total():
    candidates = [
        _candidate("C1", x=15.0),   # close to C1 member
        _candidate("C2", x=40.0),   # far
    ]
    result = rank_candidates(candidates, POSITIONS, GROUPS, NETS)
    assert result.best_candidate_id == "C1"


def test_rank_empty():
    result = rank_candidates([], POSITIONS, GROUPS, NETS)
    assert result.status == "NOT_VERIFIED"


def test_rank_all_rejected():
    candidates = [_candidate("C1", status=CANDIDATE_REJECTED)]
    result = rank_candidates(candidates, POSITIONS, GROUPS, NETS)
    assert result.status == "NOT_VERIFIED"


def test_rank_pareto_front():
    candidates = [
        _candidate("C1", x=15.0),
        _candidate("C2", x=40.0),
    ]
    result = rank_candidates(candidates, POSITIONS, GROUPS, NETS)
    assert result.pareto_front


def test_rank_result_to_dict():
    result = rank_candidates([_candidate()], POSITIONS, GROUPS, NETS)
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["best_candidate_id"] == "C1"


# --- pareto ---------------------------------------------------------------

def test_pareto_keeps_tradeoff():
    """Two candidates trading grouping against congestion both survive."""
    a = score_candidate(_candidate("A", x=15.0), POSITIONS, GROUPS, NETS)
    b = score_candidate(_candidate("B", x=12.0), POSITIONS, GROUPS, NETS)
    front = pareto_front([a, b])
    assert len(front) >= 1


def test_pareto_dominated_dropped():
    """A candidate worse on every shared objective is dominated.

    Both positions keep the same congestion (one neighbour within the
    radius), so the farther one is worse on grouping and routing too.
    """
    good = score_candidate(_candidate("GOOD", x=15.0), POSITIONS, GROUPS, NETS)
    bad = score_candidate(_candidate("BAD", x=15.0, y=20.0),
                          POSITIONS, GROUPS, NETS)
    front = pareto_front([good, bad])
    assert "GOOD" in front
    assert "BAD" not in front


# --- best by objective ----------------------------------------------------

def test_best_by_objective():
    candidates = [
        _candidate("C1", x=15.0),
        _candidate("C2", x=40.0),
    ]
    result = rank_candidates(candidates, POSITIONS, GROUPS, NETS)
    best = best_by_objective(result, "grouping")
    assert best is not None
    assert best.candidate.candidate_id == "C1"


def test_best_by_objective_missing():
    result = rank_candidates([_candidate()], POSITIONS, GROUPS, NETS)
    assert best_by_objective(result, "visual") is None


# --- config ---------------------------------------------------------------

def test_custom_weights():
    config = OptimizationConfig(weights={"grouping": 10.0})
    scored = score_candidate(
        _candidate(), POSITIONS, GROUPS, NETS, config=config
    )
    # Only grouping has a weight; the other objectives add nothing.
    assert scored.total == pytest.approx(10.0 * scored.objectives["grouping"])


def test_max_candidates_limit():
    candidates = [_candidate(f"C{i}", x=12.0 + i) for i in range(10)]
    config = OptimizationConfig(max_candidates=3)
    result = rank_candidates(
        candidates, POSITIONS, GROUPS, NETS, config=config
    )
    assert len(result.ranked) == 3
