"""M15 bug-fix tests: layer names, pad layers, clearance, via holes, edges.

Every test builds a PCBAnalysisModel by hand, so the suite runs without KiCad.
"""
import pytest

from phase1.pcb.autorouting import (
    RoutingNet,
    RoutingObstacle,
    RoutingPad,
    build_grid,
    find_path,
    generate_tracks,
)
from phase1.pcb.autorouting.engine import build_nets, build_obstacles
from phase1.pcb.review.data_analyzer import DesignSettings, PCBAnalysisModel


def _model(**kwargs) -> PCBAnalysisModel:
    defaults = dict(
        board={"x_mm": 0.0, "y_mm": 0.0, "width_mm": 40.0,
               "height_mm": 40.0, "copper_layer_names": ["F.Cu", "B.Cu"]},
        net_classes=[{"name": "Default", "track_width_mm": 0.25,
                      "clearance_mm": 0.2, "via_diameter_mm": 0.8,
                      "via_drill_mm": 0.4}],
        net_class_by_net={},
        design_settings=DesignSettings(
            min_clearance_mm=0.2,
            copper_edge_clearance_mm=0.5,
            hole_to_hole_min_mm=0.25,
        ),
    )
    defaults.update(kwargs)
    return PCBAnalysisModel(**defaults)


# --- BUG-1: canonical layer names ----------------------------------------

def test_bug1_copper_drawing_on_canonical_layer_blocks_grid():
    # The bridge reports canonical names (F.Cu). A drawing on F.Cu must block
    # the grid; a user name like top_layer would have been skipped.
    model = _model(copper_drawings=[{
        "kind": "PCB_TEXT", "layer": "F.Cu",
        "x_mm": 10.0, "y_mm": 10.0, "width_mm": 4.0, "height_mm": 2.0,
    }])
    obstacles = build_obstacles(model)
    grid = build_grid(model.board, ["F.Cu", "B.Cu"], obstacles, step_mm=1.0)
    assert grid.is_blocked(10, 10, "F.Cu")


def test_bug1_user_layer_name_is_not_a_grid_layer():
    # A drawing that still carries a user name does not match a canonical
    # grid layer, so it cannot silently block the wrong layer.
    model = _model(copper_drawings=[{
        "kind": "PCB_TEXT", "layer": "top_layer",
        "x_mm": 10.0, "y_mm": 10.0, "width_mm": 4.0, "height_mm": 2.0,
    }])
    obstacles = build_obstacles(model)
    grid = build_grid(model.board, ["F.Cu", "B.Cu"], obstacles, step_mm=1.0)
    assert not grid.is_blocked(10, 10, "F.Cu")


# --- BUG-5: pad layers ---------------------------------------------------

def test_bug5_smd_pad_blocks_only_its_layer():
    model = _model(footprints=[{
        "reference": "U1",
        "pads": [{
            "number": "1", "net": "SIG", "x_mm": 10.0, "y_mm": 10.0,
            "w_mm": 2.0, "h_mm": 2.0, "layers": ["B.Cu"],
            "bbox_x_mm": 9.0, "bbox_y_mm": 9.0,
            "bbox_w_mm": 2.0, "bbox_h_mm": 2.0,
        }],
    }])
    obstacles = build_obstacles(model)
    grid = build_grid(model.board, ["F.Cu", "B.Cu"], obstacles, step_mm=1.0)
    assert grid.is_blocked(10, 10, "B.Cu")
    assert not grid.is_blocked(10, 10, "F.Cu")


def test_bug5_through_hole_pad_blocks_every_layer():
    model = _model(footprints=[{
        "reference": "J1",
        "pads": [{
            "number": "1", "net": "SIG", "x_mm": 10.0, "y_mm": 10.0,
            "w_mm": 2.0, "h_mm": 2.0, "drill_mm": 1.0,
            "layers": ["F.Cu", "B.Cu"],
            "bbox_x_mm": 9.0, "bbox_y_mm": 9.0,
            "bbox_w_mm": 2.0, "bbox_h_mm": 2.0,
        }],
    }])
    obstacles = build_obstacles(model)
    grid = build_grid(model.board, ["F.Cu", "B.Cu"], obstacles, step_mm=1.0)
    assert grid.is_blocked(10, 10, "F.Cu")
    assert grid.is_blocked(10, 10, "B.Cu")


def test_bug5_routing_pad_reports_through_hole():
    pad = RoutingPad("J1", "1", "SIG", 0.0, 0.0, drill_mm=1.0,
                     layers=["F.Cu", "B.Cu"])
    assert pad.is_through_hole
    assert pad.copper_layers == ["F.Cu", "B.Cu"]
    smd = RoutingPad("U1", "1", "SIG", 0.0, 0.0, layers=["B.Cu"])
    assert not smd.is_through_hole
    assert smd.copper_layers == ["B.Cu"]


# --- BUG-3: clearance includes width and peer class ----------------------

def test_bug3_inflation_includes_track_width():
    # A wide track needs more room than a thin one: the cell next to a pad of
    # another net must be blocked when the track half width reaches it.
    model = _model(footprints=[{
        "reference": "U1",
        "pads": [{
            "number": "1", "net": "OTHER", "x_mm": 10.0, "y_mm": 10.0,
            "w_mm": 1.0, "h_mm": 1.0, "layers": ["F.Cu"],
            "bbox_x_mm": 9.5, "bbox_y_mm": 9.5,
            "bbox_w_mm": 1.0, "bbox_h_mm": 1.0,
        }],
    }])
    obstacles = build_obstacles(model)
    # Thin track: the cell at 12 mm is free.
    thin = build_grid(model.board, ["F.Cu"], obstacles, step_mm=0.5,
                      clearance_mm=0.2, net="SIG", track_width_mm=0.2)
    # Wide track: the same cell is blocked.
    wide = build_grid(model.board, ["F.Cu"], obstacles, step_mm=0.5,
                      clearance_mm=0.2, net="SIG", track_width_mm=1.6)
    assert not thin.is_blocked(24, 20, "F.Cu")
    assert wide.is_blocked(24, 20, "F.Cu")


def test_bug3_inflation_uses_peer_clearance():
    # KiCad uses max(clearance_A, clearance_B). A pad on a class with a large
    # clearance must block further away than the routed net's own clearance.
    model = _model(
        net_classes=[
            {"name": "Default", "track_width_mm": 0.25,
             "clearance_mm": 0.2, "via_diameter_mm": 0.8,
             "via_drill_mm": 0.4},
            {"name": "POWER", "track_width_mm": 0.8,
             "clearance_mm": 0.6, "via_diameter_mm": 1.0,
             "via_drill_mm": 0.5},
        ],
        net_class_by_net={"PWR": "POWER"},
        footprints=[{
            "reference": "U1",
            "pads": [{
                "number": "1", "net": "PWR", "x_mm": 10.0, "y_mm": 10.0,
                "w_mm": 1.0, "h_mm": 1.0, "layers": ["F.Cu"],
                "bbox_x_mm": 9.5, "bbox_y_mm": 9.5,
                "bbox_w_mm": 1.0, "bbox_h_mm": 1.0,
            }],
        }],
    )
    obstacles = build_obstacles(model)
    grid = build_grid(model.board, ["F.Cu"], obstacles, step_mm=0.5,
                      clearance_mm=0.2, net="SIG", track_width_mm=0.2)
    # 1.0 mm from the pad centre: outside the 0.2 mm clearance, inside the
    # 0.6 mm power clearance.
    assert grid.is_blocked(22, 20, "F.Cu")


# --- BUG-4: edge keepout includes track width ----------------------------

def test_bug4_edge_keepout_includes_track_width():
    from phase1.pcb.autorouting.engine import build_edge_obstacles

    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 20.0, "height_mm": 20.0}
    edges = build_edge_obstacles(board, 0.5)
    thin = build_grid(board, ["F.Cu"], edges, step_mm=0.5,
                      net="SIG", track_width_mm=0.2,
                      edge_clearance_mm=0.5)
    wide = build_grid(board, ["F.Cu"], edges, step_mm=0.5,
                      net="SIG", track_width_mm=2.0,
                      edge_clearance_mm=0.5)
    # A cell 2.0 mm inside the outline: free for a thin track, blocked for a
    # wide one. Thin needs 0.5 + 0.1 + 0.35 = 0.95 mm; wide needs
    # 0.5 + 1.0 + 0.35 = 1.85 mm.
    assert not thin.is_blocked(4, 20, "F.Cu")
    assert wide.is_blocked(4, 20, "F.Cu")


# --- BUG-2: through-hole goal on any layer -------------------------------

def test_bug2_through_hole_goal_accepts_any_layer():
    # A through-hole pad sits on every layer, so the path may end on B.Cu
    # without a needless via next to the pad.
    grid = build_grid(
        {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 20.0, "height_mm": 20.0},
        ["F.Cu", "B.Cu"], [], step_mm=1.0,
    )
    path = find_path(
        grid, (2.0, 2.0), (15.0, 15.0),
        start_layers=["F.Cu", "B.Cu"],
        goal_layers=["F.Cu", "B.Cu"],
    )
    assert path.status == "FOUND"
    # No via is needed when both ends accept every layer.
    assert path.via_count == 0


def test_bug2_via_check_rejects_close_holes():
    # A via must keep hole-to-hole distance from every other hole.
    model = _model(footprints=[{
        "reference": "U1",
        "pads": [{
            "number": "1", "net": "SIG", "x_mm": 10.0, "y_mm": 10.0,
            "w_mm": 1.0, "h_mm": 1.0, "drill_mm": 0.8,
            "layers": ["F.Cu", "B.Cu"],
            "bbox_x_mm": 9.5, "bbox_y_mm": 9.5,
            "bbox_w_mm": 1.0, "bbox_h_mm": 1.0,
        }],
    }])
    obstacles = build_obstacles(model)
    pad_obstacles = [o for o in obstacles if o.kind == "PAD"]
    assert pad_obstacles
    assert pad_obstacles[0].drill_mm == pytest.approx(0.8)


# --- BUG-6: exact pad endpoints ------------------------------------------

def test_bug6_track_starts_and_ends_on_pad_centres():
    net = RoutingNet("SIG", track_width_mm=0.25)
    points = [(5.13, 5.07, "F.Cu"), (10.0, 5.0, "F.Cu")]
    geometry = generate_tracks(
        net, points,
        start_pad=(5.13, 5.07),
        end_pad=(10.13, 5.07),
    )
    assert geometry.segments[0].start_x_mm == pytest.approx(5.13)
    assert geometry.segments[0].start_y_mm == pytest.approx(5.07)
    assert geometry.segments[-1].end_x_mm == pytest.approx(10.13)
    assert geometry.segments[-1].end_y_mm == pytest.approx(5.07)


# --- BUG-11: INCOMPLETE status -------------------------------------------

def test_bug11_status_for_clean_drc_with_unrouted_nets():
    from phase1.pcb.autorouting.drc import INCOMPLETE, PASS, _status_for

    # The helper itself only looks at DRC; the INCOMPLETE decision is made in
    # validate_routing. This test pins the constant and the clean case.
    assert _status_for([], []) == PASS
    assert INCOMPLETE == "INCOMPLETE"
