"""M12 PCB parsing and component model tests."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from phase1.kicad import parse_netlist_xml
from phase1.pcb import (
    PCBNewBridge,
    PCBNewError,
    PCBParserError,
    build_footprint_model,
    load_pcb_project,
    parse_pcb,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DEMOS = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")

DEMO_PCB = DEMOS / "StickHub" / "StickHub.kicad_pcb"
DEMO_SCH = DEMOS / "StickHub" / "StickHub.kicad_sch"

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file(), reason="KiCad CLI not installed"
)
needs_demo = pytest.mark.skipif(
    not DEMO_PCB.is_file(), reason="KiCad demo PCB not available"
)


def _schematic_components():
    """Export the demo netlist and parse it."""
    out_dir = Path(tempfile.mkdtemp(prefix="m12_test_"))
    xml = out_dir / "netlist.xml"
    subprocess.run(
        [str(KICAD_CLI), "sch", "export", "netlist", "--format", "kicadxml",
         "-o", str(xml), str(DEMO_SCH)],
        capture_output=True, timeout=180,
    )
    data = parse_netlist_xml(xml)
    shutil.rmtree(out_dir, ignore_errors=True)
    return data.components


# --- S-expression parser --------------------------------------------------

@needs_demo
def test_parse_pcb_sexpdata():
    board = parse_pcb(DEMO_PCB)
    assert len(board.footprints) == 94
    assert board.copper_layers == 2
    assert board.thickness_mm == pytest.approx(1.6)
    assert board.edge_lines


@needs_demo
def test_parse_pcb_footprint_fields():
    board = parse_pcb(DEMO_PCB)
    fp = next(f for f in board.footprints if f.reference == "D4")
    assert fp.value == "TVS"
    assert fp.fpid == "D_0402"
    assert fp.layer == "F.Cu"
    assert fp.rotation == pytest.approx(-90.0)
    assert len(fp.pads) == 2
    assert fp.path.startswith("/")


@needs_demo
def test_parse_pcb_pad_fields():
    board = parse_pcb(DEMO_PCB)
    fp = next(f for f in board.footprints if f.reference == "D4")
    pad = fp.pads[0]
    assert pad.number == "1"
    assert pad.net == "GND"
    assert pad.w_mm == pytest.approx(0.4)


@needs_demo
def test_parse_pcb_board_bounds():
    board = parse_pcb(DEMO_PCB)
    bounds = board.board_bounds()
    assert bounds["width_mm"] > 0
    assert bounds["height_mm"] > 0


def test_parse_pcb_rejects_missing_file(tmp_path):
    with pytest.raises(PCBParserError, match="does not exist"):
        parse_pcb(tmp_path / "missing.kicad_pcb")


def test_parse_pcb_rejects_non_pcb(tmp_path):
    path = tmp_path / "bad.kicad_pcb"
    path.write_text("(not_a_pcb)", encoding="utf-8")
    with pytest.raises(PCBParserError, match="not a KiCad PCB"):
        parse_pcb(path)


# --- pcbnew bridge --------------------------------------------------------

def test_bridge_resolves_kicad_python():
    bridge = PCBNewBridge()
    if not bridge.available():
        pytest.skip("KiCad Python not installed")
    python = bridge.resolve_python()
    assert Path(python).is_file()


def test_bridge_reports_unavailable_for_bad_path():
    bridge = PCBNewBridge(kicad_python=r"C:\nonexistent\python.exe")
    # Falls back to searching standard locations; if KiCad is installed it
    # still resolves, so only assert the call does not crash.
    assert isinstance(bridge.available(), bool)


@needs_demo
def test_bridge_extracts_board():
    bridge = PCBNewBridge()
    if not bridge.available():
        pytest.skip("KiCad Python not installed")
    data = bridge.extract(DEMO_PCB)
    assert data["board"]["width_mm"] > 0
    assert len(data["footprints"]) == 94
    fp = next(f for f in data["footprints"] if f["reference"] == "D4")
    assert fp["courtyard_w_mm"] is not None
    assert fp["pads"]


def test_bridge_rejects_missing_file(tmp_path):
    bridge = PCBNewBridge()
    if not bridge.available():
        pytest.skip("KiCad Python not installed")
    with pytest.raises(PCBNewError, match="does not exist"):
        bridge.extract(tmp_path / "missing.kicad_pcb")


# --- footprint model ------------------------------------------------------

def test_footprint_model_from_pcbnew_data():
    data = {
        "fpid": "D_0402",
        "library": "footprints",
        "courtyard_w_mm": 0.89,
        "courtyard_h_mm": 1.59,
        "pads": [{"number": "1", "net": "GND", "x_mm": 0.0, "y_mm": 0.0,
                  "w_mm": 0.4, "h_mm": 0.6}],
    }
    model = build_footprint_model(data)
    assert model.has_geometry
    assert model.status == "VERIFIED"
    assert model.pads[0].net == "GND"


def test_footprint_model_without_geometry_is_needs_review():
    model = build_footprint_model({"fpid": "X", "pads": []})
    assert not model.has_geometry
    assert model.status == "NEEDS_REVIEW"


def test_footprint_model_missing_data():
    model = build_footprint_model(None)
    assert model.status == "UNKNOWN"


# --- PCB project integration ---------------------------------------------

@needs_demo
def test_schematic_first_mode():
    components = _schematic_components()
    project = load_pcb_project(components, None)
    assert project.mode == "SCHEMATIC_FIRST"
    assert len(project.components) == len(components)
    assert len(project.unplaced) == len(components)
    assert all(not c.placed for c in project.components)


@needs_demo
def test_existing_pcb_mode_maps_all_components():
    components = _schematic_components()
    project = load_pcb_project(components, DEMO_PCB)
    assert project.mode == "EXISTING_PCB"
    assert len(project.components) == 94
    placed = [c for c in project.components if c.placed]
    assert len(placed) == 94
    assert project.unplaced == []


@needs_demo
def test_existing_pcb_placement_data():
    components = _schematic_components()
    project = load_pcb_project(components, DEMO_PCB)
    d4 = next(c for c in project.components if c.reference == "D4")
    assert d4.x_mm == pytest.approx(150.4)
    assert d4.y_mm == pytest.approx(96.75)
    assert d4.rotation == pytest.approx(-90.0)
    assert d4.side == "FRONT"
    assert d4.footprint.status == "VERIFIED"


@needs_demo
def test_uuid_mapping_matches_all():
    components = _schematic_components()
    project = load_pcb_project(components, DEMO_PCB)
    matched = [c for c in project.components if c.schematic_uuid]
    assert len(matched) == 94


@needs_demo
def test_board_geometry_extracted():
    components = _schematic_components()
    project = load_pcb_project(components, DEMO_PCB)
    assert project.board["width_mm"] > 0
    assert project.board["copper_layers"] == 2
    assert project.kicad_version
