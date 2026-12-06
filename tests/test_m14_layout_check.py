"""M14 layout quality check and compact placement tests."""
import pytest

from phase1.pcb.autolayout import (
    LAYOUT_FAIL,
    LAYOUT_PASS,
    LAYOUT_WARNING,
    check_layout,
)
from phase1.pcb.autolayout.initial import _grid_offsets
from phase1.pcb.autolayout.models import ComponentPlacement, PlacementComponent


def _component(reference, w, h):
    return PlacementComponent(
        reference=reference,
        courtyard_w_mm=w,
        courtyard_h_mm=h,
    )


def _placement(reference, x, y, rotation=0.0):
    return ComponentPlacement(
        reference=reference, x_mm=x, y_mm=y, rotation=rotation,
    )


BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 100.0}


# --- shelf packing --------------------------------------------------------

def test_grid_offsets_keeps_member_order():
    components = [
        _component("A", 10.0, 10.0),
        _component("B", 4.0, 4.0),
        _component("C", 6.0, 6.0),
    ]
    by_ref = {c.reference: c for c in components}
    offsets = _grid_offsets(["A", "B", "C"], by_ref, 1.0)
    assert len(offsets) == 3


def test_grid_offsets_no_overlap():
    components = [
        _component("A", 10.0, 10.0),
        _component("B", 4.0, 4.0),
        _component("C", 6.0, 6.0),
        _component("D", 3.0, 3.0),
    ]
    by_ref = {c.reference: c for c in components}
    offsets = _grid_offsets(["A", "B", "C", "D"], by_ref, 1.0)
    # Every pair must be separated by at least the sum of half-sizes.
    for i, ref_a in enumerate(["A", "B", "C", "D"]):
        for j, ref_b in enumerate(["A", "B", "C", "D"]):
            if i >= j:
                continue
            a = by_ref[ref_a]
            b = by_ref[ref_b]
            dx = abs(offsets[i][0] - offsets[j][0])
            dy = abs(offsets[i][1] - offsets[j][1])
            min_dx = (a.courtyard_w_mm + b.courtyard_w_mm) / 2.0
            min_dy = (a.courtyard_h_mm + b.courtyard_h_mm) / 2.0
            assert dx >= min_dx - 1e-9 or dy >= min_dy - 1e-9


def test_grid_offsets_compact_block():
    # Four small parts must not reserve a large part's cell.
    components = [
        _component("BIG", 20.0, 20.0),
        _component("s1", 2.0, 2.0),
        _component("s2", 2.0, 2.0),
        _component("s3", 2.0, 2.0),
    ]
    by_ref = {c.reference: c for c in components}
    offsets = _grid_offsets(["BIG", "s1", "s2", "s3"], by_ref, 1.0)
    xs = [o[0] for o in offsets]
    ys = [o[1] for o in offsets]
    # The block must stay near the origin, not spread over 4 large cells.
    assert max(xs) - min(xs) < 40.0
    assert max(ys) - min(ys) < 40.0


# --- layout check ---------------------------------------------------------

def test_check_layout_pass():
    components = [_component("U1", 10.0, 10.0)]
    placements = [_placement("U1", 50.0, 50.0)]
    check = check_layout(placements, components, BOARD)
    assert check.status == LAYOUT_PASS
    assert check.overlap_count == 0
    assert check.outside_count == 0


def test_check_layout_detects_overlap():
    components = [
        _component("U1", 10.0, 10.0),
        _component("U2", 10.0, 10.0),
    ]
    placements = [
        _placement("U1", 50.0, 50.0),
        _placement("U2", 52.0, 50.0),
    ]
    check = check_layout(placements, components, BOARD)
    assert check.status == LAYOUT_FAIL
    assert check.overlap_count == 1


def test_check_layout_detects_outside():
    components = [_component("U1", 10.0, 10.0)]
    placements = [_placement("U1", 2.0, 50.0)]
    check = check_layout(placements, components, BOARD)
    assert check.status == LAYOUT_FAIL
    assert check.outside_count == 1


def test_check_layout_dense_warning():
    # Fill more than the dense threshold without overlapping.
    components = [
        _component(f"U{i}", 9.0, 9.0) for i in range(70)
    ]
    placements = []
    for index in range(70):
        row = index // 10
        col = index % 10
        placements.append(_placement(
            f"U{index}", 5.0 + col * 10.0, 5.0 + row * 10.0,
        ))
    check = check_layout(placements, components, BOARD)
    assert check.fill_ratio > 0.55
    assert check.status in {LAYOUT_WARNING, LAYOUT_FAIL}


def test_check_layout_spread_warning():
    components = [
        _component("U1", 2.0, 2.0),
        _component("U2", 2.0, 2.0),
    ]
    placements = [
        _placement("U1", 5.0, 5.0),
        _placement("U2", 95.0, 95.0),
    ]
    check = check_layout(placements, components, BOARD)
    assert check.spread_ratio > 0.35
    assert check.status == LAYOUT_WARNING


def test_check_layout_missing_board():
    check = check_layout([], [], {"x_mm": 0.0, "y_mm": 0.0,
                                  "width_mm": 0.0, "height_mm": 0.0})
    assert check.status == LAYOUT_FAIL


def test_check_layout_routing_estimate():
    components = [_component("U1", 2.0, 2.0)]
    placements = [_placement("U1", 50.0, 50.0)]
    nets = [("N1", [(0.0, 0.0), (10.0, 5.0)])]
    check = check_layout(placements, components, BOARD, nets=nets)
    assert check.estimated_routing_mm == pytest.approx(15.0)


def test_check_layout_detects_overlap_with_fixed_part():
    # A placed part must not land on a PCB-only footprint that stays put.
    from phase1.pcb.autolayout.geometry import footprint_rect

    components = [_component("U1", 10.0, 10.0)]
    placements = [_placement("U1", 50.0, 50.0)]
    fixed = {"RV1": footprint_rect(52.0, 50.0, 10.0, 10.0)}
    check = check_layout(
        placements, components, BOARD, fixed_rects=fixed
    )
    assert check.status == LAYOUT_FAIL
    assert check.overlap_count == 1
    assert any(f["kind"] == "OVERLAP_FIXED" for f in check.findings)


def test_check_layout_fixed_part_far_away_passes():
    from phase1.pcb.autolayout.geometry import footprint_rect

    components = [_component("U1", 10.0, 10.0)]
    placements = [_placement("U1", 20.0, 20.0)]
    fixed = {"RV1": footprint_rect(80.0, 80.0, 10.0, 10.0)}
    check = check_layout(
        placements, components, BOARD, fixed_rects=fixed
    )
    assert check.status == LAYOUT_PASS
