"""M19 tests: reference board analysis and placement matching.

The reference analysis measures how real designers place parts. These tests
check the metric functions on hand-built boards and on the committed demo
boards, so the comparison stays honest.

KiCad-dependent tests are skipped when kicad-cli is not installed.
"""
import json
import statistics
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "tests" / "demo_circuits"
sys.path.insert(0, str(DEMO_DIR))

KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMOS_DIR = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file(),
    reason="kicad-cli not available",
)

DEMOS = ("power_module", "control_module", "signal_module")


# --- metric helpers -------------------------------------------------------

def _close_ratio(centres: dict, net_members: dict, limit: float = 10.0) -> float:
    """The close pair ratio, computed the same way as the analysis scripts."""
    neighbours: dict[str, set[str]] = {ref: set() for ref in centres}
    for refs in net_members.values():
        for ref in refs:
            neighbours[ref].update(r for r in refs if r != ref)
    close = 0
    total = 0
    for ref, others in neighbours.items():
        x1, y1 = centres[ref]
        for other in others:
            if other <= ref:
                continue
            x2, y2 = centres[other]
            total += 1
            if ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5 <= limit:
                close += 1
    return close / total if total else 0.0


def test_close_ratio_all_close():
    centres = {"R1": (0.0, 0.0), "R2": (5.0, 0.0)}
    nets = {"N1": {"R1", "R2"}}
    assert _close_ratio(centres, nets) == 1.0


def test_close_ratio_all_far():
    centres = {"R1": (0.0, 0.0), "R2": (50.0, 0.0)}
    nets = {"N1": {"R1", "R2"}}
    assert _close_ratio(centres, nets) == 0.0


def test_close_ratio_mixed():
    centres = {"R1": (0.0, 0.0), "R2": (5.0, 0.0), "R3": (50.0, 0.0)}
    nets = {"N1": {"R1", "R2"}, "N2": {"R2", "R3"}}
    # Connected pairs: R1-R2 (5 mm, close) and R2-R3 (45 mm, far).
    # R1 and R3 share no net, so they are not a pair.
    assert _close_ratio(centres, nets) == pytest.approx(1 / 2)


def test_close_ratio_no_pairs():
    centres = {"R1": (0.0, 0.0)}
    assert _close_ratio(centres, {}) == 0.0


# --- committed demo boards ------------------------------------------------

@needs_kicad
@pytest.mark.parametrize("name", DEMOS)
def test_demo_close_ratio_meets_reference(name):
    """Every demo board keeps connected parts as close as real boards do.

    The reference mean for 10-30 part boards is 0.078; the demo boards must
    reach at least that.
    """
    from phase1.pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(DEMO_DIR / f"{name}.kicad_pcb")
    centres = {}
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        x, y = fp.get("x_mm"), fp.get("y_mm")
        if ref and x is not None and y is not None:
            centres[ref] = (float(x), float(y))
    net_members: dict[str, set[str]] = {}
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        if ref not in centres:
            continue
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if not net or net.startswith("unconnected-("):
                continue
            net_members.setdefault(net, set()).add(ref)
    ratio = _close_ratio(centres, net_members)
    assert ratio >= 0.078, f"{name}: close ratio {ratio} below reference 0.078"


@needs_kicad
@pytest.mark.parametrize("name", DEMOS)
def test_demo_connectors_near_edge(name):
    """Connectors sit near the board edge, like on the reference boards."""
    from phase1.pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(DEMO_DIR / f"{name}.kicad_pcb")
    board = model.board
    bx = board.get("x_mm", 0.0)
    by = board.get("y_mm", 0.0)
    bw = board.get("width_mm", 0.0)
    bh = board.get("height_mm", 0.0)
    distances = []
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        if not ref.upper().startswith(("J", "P", "CN", "CON")):
            continue
        x, y = fp.get("x_mm"), fp.get("y_mm")
        if x is None or y is None:
            continue
        distances.append(min(
            abs(x - bx), abs(x - (bx + bw)),
            abs(y - by), abs(y - (by + bh)),
        ))
    assert distances, f"{name}: no connectors"
    # The reference mean is 12 mm; allow up to 20 mm.
    assert statistics.mean(distances) <= 20.0


# --- reference analysis output -------------------------------------------

def test_reference_analysis_file_shape():
    """The committed analysis output has the expected shape when present."""
    path = ROOT / "output" / "reference_analysis" / "reference_analysis.json"
    if not path.is_file():
        pytest.skip("reference analysis not generated")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["boards"]
    for name, board in data["boards"].items():
        assert "component_count" in board
        assert "close_pair_ratio" in board


def test_best_placement_file_shape():
    """The best placement report records the chosen variant per demo."""
    path = ROOT / "output" / "reference_analysis" / "best_placement.json"
    if not path.is_file():
        pytest.skip("best placement not generated")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    for name in DEMOS:
        if name not in data["demos"]:
            continue
        entry = data["demos"][name]
        assert entry["completion_pct"] == 100.0
        assert entry["new_drc_violations"] == 0
