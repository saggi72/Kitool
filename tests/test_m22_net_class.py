"""M22.2 tests: automatic net class engine.

Covers the classification (connectivity and pin functions beat naming), the
current-aware width calculation (the IPC-2221B model is reused, never
duplicated), the design margin, the manufacturing minimum, the config
loading and the summary.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.net_class import (  # noqa: E402
    NC_ANALOG,
    NC_CLOCK,
    NC_DIFFERENTIAL,
    NC_GROUND,
    NC_HIGH_CURRENT,
    NC_POWER,
    NC_SIGNAL,
    NC_UNKNOWN,
    STATUS_NEEDS_REVIEW,
    STATUS_NOT_VERIFIED,
    STATUS_SUGGESTED,
    NetClassConfig,
    NetClassError,
    build_net_class,
    classify_net,
    generate_net_classes,
    load_net_class_config,
    round_up_to_grid,
    summarize,
)
from phase1.pcb.track_sizing import width_for_current  # noqa: E402

CONFIG_PATH = ROOT / "src" / "phase1" / "config" / "net_class_rules.yaml"


# --- config ---------------------------------------------------------------

def test_load_config_from_file():
    config = load_net_class_config(CONFIG_PATH)
    assert config.default_oz == "1oz"
    assert config.rise_c == 10.0
    assert config.margin["POWER"] == pytest.approx(1.20)
    assert config.manufacturing_min_mm["SIGNAL"] == pytest.approx(0.15)
    assert config.class_names["POWER"] == "Power"
    assert config.name_hints["ground"]


def test_load_missing_config_gives_defaults(tmp_path):
    config = load_net_class_config(tmp_path / "missing.yaml")
    assert config.default_oz == "1oz"
    assert config.margin[NC_POWER] == 1.0


def test_load_none_gives_defaults():
    config = load_net_class_config(None)
    assert config.default_oz == "1oz"


def test_load_rejects_bad_schema(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("schema_version: 99\n", encoding="utf-8")
    with pytest.raises(NetClassError, match="schema_version"):
        load_net_class_config(path)


# --- classification -------------------------------------------------------

def test_ground_from_pin_name():
    classification, evidence, status = classify_net(
        "NET_1", pin_names=["GND"]
    )
    assert classification == NC_GROUND
    assert status == STATUS_SUGGESTED
    assert any("ground pin" in e for e in evidence)


def test_ground_from_name_is_needs_review():
    config = load_net_class_config(CONFIG_PATH)
    classification, _, status = classify_net("GND", config=config)
    assert classification == NC_GROUND
    assert status == STATUS_NEEDS_REVIEW


def test_power_from_pin_name():
    classification, _, status = classify_net("NET_1", pin_names=["VCC"])
    assert classification == NC_POWER
    assert status == STATUS_SUGGESTED


def test_power_from_name_is_needs_review():
    config = load_net_class_config(CONFIG_PATH)
    classification, _, status = classify_net("+5V", config=config)
    assert classification == NC_POWER
    assert status == STATUS_NEEDS_REVIEW


def test_high_current_from_current():
    classification, evidence, status = classify_net("NET_1", current_a=2.0)
    assert classification == NC_HIGH_CURRENT
    assert status == STATUS_SUGGESTED
    assert any("2.00 A" in e for e in evidence)


def test_signal_with_small_current():
    classification, _, status = classify_net("NET_1", current_a=0.01)
    assert classification == NC_SIGNAL
    assert status == STATUS_SUGGESTED


def test_clock_from_name():
    config = load_net_class_config(CONFIG_PATH)
    classification, _, status = classify_net("MCLK", config=config)
    assert classification == NC_CLOCK
    assert status == STATUS_NEEDS_REVIEW


def test_differential_from_name():
    config = load_net_class_config(CONFIG_PATH)
    classification, _, _ = classify_net("CANH", config=config)
    assert classification == NC_DIFFERENTIAL


def test_analog_from_adc_pin():
    classification, _, status = classify_net("NET_1", pin_names=["AIN0"])
    assert classification == NC_ANALOG
    assert status == STATUS_SUGGESTED


def test_unknown_without_evidence():
    classification, _, status = classify_net("NET_1")
    assert classification == NC_UNKNOWN
    assert status == STATUS_NOT_VERIFIED


def test_pin_evidence_beats_name():
    """A ground pin wins over a power-looking net name."""
    classification, _, _ = classify_net("+5V", pin_names=["GND"])
    assert classification == NC_GROUND


# --- width calculation ----------------------------------------------------

def test_width_reuses_ipc_model():
    """The engine uses width_for_current, not a second formula."""
    config = load_net_class_config(CONFIG_PATH)
    spec = build_net_class(NC_POWER, ["+5V"], 3.0, config, copper_oz="2oz")
    expected = width_for_current(3.0, copper_oz="2oz").width_mm
    assert spec.calculated_min_mm == pytest.approx(expected)


def test_design_width_applies_margin():
    config = load_net_class_config(CONFIG_PATH)
    spec = build_net_class(NC_POWER, ["+5V"], 3.0, config, copper_oz="2oz")
    assert spec.design_width_mm > spec.calculated_min_mm
    assert spec.margin == pytest.approx(1.20)


def test_design_width_never_below_manufacturing_min():
    config = load_net_class_config(CONFIG_PATH)
    spec = build_net_class(NC_SIGNAL, ["SIG"], 0.001, config)
    assert spec.design_width_mm >= spec.manufacturing_min_mm


def test_no_current_is_not_verified():
    config = load_net_class_config(CONFIG_PATH)
    spec = build_net_class(NC_POWER, ["+5V"], None, config)
    assert spec.status == STATUS_NOT_VERIFIED
    assert spec.calculated_min_mm is None
    assert any("no design current" in e for e in spec.evidence)


def test_2oz_is_narrower_than_1oz():
    config = load_net_class_config(CONFIG_PATH)
    one_oz = build_net_class(NC_POWER, ["+5V"], 3.0, config, copper_oz="1oz")
    two_oz = build_net_class(NC_POWER, ["+5V"], 3.0, config, copper_oz="2oz")
    assert two_oz.calculated_min_mm < one_oz.calculated_min_mm


def test_inner_layer_is_wider():
    config = load_net_class_config(CONFIG_PATH)
    config.layer = "external"
    external = build_net_class(NC_POWER, ["+5V"], 3.0, config)
    config.layer = "inner"
    inner = build_net_class(NC_POWER, ["+5V"], 3.0, config)
    assert inner.calculated_min_mm > external.calculated_min_mm


def test_build_rejects_unknown_classification():
    config = NetClassConfig()
    with pytest.raises(NetClassError, match="classification"):
        build_net_class("MAGIC", ["NET"], 1.0, config)


def test_round_up_to_grid():
    assert round_up_to_grid(0.683) == pytest.approx(0.70)
    assert round_up_to_grid(0.70) == pytest.approx(0.70)
    assert round_up_to_grid(0.0) == 0.0


# --- generate -------------------------------------------------------------

def test_generate_groups_by_classification_and_current():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["GND", "+5V", "SIG"],
        net_currents={"GND": 3.0, "+5V": 3.0, "SIG": 0.01},
        config=config,
        copper_oz="2oz",
    )
    by_class = {s.classification: s for s in specs}
    assert NC_GROUND in by_class
    assert NC_POWER in by_class
    assert NC_SIGNAL in by_class
    # GND and +5V carry the same current but different classifications.
    assert by_class[NC_GROUND].nets == ["GND"]
    assert by_class[NC_POWER].nets == ["+5V"]


def test_generate_same_class_same_current_shares_a_class():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["SIG_A", "SIG_B"],
        net_currents={"SIG_A": 0.01, "SIG_B": 0.01},
        config=config,
    )
    signal = [s for s in specs if s.classification == NC_SIGNAL]
    assert len(signal) == 1
    assert signal[0].nets == ["SIG_A", "SIG_B"]


def test_generate_different_current_makes_separate_classes():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["SIG_A", "SIG_B"],
        net_currents={"SIG_A": 0.01, "SIG_B": 0.5},
        config=config,
    )
    signal = [s for s in specs if s.classification == NC_SIGNAL]
    assert len(signal) == 2


def test_generate_without_currents_is_not_verified():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(["GND", "+5V"], config=config)
    assert all(s.status == STATUS_NOT_VERIFIED for s in specs)


def test_generate_uses_pin_names():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["NET_1"],
        net_pin_names={"NET_1": ["GND"]},
        config=config,
    )
    assert specs[0].classification == NC_GROUND
    # Without a current the width is not verified, even though the
    # classification itself is strong.
    assert specs[0].status == STATUS_NOT_VERIFIED


def test_generate_empty_design():
    assert generate_net_classes([]) == []


# --- summary --------------------------------------------------------------

def test_summarize():
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["GND", "+5V"],
        net_currents={"GND": 3.0, "+5V": 3.0},
        config=config,
        copper_oz="2oz",
    )
    summary = summarize(specs)
    assert summary["schema_version"] == 1
    assert summary["class_count"] == len(specs)
    assert summary["net_count"] == 2
    assert summary["classes"]


def test_spec_to_dict():
    config = load_net_class_config(CONFIG_PATH)
    spec = build_net_class(NC_POWER, ["+5V"], 3.0, config, copper_oz="2oz")
    data = spec.to_dict()
    assert data["classification"] == NC_POWER
    assert data["design_width_mm"] > 0
    assert data["nets"] == ["+5V"]


# --- real demo board ------------------------------------------------------

def test_power_module_net_classes():
    """The power module nets get current-aware classes."""
    config = load_net_class_config(CONFIG_PATH)
    specs = generate_net_classes(
        ["/VIN", "/SW", "/+5V", "GND", "/LED_A"],
        net_currents={
            "/VIN": 3.0, "/SW": 3.0, "/+5V": 3.0, "GND": 3.0, "/LED_A": 0.005,
        },
        config=config,
        copper_oz="2oz",
    )
    by_class = {s.classification: s for s in specs}
    # The 3 A nets are high current or power/ground.
    assert NC_HIGH_CURRENT in by_class or NC_POWER in by_class
    # The LED net is a signal net with a tiny width.
    assert by_class[NC_SIGNAL].design_width_mm < 0.2
    # Every class has a design width.
    for spec in specs:
        assert spec.design_width_mm is not None
        assert spec.design_width_mm >= spec.manufacturing_min_mm
