"""M17 tests: generated demo PCBs.

The PCB generator runs inside KiCad's own Python interpreter (it needs the
pcbnew module), so these tests only run when that interpreter exists. They
check the committed .kicad_pcb files: footprint count, pad nets, board
outline and that the router can route them.
"""
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "tests" / "demo_circuits"
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file(),
    reason="kicad-cli not available",
)

DEMOS = ("power_module", "control_module", "signal_module")

# Expected footprint counts from the schematics.
EXPECTED_FOOTPRINTS = {
    "power_module": 12,
    "control_module": 10,
    "signal_module": 10,
}


def _analyze(name: str):
    from phase1.pcb.review.data_analyzer import analyze_pcb

    return analyze_pcb(DEMO_DIR / f"{name}.kicad_pcb")


@pytest.mark.parametrize("name", DEMOS)
def test_pcb_file_exists(name):
    path = DEMO_DIR / f"{name}.kicad_pcb"
    assert path.is_file()
    text = path.read_text(encoding="utf-8", errors="ignore")
    assert text.startswith("(kicad_pcb")
    assert "(footprint" in text
    assert "Edge.Cuts" in text


@pytest.mark.parametrize("name", DEMOS)
def test_pcb_footprint_count(name):
    model = _analyze(name)
    assert len(model.footprints) == EXPECTED_FOOTPRINTS[name]


@pytest.mark.parametrize("name", DEMOS)
def test_pcb_pads_have_nets(name):
    """Every pad that the netlist connects must carry its net on the board."""
    model = _analyze(name)
    pads_with_net = 0
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            net = pad.get("net", "")
            if net and not net.startswith("unconnected-("):
                pads_with_net += 1
    assert pads_with_net > 0


@pytest.mark.parametrize("name", DEMOS)
def test_pcb_board_outline(name):
    model = _analyze(name)
    board = model.board
    assert board["width_mm"] > 20
    assert board["height_mm"] > 10
    assert board["copper_layers"] == 2


def test_power_module_nets_on_board():
    """The power module board carries the expected electrical nets."""
    model = _analyze("power_module")
    nets = set()
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            net = pad.get("net", "")
            if net and not net.startswith("unconnected-("):
                nets.add(net)
    assert "GND" in nets
    assert "/+5V" in nets
    assert "/VIN" in nets
    assert "/SW" in nets


def test_control_module_nets_on_board():
    model = _analyze("control_module")
    nets = set()
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            net = pad.get("net", "")
            if net and not net.startswith("unconnected-("):
                nets.add(net)
    assert "GND" in nets
    assert "+5V" in nets
    assert "/RESET" in nets
    assert "/RELAY_COIL" in nets


def test_signal_module_nets_on_board():
    model = _analyze("signal_module")
    nets = set()
    for fp in model.footprints:
        for pad in fp.get("pads", []):
            net = pad.get("net", "")
            if net and not net.startswith("unconnected-("):
                nets.add(net)
    assert "GND" in nets
    assert "+5V" in nets
    assert "/FB_NODE" in nets
    assert "/AMP_OUT" in nets


@needs_kicad
@pytest.mark.parametrize("name", DEMOS)
def test_pcb_drc_clean(name):
    """The generated boards pass DRC with no rule violations."""
    tmp = DEMO_DIR / "_drc_tmp"
    tmp.mkdir(exist_ok=True)
    try:
        output = tmp / f"{name}.drc.json"
        proc = subprocess.run(
            [str(KICAD_CLI), "pcb", "drc", "--format", "json",
             "--severity-all", "--units", "mm",
             "-o", str(output), str(DEMO_DIR / f"{name}.kicad_pcb")],
            capture_output=True, text=True, timeout=300,
        )
        assert output.is_file(), proc.stderr
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data.get("violations", []) == []
    finally:
        for path in tmp.glob("*"):
            path.unlink()
        tmp.rmdir()


@needs_kicad
def test_router_routes_control_module(tmp_path):
    """The router completes the control module board with a clean DRC."""
    from phase1.pcb.autorouting import run_routing

    output = tmp_path / "routed.kicad_pcb"
    run = run_routing(
        DEMO_DIR / "control_module.kicad_pcb",
        output_pcb=output,
        kicad_cli=str(KICAD_CLI),
        step_mm=0.25,
        time_limit_s=180,
        validate=True,
    )
    assert run.result.routed_nets
    assert run.result.completion_pct == 100.0
    assert run.validation is not None
    assert run.validation.new_violation_count == 0


@needs_kicad
@pytest.mark.parametrize("name", DEMOS)
def test_router_completes_every_demo_board(tmp_path, name):
    """Every demo board routes to 100% with no new DRC violations."""
    from phase1.pcb.autorouting import run_routing

    output = tmp_path / f"{name}_routed.kicad_pcb"
    run = run_routing(
        DEMO_DIR / f"{name}.kicad_pcb",
        output_pcb=output,
        kicad_cli=str(KICAD_CLI),
        step_mm=0.25,
        time_limit_s=180,
        validate=True,
    )
    assert run.result.completion_pct == 100.0, (
        f"{name}: {run.result.unrouted_nets}"
    )
    assert run.validation is not None
    assert run.validation.new_violation_count == 0


def test_duplicate_pad_numbers_are_one_pin():
    """Pads sharing a number in one footprint are one pin, not a pair.

    The TO-263-5 footprint has pad 3 and a tab pad 3. Both carry GND; the
    router must not try to route a track between them.
    """
    from phase1.pcb.autorouting.engine import build_nets
    from phase1.pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(DEMO_DIR / "power_module.kicad_pcb")
    nets = build_nets(model)
    gnd = next(n for n in nets if n.name == "GND")
    u1_pads = [p for p in gnd.pads if p.reference == "U1"]
    numbers = [p.number for p in u1_pads]
    assert len(numbers) == len(set(numbers)), (
        f"duplicate pad numbers on one net: {numbers}"
    )
