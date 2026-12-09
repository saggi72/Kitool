"""M18 tests: track sizing and routing rules.

The expected values come from the IPC-2221B charts and worked examples:

  - 1 A on 1 oz external copper at 10 C rise needs about 0.30 mm.
  - 2 A on 1 oz external copper at 10 C rise needs about 0.50 mm.
  - 3 A on 1 oz external copper at 10 C rise needs about 0.70 mm.
  - An inner layer needs about twice the width of an external layer.
  - 2 oz copper halves the width of 1 oz copper.

The routing rules are checked on hand-built track sets.
"""
import pytest

from phase1.pcb.track_sizing import (
    IPC_K_EXTERNAL,
    IPC_K_INNER,
    RoutingRuleResult,
    TrackInfo,
    ViaInfo,
    check_routing_rules,
    copper_thickness_mm,
    summarize,
    track_capacity_a,
    via_capacity_a,
    via_drill_for_current,
    voltage_spacing_mm,
    width_for_current,
)


# --- copper thickness -----------------------------------------------------

def test_copper_thickness_values():
    assert copper_thickness_mm("1oz") == pytest.approx(0.035)
    assert copper_thickness_mm("2oz") == pytest.approx(0.070)
    assert copper_thickness_mm("0.5oz") == pytest.approx(0.0175)


def test_copper_thickness_rejects_unknown():
    with pytest.raises(ValueError, match="Unknown copper weight"):
        copper_thickness_mm("7oz")


# --- IPC-2221 width for current ------------------------------------------

def test_width_1a_1oz_external():
    """1 A on 1 oz external copper at 10 C rise: about 0.30 mm."""
    sizing = width_for_current(1.0)
    assert sizing.width_mm == pytest.approx(0.30, abs=0.03)
    assert sizing.status == "CALCULATED"


def test_width_2a_1oz_external():
    """2 A on 1 oz external copper at 10 C rise: about 0.78 mm.

    Width scales as I^(1/0.725) = I^1.379, so doubling the current needs
    about 2.6x the width, not 2x.
    """
    sizing = width_for_current(2.0)
    assert sizing.width_mm == pytest.approx(0.78, abs=0.05)


def test_width_3a_1oz_external():
    """3 A on 1 oz external copper at 10 C rise: about 1.37 mm."""
    sizing = width_for_current(3.0)
    assert sizing.width_mm == pytest.approx(1.37, abs=0.10)


def test_width_scales_with_current():
    """Width grows as I^1.379, so it grows faster than linearly."""
    w1 = width_for_current(1.0).width_mm
    w2 = width_for_current(2.0).width_mm
    w4 = width_for_current(4.0).width_mm
    assert w1 < w2 < w4
    # Doubling the current needs 2^(1/0.725) = 2.6x the width.
    factor = 2.0 ** (1.0 / 0.725)
    assert w2 == pytest.approx(w1 * factor, rel=0.01)
    assert w4 == pytest.approx(w2 * factor, rel=0.01)


def test_inner_layer_needs_more_width():
    """The inner layer constant is half, so the width is about 2.6x."""
    external = width_for_current(1.0, layer="external").width_mm
    inner = width_for_current(1.0, layer="inner").width_mm
    ratio = inner / external
    expected = (IPC_K_EXTERNAL / IPC_K_INNER) ** (1.0 / 0.725)
    assert ratio == pytest.approx(expected, rel=0.01)


def test_2oz_halves_the_width():
    """Twice the copper thickness needs about half the width."""
    w1 = width_for_current(1.0, copper_oz="1oz").width_mm
    w2 = width_for_current(1.0, copper_oz="2oz").width_mm
    assert w2 == pytest.approx(w1 / 2.0, rel=0.01)


def test_higher_rise_allows_narrower_track():
    w10 = width_for_current(1.0, rise_c=10).width_mm
    w20 = width_for_current(1.0, rise_c=20).width_mm
    assert w20 < w10


def test_ipc2152_is_more_conservative():
    """IPC-2152 allows less current, so the width is larger."""
    ipc2221 = width_for_current(1.0, standard="ipc2221").width_mm
    ipc2152 = width_for_current(1.0, standard="ipc2152").width_mm
    assert ipc2152 > ipc2221
    assert ipc2152 == pytest.approx(ipc2221 / 0.8, rel=0.01)
    assert width_for_current(1.0, standard="ipc2152").notes


def test_width_rejects_bad_input():
    with pytest.raises(ValueError, match="positive"):
        width_for_current(0)
    with pytest.raises(ValueError, match="positive"):
        width_for_current(1.0, rise_c=0)
    with pytest.raises(ValueError, match="standard"):
        width_for_current(1.0, standard="mil-std")


def test_capacity_round_trip():
    """The capacity of the computed width covers the requested current."""
    for current in (0.5, 1.0, 2.0, 5.0):
        sizing = width_for_current(current)
        assert sizing.capacity_a >= current * 0.99


def test_capacity_zero_width():
    assert track_capacity_a(0) == 0.0
    assert track_capacity_a(-1) == 0.0


def test_sizing_to_dict():
    data = width_for_current(1.0).to_dict()
    assert data["current_a"] == 1.0
    assert data["width_mm"] > 0
    assert data["standard"] == "ipc2221"


# --- vias -----------------------------------------------------------------

def test_via_capacity_positive():
    assert via_capacity_a(0.3) > 0
    assert via_capacity_a(0.3) > via_capacity_a(0.2)


def test_via_drill_for_current_round_trip():
    """A via drilled to the computed size carries the current."""
    for current in (0.5, 1.0, 2.0):
        drill = via_drill_for_current(current)
        assert via_capacity_a(drill) >= current * 0.99


def test_via_zero_drill():
    assert via_capacity_a(0) == 0.0


# --- voltage spacing ------------------------------------------------------

def test_spacing_low_voltage():
    """Up to 30 V the external uncoated spacing is 0.10 mm."""
    assert voltage_spacing_mm(5) == pytest.approx(0.10)
    assert voltage_spacing_mm(30) == pytest.approx(0.10)


def test_spacing_50v():
    assert voltage_spacing_mm(50) == pytest.approx(0.60)


def test_spacing_150v():
    assert voltage_spacing_mm(150) == pytest.approx(0.60)


def test_spacing_170v():
    assert voltage_spacing_mm(170) == pytest.approx(1.25)


def test_spacing_500v():
    assert voltage_spacing_mm(500) == pytest.approx(2.50)


def test_spacing_interpolates():
    """Between 30 V and 50 V the value is interpolated."""
    value = voltage_spacing_mm(40)
    assert 0.10 < value < 0.60


def test_spacing_coated_is_less():
    """A coated board needs less spacing than an uncoated one."""
    assert voltage_spacing_mm(100, "B3") < voltage_spacing_mm(100, "B2")


def test_spacing_rejects_bad_input():
    with pytest.raises(ValueError, match="coating"):
        voltage_spacing_mm(10, "B9")
    with pytest.raises(ValueError, match="negative"):
        voltage_spacing_mm(-1)


# --- routing rules --------------------------------------------------------

def _tracks(*specs) -> list[TrackInfo]:
    return [TrackInfo(net=n, width_mm=w, length_mm=l) for n, w, l in specs]


def test_rt001_fails_narrow_track():
    results = check_routing_rules(
        _tracks(("+5V", 0.2, 10.0)),
        net_currents={"+5V": 2.0},
    )
    rt001 = [r for r in results if r.rule_id == "RT-001"]
    assert rt001[0].status == "FAIL"
    assert "required" in rt001[0].message


def test_rt001_passes_wide_track():
    results = check_routing_rules(
        _tracks(("+5V", 1.0, 10.0)),
        net_currents={"+5V": 2.0},
    )
    rt001 = [r for r in results if r.rule_id == "RT-001"]
    assert rt001[0].status == "PASS"


def test_rt001_not_verified_without_currents():
    results = check_routing_rules(_tracks(("+5V", 0.2, 10.0)))
    rt001 = [r for r in results if r.rule_id == "RT-001"]
    assert rt001[0].status == "NOT_VERIFIED"


def test_rt002_class_minimum():
    results = check_routing_rules(
        _tracks(("SIG", 0.15, 10.0)),
        net_min_widths={"SIG": 0.25},
    )
    rt002 = [r for r in results if r.rule_id == "RT-002"]
    assert rt002[0].status == "FAIL"


def test_rt003_voltage_spacing():
    results = check_routing_rules(
        _tracks(("HV", 0.3, 10.0)),
        net_voltages={"HV": 100},
        net_clearances={"HV": 0.2},
    )
    rt003 = [r for r in results if r.rule_id == "RT-003"]
    assert rt003[0].status == "FAIL"
    assert rt003[0].evidence["required_mm"] == pytest.approx(0.60)


def test_rt003_passes_with_enough_clearance():
    results = check_routing_rules(
        _tracks(("HV", 0.3, 10.0)),
        net_voltages={"HV": 100},
        net_clearances={"HV": 0.8},
    )
    rt003 = [r for r in results if r.rule_id == "RT-003"]
    assert rt003[0].status == "PASS"


def test_rt004_via_drill():
    results = check_routing_rules(
        _tracks(("SIG", 0.3, 10.0)),
        vias=[ViaInfo(net="SIG", drill_mm=0.2)],
        min_via_drill_mm=0.3,
    )
    rt004 = [r for r in results if r.rule_id == "RT-004"]
    assert rt004[0].status == "FAIL"


def test_rt005_length_matching():
    results = check_routing_rules(
        _tracks(("D+", 0.2, 50.0), ("D-", 0.2, 60.0)),
        matched_length_nets={"D+": 2.0, "D-": 2.0},
    )
    rt005 = [r for r in results if r.rule_id == "RT-005"]
    assert any(r.status == "FAIL" for r in rt005)


def test_rt005_passes_when_matched():
    results = check_routing_rules(
        _tracks(("D+", 0.2, 50.0), ("D-", 0.2, 50.5)),
        matched_length_nets={"D+": 2.0, "D-": 2.0},
    )
    rt005 = [r for r in results if r.rule_id == "RT-005"]
    assert all(r.status == "PASS" for r in rt005)


def test_rt006_board_minimum():
    results = check_routing_rules(
        _tracks(("SIG", 0.1, 10.0)),
        board_min_width_mm=0.15,
    )
    rt006 = [r for r in results if r.rule_id == "RT-006"]
    assert rt006[0].status == "FAIL"


def test_rt006_passes_above_minimum():
    results = check_routing_rules(
        _tracks(("SIG", 0.2, 10.0)),
        board_min_width_mm=0.15,
    )
    rt006 = [r for r in results if r.rule_id == "RT-006"]
    assert rt006[0].status == "PASS"


def test_rules_never_silently_pass():
    """With no data every rule reports NOT_VERIFIED, never PASS."""
    results = check_routing_rules([])
    for result in results:
        assert result.status == "NOT_VERIFIED", result.rule_id


def test_summarize():
    results = [
        RoutingRuleResult("RT-001", "PASS", "a", ""),
        RoutingRuleResult("RT-002", "FAIL", "b", ""),
        RoutingRuleResult("RT-003", "NOT_VERIFIED", "c", ""),
    ]
    summary = summarize(results)
    assert summary["total"] == 3
    assert summary["pass"] == 1
    assert summary["fail"] == 1
    assert summary["not_verified"] == 1
    assert summary["status"] == "FAIL"


def test_summarize_all_pass():
    results = [RoutingRuleResult("RT-001", "PASS", "a", "")]
    assert summarize(results)["status"] == "PASS"


def test_rule_result_to_dict():
    result = RoutingRuleResult("RT-001", "FAIL", "net", "msg", {"k": 1})
    data = result.to_dict()
    assert data["rule_id"] == "RT-001"
    assert data["evidence"] == {"k": 1}


# --- worked example: the power module ------------------------------------

def test_power_module_track_sizing():
    """The demo power module: 3 A output on 1 oz external copper."""
    sizing = width_for_current(3.0)
    # About 1.37 mm at 10 C rise. The demo uses 0.25 mm signal tracks, so
    # a 3 A net would need a much wider track.
    assert 1.2 < sizing.width_mm < 1.5
    # 2 oz copper halves it.
    sizing_2oz = width_for_current(3.0, copper_oz="2oz")
    assert sizing_2oz.width_mm == pytest.approx(sizing.width_mm / 2, rel=0.01)
