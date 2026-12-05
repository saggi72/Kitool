from pathlib import Path

import pytest

from phase1.blocks import (
    BlockConfigError,
    build_hierarchy,
    classify_blocks,
    load_block_config,
)
from phase1.circuit import analyze_topology
from phase1.kicad import parse_netlist_xml

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
CONFIG = ROOT / "config" / "block_hierarchy.yaml"


def _run(name: str):
    config = load_block_config(CONFIG)
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    topology = analyze_topology(data.components, data.nets)
    assignments = classify_blocks(data.components, topology, config)
    hierarchy = build_hierarchy(data.components, data.nets, assignments, config)
    return data, assignments, hierarchy


def _blocks(hierarchy):
    return {b["block_id"]: b for b in hierarchy["blocks"]}


def _assignment(assignments, ref):
    return next(a for a in assignments if a.reference == ref)


def test_block_config_loads_and_validates():
    config = load_block_config(CONFIG)
    assert "POWER" in config.blocks
    assert config.blocks["DC_DC_CONVERTER"].parent == "POWER"
    assert config.children("POWER")
    assert config.ancestors("DC_DC_CONVERTER") == ["POWER"]


def test_block_config_rejects_unknown_parent(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "schema_version: 1\nblocks:\n  - id: A\n    parent: MISSING\n",
        encoding="utf-8",
    )
    with pytest.raises(BlockConfigError, match="unknown parent"):
        load_block_config(bad)


def test_block_config_rejects_unknown_role_target(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "schema_version: 1\nblocks:\n  - id: A\nrole_map:\n  MCU: NOPE\n",
        encoding="utf-8",
    )
    with pytest.raises(BlockConfigError, match="unknown block"):
        load_block_config(bad)


def test_dcdc_blocks_and_hierarchy():
    _, assignments, hierarchy = _run("dcdc_converter")
    blocks = _blocks(hierarchy)
    assert set(blocks["DC_DC_CONVERTER"]["components"]) == {"U1", "L1", "R1", "R2"}
    assert blocks["INPUT_PROTECTION"]["components"] == ["D1", "F1"]
    assert blocks["POWER_INPUT"]["components"] == ["J1"]
    assert blocks["DC_DC_CONVERTER"]["review_status"] == "SUGGESTED"
    assert blocks["DC_DC_CONVERTER"]["evidence"]
    assert blocks["DC_DC_CONVERTER"]["confidence"] > 0

    power = next(n for n in hierarchy["hierarchy"] if n["id"] == "POWER")
    child_ids = {c["id"] for c in power["children"]}
    assert {"DC_DC_CONVERTER", "INPUT_PROTECTION", "POWER_INPUT"} <= child_ids


def test_stm32_blocks_mcu_clock_comm():
    _, assignments, hierarchy = _run("stm32_can")
    blocks = _blocks(hierarchy)
    assert "U1" in blocks["MCU"]["components"]
    assert "Y1" in blocks["CLOCK_RESET"]["components"]
    assert blocks["CAN"]["components"] == ["U2"]
    assert blocks["OUTPUT_CONNECTOR"]["components"] == ["J1"]

    control = next(n for n in hierarchy["hierarchy"] if n["id"] == "CONTROL")
    assert {c["id"] for c in control["children"]} == {"CLOCK_RESET", "MCU"}
    comm = next(n for n in hierarchy["hierarchy"] if n["id"] == "COMMUNICATION")
    assert {c["id"] for c in comm["children"]} == {"CAN"}


def test_block_nets_and_dependencies():
    _, _, hierarchy = _run("stm32_can")
    blocks = _blocks(hierarchy)
    can = blocks["CAN"]
    assert "CAN_TX" in can["input_nets"]
    assert "CAN_RX" in can["output_nets"]
    assert "MCU" in can["dependencies"]
    assert "GND" not in can["input_nets"]
    assert "3V3" in can["input_nets"]


def test_multi_role_component_has_secondary_blocks():
    _, assignments, hierarchy = _run("mixed_signal")
    blocks = _blocks(hierarchy)
    # C1 is a power capacitor and a decoupling capacitor for the MCU.
    assert "C1" in blocks["POWER_DISTRIBUTION"]["components"]
    assert "C1" in blocks["MCU"]["components"]
    # U1 is the MCU; the mixed board has no crystal, so no CLOCK_RESET block.
    assert "U1" in blocks["MCU"]["components"]
    assert "CLOCK_RESET" not in blocks


def test_multi_role_component_in_stm32_board():
    _, assignments, hierarchy = _run("stm32_can")
    blocks = _blocks(hierarchy)
    # U1 is the MCU and also owns the clock/reset nets.
    assert "U1" in blocks["MCU"]["components"]
    assert "U1" in blocks["CLOCK_RESET"]["components"]
    assignment = _assignment(assignments, "U1")
    assert assignment.primary_block == "MCU"
    assert "CLOCK_RESET" in assignment.secondary_blocks


def test_unassigned_components_go_to_needs_review():
    config = load_block_config(CONFIG)
    data = parse_netlist_xml(FIXTURES / "stm32_can.xml")
    topology = analyze_topology(data.components, data.nets)
    # Remove all roles from J1 to simulate an unclassifiable component.
    for analysis in topology.component_analysis:
        if analysis.reference == "J1":
            analysis.roles = []
            analysis.status = "NEEDS_REVIEW"
    assignments = classify_blocks(data.components, topology, config)
    hierarchy = build_hierarchy(data.components, data.nets, assignments, config)
    blocks = _blocks(hierarchy)
    assert "J1" in blocks["NEEDS_REVIEW"]["components"]
    assert blocks["NEEDS_REVIEW"]["review_status"] == "NEEDS_REVIEW"


def test_every_block_has_evidence_and_review_status():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        _, _, hierarchy = _run(name)
        for block in hierarchy["blocks"]:
            assert block["review_status"] in {"SUGGESTED", "NEEDS_REVIEW"}
            assert block["evidence"], f"{name}:{block['block_id']}"
            assert 0.0 <= block["confidence"] <= 1.0


def test_block_components_exist_in_netlist():
    for name in ("dcdc_converter", "stm32_can", "analog_sensor",
                 "mosfet_driver", "mixed_signal"):
        data, _, hierarchy = _run(name)
        refs = {c.reference for c in data.components}
        net_names = {n.name for n in data.nets}
        for block in hierarchy["blocks"]:
            assert set(block["components"]) <= refs
            for net in block["input_nets"] + block["output_nets"] + block["internal_nets"]:
                assert net in net_names


def test_hierarchy_tree_only_contains_present_blocks():
    _, _, hierarchy = _run("mosfet_driver")
    ids = {b["block_id"] for b in hierarchy["blocks"]}

    def walk(nodes):
        for node in nodes:
            yield node["id"]
            yield from walk(node["children"])

    tree_ids = set(walk(hierarchy["hierarchy"]))
    assert ids <= tree_ids
