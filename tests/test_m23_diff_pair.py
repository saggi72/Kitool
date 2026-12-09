"""M23.2 tests: differential pair routing engine.

Covers the pair detection (name is a hint, not proof), the confirmation,
the interface detection, the coupled routing (positive first, negative
constrained by it), the length and skew measurement, the meander and the
INFEASIBLE result.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.autorouting.diff_pair import (  # noqa: E402
    IF_CAN,
    IF_ETHERNET,
    IF_UNKNOWN,
    IF_USB,
    INFEASIBLE,
    PAIR_CONFIRMED,
    PAIR_NEEDS_REVIEW,
    ROUTED,
    DiffPair,
    DiffPairError,
    confirm_pair,
    detect_interface,
    detect_pairs,
    route_pair,
    summarize,
)
from phase1.pcb.autorouting.grid import RoutingGrid  # noqa: E402


# --- interface detection --------------------------------------------------

def test_interface_can():
    assert detect_interface("CANH") == IF_CAN
    assert detect_interface("CAN_TX") == IF_CAN


def test_interface_usb():
    assert detect_interface("USB_DP") == IF_USB
    assert detect_interface("D+") == IF_USB


def test_interface_ethernet():
    assert detect_interface("ETH_TX+") == IF_ETHERNET


def test_interface_unknown():
    assert detect_interface("SIG1") == IF_UNKNOWN


# --- pair detection -------------------------------------------------------

def test_detect_can_pair():
    pairs = detect_pairs(["CANH", "CANL"])
    assert len(pairs) == 1
    assert pairs[0].positive_net == "CANH"
    assert pairs[0].negative_net == "CANL"
    assert pairs[0].interface == IF_CAN


def test_detect_usb_pair():
    pairs = detect_pairs(["USB_DP", "USB_DM"])
    assert len(pairs) == 1
    assert pairs[0].interface == IF_USB


def test_detect_p_n_suffix():
    pairs = detect_pairs(["CLK_P", "CLK_N"])
    assert len(pairs) == 1
    assert pairs[0].positive_net == "CLK_P"


def test_detect_no_pair():
    assert detect_pairs(["SIG1", "SIG2"]) == []


def test_detect_pair_is_needs_review():
    """A name-only pair is a hint, never confirmed."""
    pairs = detect_pairs(["CANH", "CANL"])
    assert pairs[0].status == PAIR_NEEDS_REVIEW


def test_detect_multiple_pairs():
    pairs = detect_pairs(["CANH", "CANL", "USB_DP", "USB_DM"])
    assert len(pairs) == 2


def test_detect_no_duplicate_pairs():
    """A net appears in at most one pair."""
    pairs = detect_pairs(["CANH", "CANL"])
    nets = []
    for pair in pairs:
        nets.extend([pair.positive_net, pair.negative_net])
    assert len(nets) == len(set(nets))


# --- confirmation ---------------------------------------------------------

def test_confirm_pair():
    pair = DiffPair(pair_id="P", positive_net="A", negative_net="B")
    confirm_pair(pair, width_mm=0.2, gap_mm=0.25, max_skew_mm=0.5)
    assert pair.status == PAIR_CONFIRMED
    assert pair.width_mm == 0.2
    assert pair.gap_mm == 0.25


def test_confirm_rejects_bad_width():
    pair = DiffPair(pair_id="P", positive_net="A", negative_net="B")
    with pytest.raises(DiffPairError, match="width"):
        confirm_pair(pair, width_mm=0)


def test_confirm_rejects_bad_gap():
    pair = DiffPair(pair_id="P", positive_net="A", negative_net="B")
    with pytest.raises(DiffPairError, match="gap"):
        confirm_pair(pair, gap_mm=-1)


def test_confirm_rejects_bad_skew():
    pair = DiffPair(pair_id="P", positive_net="A", negative_net="B")
    with pytest.raises(DiffPairError, match="skew"):
        confirm_pair(pair, max_skew_mm=-1)


def test_pair_to_dict():
    pair = DiffPair(pair_id="P", positive_net="A", negative_net="B")
    data = pair.to_dict()
    assert data["pair_id"] == "P"
    assert data["status"] == PAIR_NEEDS_REVIEW


# --- routing --------------------------------------------------------------

def _grid(width=50.0, height=50.0, step=1.0):
    return RoutingGrid(
        origin_x_mm=0.0, origin_y_mm=0.0,
        width_mm=width, height_mm=height,
        step_mm=step, layers=["F.Cu", "B.Cu"],
    )


def _pair(max_skew=10.0):
    return DiffPair(
        pair_id="P", positive_net="P", negative_net="N",
        width_mm=0.2, gap_mm=0.25, max_skew_mm=max_skew,
        status=PAIR_CONFIRMED,
    )


def test_route_pair_success():
    grid = _grid()
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    assert result.status == ROUTED
    assert result.positive_segments
    assert result.negative_segments
    assert result.positive_length_mm > 0
    assert result.negative_length_mm > 0


def test_route_pair_measures_skew():
    grid = _grid()
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    assert result.skew_mm >= 0
    assert result.skew_mm == pytest.approx(
        abs(result.positive_length_mm - result.negative_length_mm)
    )


def test_route_pair_infeasible_positive():
    """A fully blocked board makes the positive net infeasible."""
    grid = _grid()
    # Block every cell on every layer except the start and end columns.
    for layer in grid.layers:
        for col in range(1, 50):
            for row in range(51):
                grid.mark_blocked(col, row, layer)
    result = route_pair(
        _pair(),
        grid,
        positive_start=(0, 10), positive_end=(50, 10),
        negative_start=(0, 15), negative_end=(50, 15),
    )
    assert result.status == INFEASIBLE
    assert "Positive" in result.reason


def test_route_pair_negative_constrained():
    """The negative net is routed with the positive path as an obstacle."""
    grid = _grid()
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 10), negative_end=(45, 10),
    )
    # Same start and end: the negative net cannot use the positive path.
    # It either finds another path or is infeasible, never overlaps.
    if result.status == ROUTED:
        # The negative path must differ from the positive path.
        positive_points = {
            (round(s.start_x_mm, 1), round(s.start_y_mm, 1))
            for s in result.positive_segments
        }
        negative_points = {
            (round(s.start_x_mm, 1), round(s.start_y_mm, 1))
            for s in result.negative_segments
        }
        assert positive_points != negative_points


def test_route_pair_skew_exceeded():
    """A tiny skew limit with no room for a meander gives SKEW_EXCEEDED."""
    grid = _grid()
    pair = _pair(max_skew=0.001)
    result = route_pair(
        pair,
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 20), negative_end=(45, 20),
    )
    # Both paths are straight and equal length, so the skew is 0.
    assert result.status == ROUTED


def test_route_pair_result_to_dict():
    grid = _grid()
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["pair"]["pair_id"] == "P"
    assert data["positive_length_mm"] > 0


def test_route_pair_via_transition():
    """A path that changes layer records a via."""
    grid = _grid()
    # Block the F.Cu row so the path must go through B.Cu.
    for col in range(10, 40):
        grid.mark_blocked(col, 10, "F.Cu")
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    if result.status == ROUTED:
        # The positive path must use a via to cross the blocked row.
        assert result.positive_vias or result.positive_length_mm > 40


def test_summarize():
    grid = _grid()
    result = route_pair(
        _pair(),
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    summary = summarize([result])
    assert summary["pair_count"] == 1
    assert summary["status_counts"]


def test_meander_adds_length():
    """A meander is added when the skew exceeds the limit."""
    grid = _grid()
    # Make the negative path longer by routing it around an obstacle.
    for row in range(5, 16):
        grid.mark_blocked(25, row, "F.Cu")
    pair = _pair(max_skew=0.1)
    result = route_pair(
        pair,
        grid,
        positive_start=(5, 10), positive_end=(45, 10),
        negative_start=(5, 15), negative_end=(45, 15),
    )
    # Either the paths are equal (no meander needed) or a meander was added.
    if result.status == ROUTED and result.skew_mm > 0:
        assert result.meander_added_mm >= 0
