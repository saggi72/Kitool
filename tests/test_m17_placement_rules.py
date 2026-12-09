"""Tests for the demo PCB placement rules (M17).

Every rule is a pure function over netlist data, so these tests run without
KiCad. They check each rule on hand-built netlists and on the real demo
netlists.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "demo_circuits"))

import placement_rules as rules  # noqa: E402


# --- helpers --------------------------------------------------------------

def _components(*refs: str) -> dict[str, dict]:
    return {ref: {"value": "", "footprint": ""} for ref in refs}


def _nets(**kwargs) -> dict[str, list[tuple[str, str]]]:
    """Build a net table from net name -> list of 'REF.PIN' strings."""
    nets: dict[str, list[tuple[str, str]]] = {}
    for name, members in kwargs.items():
        nets[name] = [tuple(m.split(".")) for m in members]
    return nets


# --- R1: connectors -------------------------------------------------------

def test_is_connector_prefixes():
    assert rules.is_connector("J1")
    assert rules.is_connector("P2")
    assert rules.is_connector("CN3")
    assert rules.is_connector("CON4")
    assert not rules.is_connector("R1")
    assert not rules.is_connector("U1")
    assert not rules.is_connector("D1")


def test_connectors_listed_first():
    comps = _components("U1", "R1", "J1", "J2")
    nets = _nets(GND=["U1.1", "R1.1", "J1.1", "J2.1"])
    order = rules.order_components(comps, nets)
    assert order[:2] == ["J1", "J2"]


# --- power net detection --------------------------------------------------

def test_is_power_net():
    assert rules.is_power_net("GND")
    assert rules.is_power_net("+5V")
    assert rules.is_power_net("VCC")
    assert rules.is_power_net("VIN")
    assert rules.is_power_net("+3V3")
    assert not rules.is_power_net("/SW")
    assert not rules.is_power_net("/FB_NODE")
    assert not rules.is_power_net("/LED_A")


def test_is_ground_net():
    assert rules.is_ground_net("GND")
    assert rules.is_ground_net("AGND")
    assert rules.is_ground_net("VSS")
    assert not rules.is_ground_net("+5V")


# --- R2: signal flow ------------------------------------------------------

def test_signal_flow_starts_at_connector():
    comps = _components("J1", "R1", "U1", "R2", "J2")
    nets = _nets(
        IN=["J1.1", "R1.1"],
        MID=["R1.2", "U1.1"],
        OUT=["U1.2", "R2.1"],
        OUT2=["R2.2", "J2.1"],
    )
    order = rules.signal_flow_order(comps, nets)
    # The input connector comes first, the output connector last.
    assert order[0] == "J1"
    assert order[-1] == "J2"
    assert order.index("R1") < order.index("U1") < order.index("R2")


def test_signal_flow_covers_every_component():
    comps = _components("J1", "R1", "U1", "X9")
    nets = _nets(IN=["J1.1", "R1.1"], MID=["R1.2", "U1.1"])
    order = rules.signal_flow_order(comps, nets)
    assert sorted(order) == sorted(comps)


# --- R3: decoupling -------------------------------------------------------

def test_decoupling_cap_found():
    comps = _components("U1", "C1", "C2", "R1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["U1.4", "C1.2", "C2.2", "R1.2"],
        SIG=["U1.6", "R1.1"],
    )
    pairs = rules.decoupling_pairs(comps, nets)
    # C1 sits on VCC and GND with U1: it decouples U1.
    assert pairs.get("C1") == "U1"
    # C2 only touches GND, so it is not a decoupling cap.
    assert "C2" not in pairs


def test_decoupling_cap_placed_next_to_ic():
    comps = _components("J1", "U1", "C1", "R1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["J1.2", "U1.4", "C1.2", "R1.2"],
        SIG=["U1.6", "R1.1"],
    )
    order = rules.order_components(comps, nets)
    # The decoupling cap follows its IC directly.
    assert order.index("C1") == order.index("U1") + 1


# --- R4: signal clusters --------------------------------------------------

def test_signal_cluster_members():
    comps = _components("U1", "R1", "R2", "C1", "J1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["U1.4", "C1.2", "J1.2"],
        FB=["U1.2", "R1.1", "R2.1"],
        OUT=["U1.1", "R2.2"],
    )
    clusters = rules.signal_clusters(comps, nets)
    # R1 and R2 share signal nets with U1; C1 only shares power nets;
    # J1 is a connector and never part of a cluster.
    assert clusters["U1"] == ["R1", "R2"]


def test_cluster_parts_follow_ic():
    comps = _components("J1", "U1", "R1", "R2", "C1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["J1.2", "U1.4", "C1.2"],
        FB=["U1.2", "R1.1", "R2.1"],
    )
    order = rules.order_components(comps, nets)
    ic_index = order.index("U1")
    assert order.index("C1") == ic_index + 1
    assert order.index("R1") == ic_index + 2
    assert order.index("R2") == ic_index + 3


# --- R5: power chain ------------------------------------------------------

def test_power_chain_input_to_output():
    comps = _components("J1", "F1", "U1", "C1", "J2")
    nets = _nets(
        VIN=["J1.1", "F1.1"],
        VIN2=["F1.2", "U1.1"],
        OUT=["U1.2", "C1.1", "J2.1"],
        GND=["J1.2", "C1.2", "J2.2"],
    )
    order = rules.power_chain_order(comps, nets)
    assert order.index("J1") < order.index("F1")
    assert order.index("F1") < order.index("U1")


# --- combined order -------------------------------------------------------

def test_order_has_no_duplicates():
    comps = _components("J1", "U1", "C1", "R1", "R2", "D1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["J1.2", "U1.4", "C1.2", "D1.2"],
        FB=["U1.2", "R1.1", "R2.1"],
        OUT=["U1.1", "R2.2", "D1.1"],
    )
    order = rules.order_components(comps, nets)
    assert len(order) == len(set(order))
    assert sorted(order) == sorted(comps)


def test_order_is_deterministic():
    comps = _components("J1", "U1", "C1", "R1")
    nets = _nets(
        VCC=["U1.8", "C1.1"],
        GND=["J1.2", "U1.4", "C1.2"],
        FB=["U1.2", "R1.1"],
    )
    assert rules.order_components(comps, nets) == rules.order_components(comps, nets)


# --- real demo netlists ---------------------------------------------------

@pytest.fixture(scope="module")
def demo_netlists():
    """Export the demo netlists once and parse them."""
    import subprocess
    import xml.etree.ElementTree as ET

    kicad_cli = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
    if not kicad_cli.is_file():
        pytest.skip("kicad-cli not available")
    demo_dir = ROOT / "tests" / "demo_circuits"
    work = demo_dir / "_rules_work"
    work.mkdir(exist_ok=True)
    result = {}
    for name in ("power_module", "control_module", "signal_module"):
        xml = work / f"{name}.xml"
        proc = subprocess.run(
            [str(kicad_cli), "sch", "export", "netlist",
             "--format", "kicadxml", "-o", str(xml),
             str(demo_dir / f"{name}.kicad_sch")],
            capture_output=True, text=True, timeout=180,
        )
        assert proc.returncode == 0, proc.stderr
        root = ET.parse(xml).getroot()
        comps = {}
        for comp in root.findall("./components/comp"):
            ref = comp.get("ref", "")
            if ref and not ref.startswith("#"):
                comps[ref] = {"value": "", "footprint": ""}
        nets = {}
        for net in root.findall("./nets/net"):
            members = [
                (node.get("ref", ""), node.get("pin", ""))
                for node in net.findall("node")
                if not node.get("ref", "").startswith("#")
            ]
            if members:
                nets[net.get("name", "")] = members
        result[name] = (comps, nets)
    return result


def test_power_module_order(demo_netlists):
    comps, nets = demo_netlists["power_module"]
    order = rules.order_components(comps, nets)
    # Connectors first.
    assert order[0] == "J1"
    assert order[1] == "J2"
    # The regulator and its decoupling caps stay together.
    u1 = order.index("U1")
    assert "C1" in order[u1:u1 + 4]
    # The fuse comes before the regulator in the power chain.
    assert order.index("F1") < u1


def test_control_module_order(demo_netlists):
    comps, nets = demo_netlists["control_module"]
    order = rules.order_components(comps, nets)
    assert order[0] == "J1"
    # The MCU decoupling cap follows the MCU.
    u1 = order.index("U1")
    assert order[u1 + 1] == "C1"
    # The relay driver parts follow the MCU cluster.
    assert order.index("Q1") > u1
    assert order.index("R3") > u1


def test_signal_module_order(demo_netlists):
    comps, nets = demo_netlists["signal_module"]
    order = rules.order_components(comps, nets)
    # Connectors first.
    assert order[0] == "J1"
    assert order[1] == "J2"
    # The op-amp and its feedback parts stay together.
    u1 = order.index("U1")
    cluster = order[u1:u1 + 6]
    assert "R2" in cluster
    assert "R3" in cluster
    assert "C2" in cluster


def test_every_demo_order_is_complete(demo_netlists):
    for name, (comps, nets) in demo_netlists.items():
        order = rules.order_components(comps, nets)
        assert sorted(order) == sorted(comps), name
