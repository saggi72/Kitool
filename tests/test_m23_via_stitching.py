"""M23.1 tests: via stitching engine.

Covers the geometry helpers, the candidate generation, the validation
reasons (outside zone, zone edge, other net, keepout, board edge,
duplicate), the strategies and the summary.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.autorouting.geometry import (  # noqa: E402
    circle_clear_of_polygon,
    circle_inside_polygon,
    close_polygon,
    grid_points,
    perimeter_points,
    point_in_polygon,
    point_on_segment,
    point_polygon_edge_distance,
    point_segment_distance,
    polygon_area,
    polygon_bbox,
)
from phase1.pcb.autorouting.models import RoutingObstacle  # noqa: E402
from phase1.pcb.autorouting.via_stitching import (  # noqa: E402
    REASON_BOARD_EDGE,
    REASON_KEEPOUT,
    REASON_OTHER_NET,
    REASON_OUTSIDE_ZONE,
    REASON_ZONE_EDGE,
    STRATEGY_GRID,
    STRATEGY_PERIMETER,
    StitchConfig,
    ViaStitchCandidate,
    generate_via_stitching,
    summarize,
)
from phase1.pcb.review.data_analyzer import PCBZone  # noqa: E402

SQUARE = [(0.0, 0.0), (50.0, 0.0), (50.0, 50.0), (0.0, 50.0)]


def _zone(net="GND", layer="F.Cu", points=None):
    return PCBZone(
        net=net,
        layer=layer,
        filled=True,
        outline_points=[points or SQUARE],
        bbox={"x_mm": 0, "y_mm": 0, "width_mm": 50, "height_mm": 50},
    )


def _board(margin=5.0):
    return {
        "x_mm": -margin, "y_mm": -margin,
        "width_mm": 50 + 2 * margin, "height_mm": 50 + 2 * margin,
    }


# --- geometry -------------------------------------------------------------

def test_close_polygon_adds_first_point():
    closed = close_polygon(SQUARE)
    assert closed[0] == closed[-1]
    assert len(closed) == len(SQUARE) + 1


def test_close_polygon_already_closed():
    closed = SQUARE + [SQUARE[0]]
    assert close_polygon(closed) == closed


def test_polygon_bbox():
    assert polygon_bbox(SQUARE) == (0.0, 0.0, 50.0, 50.0)


def test_polygon_bbox_empty():
    assert polygon_bbox([]) == (0.0, 0.0, 0.0, 0.0)


def test_point_in_polygon_inside():
    assert point_in_polygon(25, 25, SQUARE)


def test_point_in_polygon_outside():
    assert not point_in_polygon(60, 25, SQUARE)


def test_point_in_polygon_on_edge():
    assert point_in_polygon(0, 25, SQUARE)


def test_point_in_polygon_on_vertex():
    assert point_in_polygon(0, 0, SQUARE)


def test_point_in_polygon_too_few_points():
    assert not point_in_polygon(0, 0, [(0, 0), (1, 1)])


def test_point_on_segment():
    assert point_on_segment(5, 0, (0, 0), (10, 0))
    assert not point_on_segment(5, 1, (0, 0), (10, 0))


def test_point_segment_distance():
    assert point_segment_distance(5, 3, (0, 0), (10, 0)) == pytest.approx(3.0)


def test_point_segment_distance_endpoint():
    distance = point_segment_distance(-3, 0, (0, 0), (10, 0))
    assert distance == pytest.approx(3.0)


def test_point_polygon_edge_distance():
    assert point_polygon_edge_distance(25, 25, SQUARE) == pytest.approx(25.0)
    assert point_polygon_edge_distance(0, 25, SQUARE) == pytest.approx(0.0)


def test_circle_inside_polygon():
    assert circle_inside_polygon(25, 25, 1.0, SQUARE)
    assert not circle_inside_polygon(0.5, 25, 1.0, SQUARE)


def test_circle_clear_of_polygon():
    assert circle_clear_of_polygon(60, 25, 1.0, SQUARE)
    assert not circle_clear_of_polygon(50.5, 25, 1.0, SQUARE)


def test_polygon_area():
    assert abs(polygon_area(SQUARE)) == pytest.approx(2500.0)


def test_perimeter_points():
    points = perimeter_points(SQUARE, 10.0)
    assert points
    for x, y in points:
        assert 0 <= x <= 50 and 0 <= y <= 50


def test_perimeter_points_inset():
    points = perimeter_points(SQUARE, 10.0, inset_mm=2.0)
    assert points
    # Every point moved inward from the boundary.
    for x, y in points:
        assert 0 < x < 50 and 0 < y < 50


def test_grid_points():
    points = grid_points((0, 0, 10, 10), 5.0)
    assert len(points) == 9
    assert (0.0, 0.0) in points
    assert (10.0, 10.0) in points


def test_grid_points_zero_spacing():
    assert grid_points((0, 0, 10, 10), 0.0) == []


# --- via stitching --------------------------------------------------------

def test_plan_needs_two_layers():
    plan = generate_via_stitching([_zone(layer="F.Cu")], "GND")
    assert plan.status == "NOT_APPLICABLE"
    assert "two" in plan.reason


def test_plan_no_zones():
    plan = generate_via_stitching([], "GND")
    assert plan.status == "NOT_APPLICABLE"


def test_plan_wrong_net():
    plan = generate_via_stitching([_zone(net="VCC")], "GND")
    assert plan.status == "NOT_APPLICABLE"


def test_plan_generates_candidates():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    assert plan.status == "COMPLETED"
    assert plan.candidates
    assert plan.accepted
    assert plan.layer_pairs


def test_plan_perimeter_strategy():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(
            spacing_mm=10.0, inset_mm=1.0, strategy=STRATEGY_PERIMETER
        ),
    )
    assert plan.status == "COMPLETED"
    assert plan.accepted
    assert all(c.strategy == STRATEGY_PERIMETER for c in plan.candidates)


def test_plan_grid_strategy():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0, strategy=STRATEGY_GRID),
    )
    assert all(c.strategy == STRATEGY_GRID for c in plan.candidates)


def test_candidate_outside_zone_rejected():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    # A zone whose bbox is far from the board: grid points fall outside it.
    far = [(200.0, 200.0), (210.0, 200.0), (210.0, 210.0), (200.0, 210.0)]
    zones = [
        PCBZone(net="GND", layer="F.Cu", filled=True,
                outline_points=[far], bbox={}),
        PCBZone(net="GND", layer="B.Cu", filled=True,
                outline_points=[far], bbox={}),
    ]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0),
    )
    # Every candidate is rejected: outside the zone or on its edge.
    assert plan.status == "INFEASIBLE"
    assert any(
        c.rejection_reason in {REASON_OUTSIDE_ZONE, REASON_ZONE_EDGE}
        for c in plan.rejected
    )


def test_candidate_other_net_rejected():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    obstacle = RoutingObstacle(
        kind="PAD", x_mm=20, y_mm=20, width_mm=5, height_mm=5,
        net="VCC", clearance_mm=0.2,
    )
    plan = generate_via_stitching(
        zones, "GND", obstacles=[obstacle], board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    assert any(
        c.rejection_reason == REASON_OTHER_NET for c in plan.rejected
    )


def test_candidate_keepout_rejected():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    obstacle = RoutingObstacle(
        kind="COPPER_KEEPOUT", x_mm=15, y_mm=15, width_mm=10, height_mm=10,
        net="", clearance_mm=0.0,
    )
    plan = generate_via_stitching(
        zones, "GND", obstacles=[obstacle], board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    assert any(c.rejection_reason == REASON_KEEPOUT for c in plan.rejected)


def test_candidate_board_edge_rejected():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    # A board smaller than the zone: the edge clearance rejects the border.
    tight_board = {
        "x_mm": 10, "y_mm": 10, "width_mm": 30, "height_mm": 30,
    }
    plan = generate_via_stitching(
        zones, "GND", board=tight_board,
        config=StitchConfig(
            spacing_mm=10.0, inset_mm=0.5, edge_clearance_mm=2.0
        ),
    )
    assert any(
        c.rejection_reason == REASON_BOARD_EDGE for c in plan.rejected
    )


def test_candidate_duplicate_rejected():
    """Two zones with the same polygon: the second copy is dropped early."""
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    # The same polygon on both layers gives the same grid points; the
    # duplicate positions are dropped by the seen set, so no candidate is
    # reported twice.
    positions = [(round(c.x_mm, 3), round(c.y_mm, 3)) for c in plan.candidates]
    assert len(positions) == len(set(positions))


def test_candidate_to_routing_via():
    candidate = ViaStitchCandidate(
        x_mm=10, y_mm=10, net="GND", from_layer="F.Cu", to_layer="B.Cu",
        diameter_mm=0.8, drill_mm=0.4,
    )
    via = candidate.to_routing_via()
    assert via.net == "GND"
    assert via.x_mm == 10


def test_plan_to_dict():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    data = plan.to_dict()
    assert data["schema_version"] == 1
    assert data["net"] == "GND"
    assert data["accepted_count"] > 0


def test_summarize():
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(spacing_mm=10.0, inset_mm=1.0),
    )
    summary = summarize([plan])
    assert summary["plan_count"] == 1
    assert summary["accepted_vias"] > 0


def test_zone_edge_rejection():
    """A candidate inside the zone but too close to the edge is rejected."""
    zones = [_zone(layer="F.Cu"), _zone(layer="B.Cu")]
    # Large clearance pushes the inset beyond the zone.
    plan = generate_via_stitching(
        zones, "GND", board=_board(),
        config=StitchConfig(
            spacing_mm=10.0, inset_mm=0.0, clearance_mm=30.0
        ),
    )
    assert plan.status == "INFEASIBLE"
    assert any(
        c.rejection_reason in {REASON_ZONE_EDGE, REASON_OUTSIDE_ZONE}
        for c in plan.rejected
    )
