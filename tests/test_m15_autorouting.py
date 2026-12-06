"""M15 auto-routing tests: models, connectivity, constraints, priority, grid,
pathfinding, track generation, DRC, engine."""
import shutil
import tempfile
from pathlib import Path

import pytest

from phase1.pcb.autorouting import (
    FAIL,
    NOT_VERIFIED,
    OB_PAD,
    PASS,
    ROUTED,
    UNROUTED,
    ConnectivityReport,
    ConstraintSet,
    PathResult,
    PriorityScore,
    RoutingCandidate,
    RoutingConstraint,
    RoutingGrid,
    RoutingNet,
    RoutingObstacle,
    RoutingPad,
    RoutingResult,
    RoutingSegment,
    RoutingVia,
    TrackGeometry,
    analyze_connectivity,
    build_constraints,
    build_grid,
    compute_priority,
    find_path,
    generate_tracks,
    point_blocked,
    rank_nets,
)

ROOT = Path(__file__).resolve().parents[1]
DEMOS = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMO_PCB = DEMOS / "interf_u" / "interf_u.kicad_pcb"

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file() or not DEMO_PCB.is_file(),
    reason="KiCad CLI or demo PCB not available",
)


# --- models ---------------------------------------------------------------

def test_routing_pad_center():
    pad = RoutingPad("U1", "1", "SIG", 10.0, 20.0)
    assert pad.center == (10.0, 20.0)


def test_routing_net_pad_count():
    net = RoutingNet("SIG", pads=[
        RoutingPad("U1", "1", "SIG", 0.0, 0.0),
        RoutingPad("U2", "1", "SIG", 10.0, 0.0),
    ])
    assert net.pad_count == 2


def test_routing_segment_length():
    segment = RoutingSegment("SIG", "F.Cu", 0.0, 0.0, 3.0, 4.0)
    assert segment.length_mm == pytest.approx(5.0)


def test_routing_result_completion():
    result = RoutingResult(
        routed_nets=["A", "B"], unrouted_nets=["C"],
    )
    assert result.completion_pct == pytest.approx(66.67, abs=0.01)


def test_routing_result_all_routed():
    result = RoutingResult(routed_nets=["A", "B"], unrouted_nets=[])
    assert result.completion_pct == 100.0


def test_routing_obstacle_contains():
    obstacle = RoutingObstacle(OB_PAD, 0.0, 0.0, 10.0, 10.0)
    assert obstacle.contains_point(5.0, 5.0)
    assert not obstacle.contains_point(15.0, 5.0)


def test_routing_obstacle_expanded():
    obstacle = RoutingObstacle(OB_PAD, 10.0, 10.0, 5.0, 5.0)
    expanded = obstacle.expanded(1.0)
    assert expanded.x_mm == 9.0
    assert expanded.width_mm == 7.0


# --- connectivity ---------------------------------------------------------

def test_connectivity_detects_unconnected():
    net = RoutingNet("SIG", pads=[
        RoutingPad("U1", "1", "SIG", 0.0, 0.0),
        RoutingPad("U2", "1", "SIG", 10.0, 0.0),
    ])
    report = analyze_connectivity([net])
    assert report.unconnected
    assert report.needs_routing == ["SIG"]


def test_connectivity_routed_net_skipped():
    net = RoutingNet("SIG", pads=[
        RoutingPad("U1", "1", "SIG", 0.0, 0.0),
        RoutingPad("U2", "1", "SIG", 10.0, 0.0),
    ])
    track = RoutingSegment("SIG", "F.Cu", 0.0, 0.0, 10.0, 0.0)
    report = analyze_connectivity([net], existing_tracks=[track])
    assert not report.unconnected


def test_connectivity_zone_counts_as_routed():
    net = RoutingNet("GND", pads=[
        RoutingPad("U1", "1", "GND", 0.0, 0.0),
        RoutingPad("U2", "1", "GND", 10.0, 0.0),
    ])
    report = analyze_connectivity([net], zone_nets={"GND"})
    assert not report.unconnected


def test_connectivity_single_pad_skipped():
    net = RoutingNet("SIG", pads=[RoutingPad("U1", "1", "SIG", 0.0, 0.0)])
    report = analyze_connectivity([net])
    assert not report.unconnected


# --- constraints ----------------------------------------------------------

def test_build_constraints_from_nets():
    net = RoutingNet("SIG", track_width_mm=0.3, clearance_mm=0.2)
    constraint_set = build_constraints([net])
    kinds = {c.kind for c in constraint_set.constraints}
    assert "TRACK_WIDTH" in kinds
    assert "CLEARANCE" in kinds


def test_point_blocked_by_pad():
    obstacle = RoutingObstacle(OB_PAD, 0.0, 0.0, 10.0, 10.0, net="OTHER")
    assert point_blocked(5.0, 5.0, "F.Cu", [obstacle], "SIG", 0.2)


def test_point_not_blocked_by_own_net():
    obstacle = RoutingObstacle(OB_PAD, 0.0, 0.0, 10.0, 10.0, net="SIG")
    assert not point_blocked(5.0, 5.0, "F.Cu", [obstacle], "SIG", 0.2)


def test_point_blocked_by_keepout():
    obstacle = RoutingObstacle("COPPER_KEEPOUT", 0.0, 0.0, 10.0, 10.0)
    assert point_blocked(5.0, 5.0, "F.Cu", [obstacle], "SIG", 0.2)


# --- priority -------------------------------------------------------------

def test_priority_differential_highest():
    diff = RoutingNet("D+", classification="DIFFERENTIAL_PAIR", pads=[
        RoutingPad("U1", "1", "D+", 0.0, 0.0),
    ])
    digital = RoutingNet("GPIO", classification="GENERAL_DIGITAL", pads=[
        RoutingPad("U1", "1", "GPIO", 0.0, 0.0),
    ])
    assert compute_priority(diff).score > compute_priority(digital).score


def test_priority_breakdown_present():
    net = RoutingNet("SIG", pads=[RoutingPad("U1", "1", "SIG", 0.0, 0.0)])
    score = compute_priority(net)
    assert "class_base" in score.breakdown
    assert "pad_bonus" in score.breakdown


def test_rank_nets_order():
    diff = RoutingNet("D+", classification="DIFFERENTIAL_PAIR", pads=[
        RoutingPad("U1", "1", "D+", 0.0, 0.0),
    ])
    digital = RoutingNet("GPIO", classification="GENERAL_DIGITAL", pads=[
        RoutingPad("U1", "1", "GPIO", 0.0, 0.0),
    ])
    ranked = rank_nets([digital, diff])
    assert ranked[0].name == "D+"


# --- grid -----------------------------------------------------------------

def test_grid_cell_conversion():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    assert grid.to_cell(5.0, 5.0) == (5, 5)
    assert grid.to_point(5, 5) == (5.0, 5.0)


def test_grid_bounds():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    assert grid.in_bounds(0, 0)
    assert grid.in_bounds(10, 10)
    assert not grid.in_bounds(11, 5)


def test_grid_mark_blocked():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    grid.mark_blocked(5, 5, "F.Cu")
    assert grid.is_blocked(5, 5, "F.Cu")
    assert not grid.is_blocked(5, 5, "B.Cu")


def test_build_grid_marks_obstacles():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0}
    obstacle = RoutingObstacle(OB_PAD, 4.0, 4.0, 2.0, 2.0, net="OTHER")
    grid = build_grid(board, ["F.Cu"], [obstacle], step_mm=1.0)
    assert grid.is_blocked(5, 5, "F.Cu")


def test_build_grid_skips_own_net():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0}
    obstacle = RoutingObstacle(OB_PAD, 4.0, 4.0, 2.0, 2.0, net="SIG")
    grid = build_grid(board, ["F.Cu"], [obstacle], step_mm=1.0, net="SIG")
    assert not grid.is_blocked(5, 5, "F.Cu")


def test_build_grid_blocks_cell_overlapping_obstacle():
    # A small pad between two cell centres must still block both cells.
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0}
    obstacle = RoutingObstacle(OB_PAD, 4.9, 4.9, 0.2, 0.2, net="OTHER")
    grid = build_grid(board, ["F.Cu"], [obstacle], step_mm=1.0)
    assert grid.is_blocked(5, 5, "F.Cu")


def test_build_grid_layerless_obstacle_blocks_all_layers():
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0}
    obstacle = RoutingObstacle(OB_PAD, 4.0, 4.0, 2.0, 2.0, net="OTHER")
    grid = build_grid(board, ["F.Cu", "B.Cu"], [obstacle], step_mm=1.0)
    assert grid.is_blocked(5, 5, "F.Cu")
    assert grid.is_blocked(5, 5, "B.Cu")


def test_build_edge_obstacles_ring():
    from phase1.pcb.autorouting import build_edge_obstacles

    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0}
    obstacles = build_edge_obstacles(board, 0.5)
    assert len(obstacles) == 4
    assert all(o.kind == "BOARD_EDGE" for o in obstacles)


def test_build_edge_obstacles_blocks_outside_grid_area():
    # With grid bounds larger than the board, everything outside the outline
    # must be blocked, not only the thin edge ring.
    from phase1.pcb.autorouting import build_edge_obstacles

    board = {"x_mm": 10.0, "y_mm": 10.0, "width_mm": 10.0, "height_mm": 10.0}
    grid_bounds = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 30.0,
                   "height_mm": 30.0}
    obstacles = build_edge_obstacles(board, 0.5, grid_bounds=grid_bounds)
    assert len(obstacles) == 8
    # A point far outside the board but inside the grid area is covered.
    far = [o for o in obstacles if o.contains_point(2.0, 2.0)]
    assert far


def test_routing_board_bounds_covers_pads():
    from phase1.pcb.autorouting.engine import _routing_board_bounds

    board = {"x_mm": 10.0, "y_mm": 10.0, "width_mm": 10.0, "height_mm": 10.0}
    net = RoutingNet("SIG", pads=[
        RoutingPad("U1", "1", "SIG", 5.0, 15.0, width_mm=1.0, height_mm=1.0),
    ])
    bounds = _routing_board_bounds(board, [net])
    assert bounds["x_mm"] == pytest.approx(4.5)
    assert bounds["width_mm"] == pytest.approx(15.5)


# --- pathfinding ----------------------------------------------------------

def test_find_path_straight():
    grid = RoutingGrid(0.0, 0.0, 20.0, 20.0, step_mm=1.0)
    path = find_path(grid, (0.0, 0.0), (10.0, 0.0))
    assert path.status == "FOUND"
    assert path.points[0][:2] == (0.0, 0.0)
    assert path.points[-1][:2] == (10.0, 0.0)


def test_find_path_around_obstacle():
    grid = RoutingGrid(0.0, 0.0, 20.0, 20.0, step_mm=1.0)
    # Wall of blocked cells with a gap.
    for row in range(0, 15):
        if row == 10:
            continue
        grid.mark_blocked(10, row, "F.Cu")
    path = find_path(grid, (0.0, 0.0), (20.0, 0.0))
    assert path.status == "FOUND"


def test_find_path_no_route():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    # Complete wall on every layer.
    for row in range(0, 11):
        grid.mark_blocked(5, row, "F.Cu")
        grid.mark_blocked(5, row, "B.Cu")
    path = find_path(grid, (0.0, 0.0), (10.0, 0.0))
    assert path.status == "FAILED"


def test_find_path_does_not_cut_diagonal_corner():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    # Two blocked cells forming a corner; a diagonal move between them would
    # pass through the corner point.
    grid.mark_blocked(5, 4, "F.Cu")
    grid.mark_blocked(4, 5, "F.Cu")
    path = find_path(grid, (4.0, 4.0), (5.0, 5.0))
    # The direct diagonal is forbidden, so the path must go around.
    assert path.status == "FOUND"
    points = [(round(x), round(y)) for x, y, _ in path.points]
    assert (5, 5) in points
    # It must not step from (4,4) straight to (5,5).
    assert points[:2] != [(4, 4), (5, 5)]


def test_find_path_uses_via():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    # Block F.Cu completely, leave B.Cu open.
    for row in range(0, 11):
        grid.mark_blocked(5, row, "F.Cu")
    path = find_path(grid, (0.0, 0.0), (10.0, 0.0))
    assert path.status == "FOUND"
    assert path.via_count >= 2


# --- track generation -----------------------------------------------------

def test_generate_tracks_straight():
    net = RoutingNet("SIG", track_width_mm=0.25)
    points = [(0.0, 0.0, "F.Cu"), (10.0, 0.0, "F.Cu")]
    geometry = generate_tracks(net, points)
    assert geometry.status == "GENERATED"
    assert len(geometry.segments) == 1
    assert geometry.segments[0].width_mm == 0.25


def test_generate_tracks_keeps_endpoint():
    # A non-45-degree leg must still end exactly on the target pad.
    net = RoutingNet("SIG")
    points = [(0.0, 0.0, "F.Cu"), (10.0, 3.0, "F.Cu")]
    geometry = generate_tracks(net, points)
    assert geometry.segments[-1].end_x_mm == pytest.approx(10.0)
    assert geometry.segments[-1].end_y_mm == pytest.approx(3.0)
    # The last leg is 45 degrees.
    last = geometry.segments[-1]
    assert abs(abs(last.end_x_mm - last.start_x_mm)
               - abs(last.end_y_mm - last.start_y_mm)) < 1e-9


def test_generate_tracks_never_zero_length():
    # A path with a repeated point must not produce a zero-length track.
    net = RoutingNet("SIG")
    points = [
        (5.0, 5.0, "F.Cu"),
        (5.0, 5.0, "F.Cu"),
        (10.0, 5.0, "F.Cu"),
    ]
    geometry = generate_tracks(net, points)
    for segment in geometry.segments:
        length = abs(segment.end_x_mm - segment.start_x_mm) + \
            abs(segment.end_y_mm - segment.start_y_mm)
        assert length > 1e-9


def test_generate_tracks_elbow_not_on_start():
    # A tiny offset must not create an elbow that lands on the start point.
    net = RoutingNet("SIG")
    points = [(0.0, 0.0, "F.Cu"), (0.0, 5.0, "F.Cu")]
    geometry = generate_tracks(net, points)
    for segment in geometry.segments:
        length = abs(segment.end_x_mm - segment.start_x_mm) + \
            abs(segment.end_y_mm - segment.start_y_mm)
        assert length > 1e-9


# --- net class ------------------------------------------------------------

def test_build_nets_uses_net_class():
    # A power net must be routed with its own class width, not the default.
    from phase1.pcb.autorouting.engine import build_nets
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    model = PCBAnalysisModel(
        net_classes=[
            {"name": "Default", "track_width_mm": 0.2,
             "clearance_mm": 0.2, "via_diameter_mm": 0.6,
             "via_drill_mm": 0.3},
            {"name": "POWER", "track_width_mm": 0.8,
             "clearance_mm": 0.28, "via_diameter_mm": 1.0,
             "via_drill_mm": 0.5},
        ],
        net_class_by_net={"VCC": "POWER", "SIG": "Default"},
        footprints=[{
            "reference": "U1",
            "pads": [
                {"number": "1", "net": "VCC", "x_mm": 0.0, "y_mm": 0.0},
                {"number": "2", "net": "VCC", "x_mm": 10.0, "y_mm": 0.0},
                {"number": "3", "net": "SIG", "x_mm": 0.0, "y_mm": 5.0},
                {"number": "4", "net": "SIG", "x_mm": 10.0, "y_mm": 5.0},
            ],
        }],
    )
    nets = {n.name: n for n in build_nets(model)}
    assert nets["VCC"].net_class == "POWER"
    assert nets["VCC"].track_width_mm == pytest.approx(0.8)
    assert nets["VCC"].clearance_mm == pytest.approx(0.28)
    assert nets["SIG"].net_class == "Default"
    assert nets["SIG"].track_width_mm == pytest.approx(0.2)


def test_build_nets_falls_back_to_default_class():
    from phase1.pcb.autorouting.engine import build_nets
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    model = PCBAnalysisModel(
        net_classes=[{"name": "Default", "track_width_mm": 0.25,
                      "clearance_mm": 0.2, "via_diameter_mm": 0.8,
                      "via_drill_mm": 0.4}],
        net_class_by_net={},
        footprints=[{
            "reference": "U1",
            "pads": [
                {"number": "1", "net": "SIG", "x_mm": 0.0, "y_mm": 0.0},
                {"number": "2", "net": "SIG", "x_mm": 10.0, "y_mm": 0.0},
            ],
        }],
    )
    nets = {n.name: n for n in build_nets(model)}
    assert nets["SIG"].net_class == "Default"
    assert nets["SIG"].track_width_mm == pytest.approx(0.25)


# --- via placement --------------------------------------------------------

def test_find_path_via_allowed_blocks_layer_change():
    # When no via position is allowed, a path that needs a layer change fails.
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    for row in range(0, 11):
        grid.mark_blocked(5, row, "F.Cu")
    path = find_path(
        grid, (0.0, 0.0), (10.0, 0.0),
        via_allowed=lambda x, y: False,
    )
    assert path.status == "FAILED"


def test_find_path_via_allowed_permits_layer_change():
    grid = RoutingGrid(0.0, 0.0, 10.0, 10.0, step_mm=1.0)
    for row in range(0, 11):
        grid.mark_blocked(5, row, "F.Cu")
    path = find_path(
        grid, (0.0, 0.0), (10.0, 0.0),
        via_allowed=lambda x, y: True,
    )
    assert path.status == "FOUND"
    assert path.via_count >= 2


def test_generate_tracks_dedupes_vias():
    # Two layer changes at the same point must not drill two holes in one
    # place.
    net = RoutingNet("SIG", via_diameter_mm=0.8, via_drill_mm=0.4)
    points = [
        (5.0, 5.0, "F.Cu"),
        (5.0, 5.0, "B.Cu"),
        (5.0, 5.0, "F.Cu"),
        (10.0, 5.0, "F.Cu"),
    ]
    geometry = generate_tracks(net, points)
    positions = [(v.x_mm, v.y_mm) for v in geometry.vias]
    assert len(positions) == len(set(positions))


# --- time limit -----------------------------------------------------------

def test_time_limit_marks_untried_nets_unrouted():
    # When the time limit stops the first pass, nets that were never tried
    # must be reported unrouted, not missing from the totals.
    from phase1.pcb.autorouting.engine import route_nets
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    pads = []
    for index in range(6):
        pads.append({
            "number": str(index + 1), "net": f"N{index}",
            "x_mm": float(index * 10), "y_mm": 0.0,
            "w_mm": 1.0, "h_mm": 1.0,
        })
        pads.append({
            "number": str(index + 11), "net": f"N{index}",
            "x_mm": float(index * 10), "y_mm": 20.0,
            "w_mm": 1.0, "h_mm": 1.0,
        })
    model = PCBAnalysisModel(
        board={"x_mm": 0.0, "y_mm": 0.0, "width_mm": 60.0,
               "height_mm": 30.0},
        net_classes=[{"name": "Default", "track_width_mm": 0.25,
                      "clearance_mm": 0.2, "via_diameter_mm": 0.8,
                      "via_drill_mm": 0.4}],
        footprints=[{"reference": "U1", "pads": pads}],
    )
    run = route_nets(model, step_mm=1.0, time_limit_s=-1.0)
    result = run.result
    total = len(result.routed_nets) + len(result.unrouted_nets)
    assert total == 6
    assert result.status == "TIME_LIMIT"


# --- spanning tree --------------------------------------------------------

def test_route_nets_connects_multi_pad_net():
    # A net with several pads is connected as a spanning tree, so every pad
    # ends up on the routed copper.
    from phase1.pcb.autorouting.engine import route_nets
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    pads = [
        {"number": "1", "net": "N1", "x_mm": 5.0, "y_mm": 5.0,
         "w_mm": 1.0, "h_mm": 1.0},
        {"number": "2", "net": "N1", "x_mm": 15.0, "y_mm": 5.0,
         "w_mm": 1.0, "h_mm": 1.0},
        {"number": "3", "net": "N1", "x_mm": 15.0, "y_mm": 15.0,
         "w_mm": 1.0, "h_mm": 1.0},
        {"number": "4", "net": "N1", "x_mm": 5.0, "y_mm": 15.0,
         "w_mm": 1.0, "h_mm": 1.0},
    ]
    model = PCBAnalysisModel(
        board={"x_mm": 0.0, "y_mm": 0.0, "width_mm": 20.0,
               "height_mm": 20.0},
        net_classes=[{"name": "Default", "track_width_mm": 0.25,
                      "clearance_mm": 0.2, "via_diameter_mm": 0.8,
                      "via_drill_mm": 0.4}],
        footprints=[{"reference": "U1", "pads": pads}],
    )
    run = route_nets(model, step_mm=1.0, time_limit_s=30.0)
    result = run.result
    assert "N1" in result.routed_nets
    candidate = next(c for c in result.candidates if c.net == "N1")
    # Four pads need three connections.
    assert len(candidate.segments) >= 3


# --- copper drawings ------------------------------------------------------

def test_build_obstacles_includes_copper_drawings():
    from phase1.pcb.autorouting.engine import build_obstacles
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    model = PCBAnalysisModel(
        copper_drawings=[{
            "kind": "PCB_TEXT", "layer": "F.Cu",
            "x_mm": 10.0, "y_mm": 10.0,
            "width_mm": 5.0, "height_mm": 2.0,
        }],
    )
    obstacles = build_obstacles(model)
    drawings = [o for o in obstacles if o.kind == "COPPER_DRAWING"]
    assert len(drawings) == 1
    assert drawings[0].layer == "F.Cu"
    assert drawings[0].width_mm == pytest.approx(5.0)


def test_build_grid_blocks_copper_drawing():
    from phase1.pcb.autorouting.engine import build_obstacles
    from phase1.pcb.review.data_analyzer import PCBAnalysisModel

    model = PCBAnalysisModel(
        copper_drawings=[{
            "kind": "PCB_TEXT", "layer": "F.Cu",
            "x_mm": 4.0, "y_mm": 4.0,
            "width_mm": 2.0, "height_mm": 2.0,
        }],
    )
    obstacles = build_obstacles(model)
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0,
             "height_mm": 10.0}
    grid = build_grid(board, ["F.Cu"], obstacles, step_mm=1.0)
    assert grid.is_blocked(5, 5, "F.Cu")


def test_generate_tracks_with_via():
    net = RoutingNet("SIG", via_diameter_mm=0.8, via_drill_mm=0.4)
    points = [
        (0.0, 0.0, "F.Cu"),
        (5.0, 0.0, "F.Cu"),
        (5.0, 0.0, "B.Cu"),
        (10.0, 0.0, "B.Cu"),
    ]
    geometry = generate_tracks(net, points)
    assert len(geometry.vias) == 1
    assert geometry.vias[0].from_layer == "F.Cu"
    assert geometry.vias[0].to_layer == "B.Cu"


def test_generate_tracks_never_reduces_width():
    net = RoutingNet("PWR", track_width_mm=0.5)
    points = [(0.0, 0.0, "F.Cu"), (10.0, 0.0, "F.Cu")]
    geometry = generate_tracks(net, points)
    assert all(s.width_mm == 0.5 for s in geometry.segments)


def test_generate_tracks_simplifies_collinear():
    net = RoutingNet("SIG")
    points = [
        (0.0, 0.0, "F.Cu"), (2.0, 0.0, "F.Cu"),
        (4.0, 0.0, "F.Cu"), (6.0, 0.0, "F.Cu"),
    ]
    geometry = generate_tracks(net, points)
    assert len(geometry.segments) == 1


def test_generate_tracks_empty_path():
    net = RoutingNet("SIG")
    geometry = generate_tracks(net, [])
    assert geometry.status == "FAILED"


# --- DRC ------------------------------------------------------------------

@needs_kicad
def test_validate_routing_runs_drc():
    from phase1.pcb.autorouting import validate_routing

    validation = validate_routing(DEMO_PCB, str(KICAD_CLI))
    assert validation.status in {PASS, FAIL, "WARNING", NOT_VERIFIED}


# --- engine ---------------------------------------------------------------

@needs_kicad
def test_build_nets_from_real_pcb():
    from phase1.pcb.autorouting import build_nets
    from phase1.pcb.review import analyze_pcb

    model = analyze_pcb(DEMO_PCB)
    nets = build_nets(model)
    assert nets
    # Unconnected marker nets are excluded.
    assert all(not n.name.startswith("unconnected-(") for n in nets)


@needs_kicad
def test_route_nets_on_routed_board():
    from phase1.pcb.autorouting import route_nets
    from phase1.pcb.review import analyze_pcb

    model = analyze_pcb(DEMO_PCB)
    run = route_nets(model, step_mm=1.0, max_nets=2, time_limit_s=30.0)
    # The demo board is already fully routed.
    assert run.connectivity is not None
    assert run.result.status in {"COMPLETED", "TIME_LIMIT"}


@needs_kicad
def test_routing_never_modifies_source():
    from phase1.pcb.autorouting import run_routing

    before = DEMO_PCB.stat().st_mtime_ns
    tmp = Path(tempfile.mkdtemp(prefix="m15_test_"))
    try:
        run_routing(
            DEMO_PCB,
            output_pcb=tmp / "routed.kicad_pcb",
            kicad_cli=str(KICAD_CLI),
            step_mm=1.0,
            max_nets=1,
            time_limit_s=30.0,
            validate=False,
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert DEMO_PCB.stat().st_mtime_ns == before


@needs_kicad
def test_validate_routing_baseline_ignores_existing_violations():
    from phase1.pcb.autorouting import run_routing

    tmp = Path(tempfile.mkdtemp(prefix="m15_baseline_"))
    try:
        run = run_routing(
            DEMO_PCB,
            output_pcb=tmp / "routed.kicad_pcb",
            kicad_cli=str(KICAD_CLI),
            step_mm=1.0,
            max_nets=1,
            time_limit_s=30.0,
            validate=True,
        )
        validation = run.validation
        assert validation is not None
        # The demo board has pre-existing DRC errors; the routed board must not
        # add new ones. The baseline count is reported separately.
        assert validation.baseline_violation_count > 0
        assert validation.new_violation_count == 0
        assert validation.status == PASS
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_validate_routing_status_for():
    from phase1.pcb.autorouting.drc import _status_for
    from phase1.pcb.review.drc import DRCViolation

    error = DRCViolation(type="x", severity="error", description="e")
    warning = DRCViolation(type="y", severity="warning", description="w")
    assert _status_for([], []) == PASS
    assert _status_for([warning], []) == "WARNING"
    assert _status_for([error], []) == FAIL
    assert _status_for([], [error]) == FAIL


def test_validate_routing_signature_stable():
    from phase1.pcb.autorouting.drc import _signature
    from phase1.pcb.review.drc import DRCItem, DRCViolation

    # DRC item pairing is not deterministic; the signature uses type+severity
    # and is only a fallback when a violation has no item UUIDs.
    a = DRCViolation(type="t", severity="error", description="d", items=[
        DRCItem(description="pad", uuid="u1"),
        DRCItem(description="track", uuid="u2"),
    ])
    b = DRCViolation(type="t", severity="error", description="d", items=[
        DRCItem(description="track", uuid="u2"),
        DRCItem(description="pad", uuid="u1"),
    ])
    c = DRCViolation(type="t", severity="error", description="other", items=[])
    assert _signature(a) == _signature(b) == _signature(c)
    assert _signature(a) != _signature(
        DRCViolation(type="u", severity="error", description="d")
    )


def test_validate_routing_uuid_match_marks_preexisting():
    # A violation whose items all exist on the baseline board is pre-existing,
    # even when DRC pairs the items differently between runs.
    from phase1.pcb.autorouting.drc import _item_uuids
    from phase1.pcb.review.drc import DRCItem, DRCViolation

    baseline = DRCViolation(type="shorting_items", severity="error",
                            description="d", items=[
        DRCItem(description="pad MP", uuid="pad-1"),
        DRCItem(description="track A", uuid="track-1"),
    ])
    # Same pad, different pairing of a track that is also on the baseline.
    routed = DRCViolation(type="shorting_items", severity="error",
                          description="d", items=[
        DRCItem(description="pad MP", uuid="pad-1"),
        DRCItem(description="track B", uuid="track-1"),
    ])
    assert _item_uuids(routed) <= _item_uuids(baseline)
    # A track that is not on the baseline board makes the violation new.
    new = DRCViolation(type="shorting_items", severity="error",
                       description="d", items=[
        DRCItem(description="pad MP", uuid="pad-1"),
        DRCItem(description="track C", uuid="track-2"),
    ])
    assert not _item_uuids(new) <= _item_uuids(baseline)


# --- GUI panel ------------------------------------------------------------

def test_routing_workspace_loads_result(qtbot):
    from phase1.gui.panels.routing import RoutingWorkspace
    from phase1.pcb.autorouting import RoutingRunResult

    run = RoutingRunResult(status="COMPLETED")
    run.result = RoutingResult(
        routed_nets=["A"], unrouted_nets=["B"],
        candidates=[
            RoutingCandidate(net="A", status=ROUTED),
            RoutingCandidate(net="B", status=UNROUTED, reason="no path"),
        ],
    )
    panel = RoutingWorkspace()
    qtbot.addWidget(panel)
    panel.load(run)
    assert "Routed: 1" in panel.summary.text()
    assert panel.candidates.rowCount() == 2
    assert panel.failures.rowCount() == 1
    assert "DRC not run" in panel.validation.toPlainText()
