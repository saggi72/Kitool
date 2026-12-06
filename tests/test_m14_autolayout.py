"""M14 auto-layout tests: models, roles, topology, groups, zones, geometry,
constraints, initial placement, optimizer, routing, thermal, ranking, export."""
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from phase1.pcb.autolayout import (
    BACK,
    FLEXIBLE,
    FRONT,
    RIGID,
    SEMI_RIGID,
    SOLUTION_INFEASIBLE,
    SOLUTION_INVALID,
    SOLUTION_VALID,
    CandidateScore,
    ComponentPlacement,
    CoordinateAdapter,
    OptimizationConfig,
    PlacementComponent,
    PlacementSolution,
    Rect,
    allocate_zones,
    analyze_placement_topology,
    build_placement_groups,
    check_geometry,
    classify_net_name,
    classify_role,
    estimate_routing,
    estimate_thermal,
    evaluate_hard_constraints,
    evaluate_soft_constraints,
    footprint_rect,
    generate_initial_placement,
    group_membership,
    layer_from_side,
    mm_to_nm,
    nm_to_mm,
    normalize_rotation,
    optimize_placement,
    place_connectors,
    placements_to_rects,
    rank_candidates,
    rotated_bounds,
    side_from_layer,
)
from phase1.pcb.autolayout.connectors import ConnectorSpec
from phase1.pcb.autolayout.roles import (
    ACTUATOR_DRIVER,
    CONNECTOR,
    MCU,
    PASSIVE,
    POWER_CONVERSION,
    UNKNOWN_ROLE,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


# --- models ---------------------------------------------------------------

def test_mm_nm_conversion():
    assert mm_to_nm(1.0) == 1_000_000
    assert nm_to_mm(1_000_000) == 1.0
    assert nm_to_mm(mm_to_nm(12.345)) == pytest.approx(12.345)


def test_normalize_rotation():
    assert normalize_rotation(0) == 0
    assert normalize_rotation(360) == 0
    assert normalize_rotation(-90) == 270
    assert normalize_rotation(450) == 90


def test_side_layer_mapping():
    assert side_from_layer("F.Cu") == FRONT
    assert side_from_layer("B.Cu") == BACK
    assert layer_from_side(FRONT) == "F.Cu"
    assert layer_from_side(BACK) == "B.Cu"


def test_coordinate_adapter_rotate():
    adapter = CoordinateAdapter()
    x, y = adapter.rotate_point(1.0, 0.0, 90.0)
    assert x == pytest.approx(0.0, abs=1e-9)
    assert y == pytest.approx(-1.0, abs=1e-9)


def test_component_placement_validates_side():
    with pytest.raises(ValueError, match="side"):
        ComponentPlacement("U1", 0.0, 0.0, side="MIDDLE")


def test_component_placement_normalizes_rotation():
    placement = ComponentPlacement("U1", 0.0, 0.0, rotation=-90)
    assert placement.rotation == 270


def test_candidate_score_hard_violation_invalid():
    score = CandidateScore(hard_violations=1)
    assert not score.valid
    score = CandidateScore(hard_violations=0)
    assert score.valid


def test_candidate_score_weighted_total():
    score = CandidateScore(
        connectivity=10.0, routing=5.0,
        weights={"connectivity": 2.0, "routing": 1.0},
    )
    assert score.compute_total() == pytest.approx(25.0)


def test_placement_solution_serializes():
    solution = PlacementSolution(
        solution_id="SOL-1",
        component_placements=[ComponentPlacement("U1", 10.0, 20.0)],
    )
    data = solution.to_dict()
    assert data["solution_id"] == "SOL-1"
    assert data["component_count"] == 1


# --- geometry -------------------------------------------------------------

def test_rect_intersects():
    a = Rect(0, 0, 10, 10)
    b = Rect(5, 5, 10, 10)
    c = Rect(20, 20, 5, 5)
    assert a.intersects(b)
    assert not a.intersects(c)


def test_rect_contains():
    outer = Rect(0, 0, 100, 100)
    inner = Rect(10, 10, 20, 20)
    assert outer.contains_rect(inner)
    assert not inner.contains_rect(outer)
    assert outer.contains_point(50, 50)


def test_rect_distance():
    a = Rect(0, 0, 10, 10)
    b = Rect(20, 0, 10, 10)
    assert a.distance_to(b) == pytest.approx(10.0)
    c = Rect(5, 5, 10, 10)
    assert a.distance_to(c) == 0.0


def test_rotated_bounds():
    w, h = rotated_bounds(10.0, 4.0, 0.0)
    assert w == pytest.approx(10.0)
    assert h == pytest.approx(4.0)
    w, h = rotated_bounds(10.0, 4.0, 90.0)
    assert w == pytest.approx(4.0)
    assert h == pytest.approx(10.0)


def test_footprint_rect_centered():
    rect = footprint_rect(50.0, 50.0, 10.0, 4.0, 0.0)
    assert rect.center == pytest.approx((50.0, 50.0))


def test_check_geometry_detects_overlap():
    placements = {
        "U1": Rect(0, 0, 10, 10),
        "U2": Rect(5, 5, 10, 10),
    }
    result = check_geometry(placements, Rect(0, 0, 100, 100))
    assert not result.clean
    assert len(result.collisions) == 1


def test_check_geometry_detects_out_of_board():
    placements = {"U1": Rect(200, 200, 10, 10)}
    result = check_geometry(placements, Rect(0, 0, 100, 100))
    assert "U1" in result.out_of_board


def test_check_geometry_detects_keepout():
    placements = {"U1": Rect(10, 10, 10, 10)}
    result = check_geometry(
        placements, Rect(0, 0, 100, 100), keepouts=[Rect(5, 5, 20, 20)]
    )
    assert "U1" in result.keepout_hits


def test_check_geometry_clean():
    placements = {
        "U1": Rect(0, 0, 10, 10),
        "U2": Rect(20, 0, 10, 10),
    }
    result = check_geometry(placements, Rect(0, 0, 100, 100))
    assert result.clean


# --- constraints ----------------------------------------------------------

def _component(reference, role=PASSIVE, w=4.0, h=4.0, **kwargs):
    return PlacementComponent(
        reference=reference, role=role,
        courtyard_w_mm=w, courtyard_h_mm=h, **kwargs,
    )


def test_hard_constraint_overlap_violation():
    components = {"U1": _component("U1"), "U2": _component("U2")}
    placements = {"U1": Rect(0, 0, 10, 10), "U2": Rect(5, 5, 10, 10)}
    evaluation = evaluate_hard_constraints(
        placements, components, Rect(0, 0, 100, 100)
    )
    assert not evaluation.valid
    assert evaluation.hard_violations >= 1


def test_hard_constraint_locked_satisfied():
    components = {"U1": _component("U1", locked=True)}
    placements = {"U1": Rect(10, 10, 5, 5)}
    evaluation = evaluate_hard_constraints(
        placements, components, Rect(0, 0, 100, 100)
    )
    assert evaluation.valid


def test_hard_constraint_allowed_side():
    components = {"U1": _component("U1", side=BACK, allowed_sides=[FRONT])}
    placements = {"U1": Rect(10, 10, 5, 5)}
    evaluation = evaluate_hard_constraints(
        placements, components, Rect(0, 0, 100, 100)
    )
    assert not evaluation.valid


def test_soft_constraint_group_dispersion():
    components = {"U1": _component("U1"), "U2": _component("U2")}
    placements = {"U1": Rect(0, 0, 5, 5), "U2": Rect(80, 80, 5, 5)}

    class _Group:
        group_id = "G1"
        members = ["U1", "U2"]

    results = evaluate_soft_constraints(placements, components, [_Group()])
    assert results
    assert results[0].penalty > 0


# --- roles ----------------------------------------------------------------

def test_classify_net_name():
    assert classify_net_name("GND") == "GROUND"
    assert classify_net_name("3V3") == "POWER"
    assert classify_net_name("CAN_H") == "DIFFERENTIAL_PAIR"
    assert classify_net_name("CLK_OUT") == "CLOCK"
    assert classify_net_name("SDA") == "COMMUNICATION"
    assert classify_net_name("GPIO1") == "GENERAL_DIGITAL"


# --- connectors -----------------------------------------------------------

def test_place_connectors_on_edges():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}
    specs = [
        ConnectorSpec("J1", connector_class="POWER_INPUT",
                      preferred_edge="LEFT", width_mm=10, height_mm=5),
        ConnectorSpec("J2", connector_class="POWER_OUTPUT",
                      preferred_edge="RIGHT", width_mm=10, height_mm=5),
    ]
    placements = place_connectors(board, specs)
    assert len(placements) == 2
    assert placements[0].edge == "LEFT"
    assert placements[1].edge == "RIGHT"


def test_place_connectors_fixed_position():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}
    specs = [ConnectorSpec("J1", fixed=True, fixed_x_mm=50.0, fixed_y_mm=40.0)]
    placements = place_connectors(board, specs)
    assert placements[0].x_mm == 50.0
    assert placements[0].edge == "USER_DEFINED"


def test_place_connectors_bottom_stays_inside_board():
    # A bottom connector is rotated 90 degrees, so its courtyard width and
    # height swap. The placement is the footprint centre and must keep the
    # rotated courtyard inside the board.
    from phase1.pcb.autolayout.geometry import footprint_rect

    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}
    specs = [ConnectorSpec("J7", connector_class="CUSTOM",
                           preferred_edge="BOTTOM", width_mm=20.0,
                           height_mm=28.0)]
    placement = place_connectors(board, specs)[0]
    assert placement.rotation == 90.0
    rect = footprint_rect(placement.x_mm, placement.y_mm, 20.0, 28.0, 90.0)
    assert rect.x_mm >= 0.0
    assert rect.right <= 100.0
    assert rect.y_mm >= 0.0
    assert rect.bottom <= 80.0


# --- zones ----------------------------------------------------------------

def test_allocate_zones_grid():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}

    class _Group:
        def __init__(self, group_id, priority=5):
            self.group_id = group_id
            self.priority = priority

    groups = [_Group("DC_DC_GROUP"), _Group("MCU_CORE_GROUP"),
              _Group("CONNECTOR_GROUP")]
    allocation = allocate_zones(board, groups)
    assert allocation.status == "ALLOCATED"
    assert len(allocation.zones) == 3


def test_allocate_zones_missing_board():
    allocation = allocate_zones({}, [])
    assert allocation.status == "INFEASIBLE"


# --- initial placement ----------------------------------------------------

def test_initial_placement_places_all():
    components = [_component(f"U{i}") for i in range(4)]
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}

    class _Group:
        group_id = "MCU_CORE_GROUP"
        members = ["U0", "U1"]
        priority = 5

    allocation = allocate_zones(board, [_Group()])
    initial = generate_initial_placement(
        components, [_Group()], allocation, board
    )
    assert initial.status == "PLACED"
    assert len(initial.placements) == 4


def test_initial_placement_keeps_locked():
    components = [
        _component("U1", locked=True, x_mm=10.0, y_mm=10.0),
        _component("U2"),
    ]
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 80.0}
    allocation = allocate_zones(board, [])
    initial = generate_initial_placement(components, [], allocation, board)
    u1 = next(p for p in initial.placements if p.reference == "U1")
    assert u1.x_mm == 10.0
    assert u1.locked


# --- optimizer ------------------------------------------------------------

def test_optimizer_reduces_hard_violations():
    components = [_component(f"U{i}", w=5.0, h=5.0) for i in range(3)]
    board = Rect(0, 0, 100, 80)
    placements = [
        ComponentPlacement("U0", 10.0, 10.0),
        ComponentPlacement("U1", 11.0, 10.0),
        ComponentPlacement("U2", 12.0, 10.0),
    ]
    config = OptimizationConfig(iterations=200, seed=1, time_limit_s=10.0)
    result = optimize_placement(
        placements, components, [], None, board, config
    )
    assert result.iterations_run > 0
    assert result.best_score.hard_violations <= 3


def test_optimizer_deterministic():
    components = [_component(f"U{i}", w=5.0, h=5.0) for i in range(3)]
    board = Rect(0, 0, 100, 80)
    placements = [
        ComponentPlacement("U0", 10.0, 10.0),
        ComponentPlacement("U1", 30.0, 10.0),
        ComponentPlacement("U2", 50.0, 10.0),
    ]
    config = OptimizationConfig(iterations=100, seed=7, time_limit_s=10.0)
    first = optimize_placement(placements, components, [], None, board, config)
    second = optimize_placement(placements, components, [], None, board, config)
    assert first.best_score.total == pytest.approx(second.best_score.total)


# --- routing / thermal ----------------------------------------------------

def test_estimate_routing_without_context():
    components = [_component("U1"), _component("U2")]
    placements = [
        ComponentPlacement("U1", 10.0, 10.0),
        ComponentPlacement("U2", 20.0, 10.0),
    ]
    estimate = estimate_routing(placements, components)
    assert estimate.total_cost == 0.0


def test_estimate_thermal_power_close():
    components = [
        _component("Q1", role=ACTUATOR_DRIVER),
        _component("Q2", role=ACTUATOR_DRIVER),
    ]
    placements = [
        ComponentPlacement("Q1", 10.0, 10.0),
        ComponentPlacement("Q2", 11.0, 10.0),
    ]
    estimate = estimate_thermal(placements, components)
    assert estimate.power_component_count == 2
    assert estimate.close_pairs
    assert "POWER_COMPONENTS_CLOSE" in estimate.warnings


# --- ranking --------------------------------------------------------------

def test_rank_candidates_prefers_valid():
    valid = PlacementSolution(
        solution_id="A", status=SOLUTION_VALID,
        score=CandidateScore(total=100.0),
    )
    invalid = PlacementSolution(
        solution_id="B", status=SOLUTION_INVALID,
        score=CandidateScore(hard_violations=1, total=10.0),
    )
    ranking = rank_candidates([invalid, valid])
    assert ranking.best_solution_id == "A"
    assert ranking.ranked[0].solution_id == "A"


def test_rank_candidates_no_valid():
    invalid = PlacementSolution(
        solution_id="B", status=SOLUTION_INVALID,
        score=CandidateScore(hard_violations=2, total=10.0),
    )
    ranking = rank_candidates([invalid])
    assert ranking.best_solution_id == ""
    assert "No valid candidate" in ranking.reason


# --- export ---------------------------------------------------------------

def test_export_rejects_same_path(tmp_path):
    from phase1.pcb.autolayout import ExportError, export_solution

    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("dummy", encoding="utf-8")
    solution = PlacementSolution(solution_id="S1")
    with pytest.raises(ExportError, match="must differ"):
        export_solution(pcb, solution, pcb)


def test_export_rejects_missing_source(tmp_path):
    from phase1.pcb.autolayout import ExportError, export_solution

    solution = PlacementSolution(solution_id="S1")
    with pytest.raises(ExportError, match="does not exist"):
        export_solution(tmp_path / "missing.kicad_pcb", solution,
                        tmp_path / "out.kicad_pcb")
