"""M25 apply tests: change set application to a working copy.

The tests run the real pcbnew export on a demo board copy and verify the
source PCB is unchanged. They skip when pcbnew is not available.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.apply import (  # noqa: E402
    apply_changeset,
    changeset_to_solution,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    PlacementChangeSet,
)

DEMO = ROOT / "tests" / "demo_circuits"


def _pcbnew_available() -> bool:
    try:
        from phase1.pcb.pcbnew_bridge import PCBNewBridge

        return PCBNewBridge().available()
    except Exception:
        return False


def _changeset(reference="D1", to_x=40.0, to_y=40.0):
    return PlacementChangeSet(
        changeset_id="CS-TEST",
        changes=[{
            "reference": reference,
            "from_x_mm": 33.5475,
            "from_y_mm": 40.915,
            "to_x_mm": to_x,
            "to_y_mm": to_y,
            "from_rotation": 0.0,
            "to_rotation": 0.0,
        }],
    )


# --- conversion -----------------------------------------------------------

def test_changeset_to_solution():
    solution = changeset_to_solution(_changeset())
    assert len(solution.component_placements) == 1
    placement = solution.component_placements[0]
    assert placement.reference == "D1"
    assert placement.x_mm == 40.0
    assert placement.provenance == "m25"


def test_changeset_to_solution_empty():
    solution = changeset_to_solution(PlacementChangeSet(changeset_id="CS-0"))
    assert solution.component_placements == []


# --- safety ---------------------------------------------------------------

def test_same_path_rejected(tmp_path):
    source = tmp_path / "board.kicad_pcb"
    source.write_text("(kicad_pcb)", encoding="utf-8")
    result = apply_changeset(source, _changeset(), source)
    assert result.status == "FAILED"
    assert "differ" in result.error


def test_empty_changeset_rejected(tmp_path):
    source = tmp_path / "board.kicad_pcb"
    source.write_text("(kicad_pcb)", encoding="utf-8")
    output = tmp_path / "out.kicad_pcb"
    result = apply_changeset(
        source, PlacementChangeSet(changeset_id="CS-0"), output
    )
    assert result.status == "FAILED"
    assert "no changes" in result.error


# --- real export ----------------------------------------------------------

pytestmark_export = pytest.mark.skipif(
    not _pcbnew_available(), reason="pcbnew not available"
)


@pytestmark_export
def test_apply_to_working_copy(tmp_path):
    """The change set applies to a copy; the source stays unchanged."""
    source = DEMO / "power_module.kicad_pcb"
    before = source.read_bytes()
    output = tmp_path / "power_module_working.kicad_pcb"
    result = apply_changeset(source, _changeset(), output)
    assert result.status == "COMPLETED", result.error
    assert result.ok
    assert output.is_file()
    assert "D1" in result.applied
    # The source PCB is unchanged.
    assert source.read_bytes() == before


@pytestmark_export
def test_applied_position_moved(tmp_path):
    """The moved footprint has the new position in the working copy."""
    source = DEMO / "power_module.kicad_pcb"
    output = tmp_path / "working.kicad_pcb"
    result = apply_changeset(source, _changeset(to_x=40.0, to_y=40.0), output)
    assert result.status == "COMPLETED", result.error

    from phase1.pcb.review.data_analyzer import analyze_pcb

    model = analyze_pcb(output)
    by_ref = {fp["reference"]: fp for fp in model.footprints}
    assert by_ref["D1"]["x_mm"] == pytest.approx(40.0, abs=0.01)
    assert by_ref["D1"]["y_mm"] == pytest.approx(40.0, abs=0.01)


@pytestmark_export
def test_unknown_reference_skipped(tmp_path):
    """A reference that is not on the board is reported as skipped."""
    source = DEMO / "power_module.kicad_pcb"
    output = tmp_path / "working.kicad_pcb"
    result = apply_changeset(source, _changeset(reference="X99"), output)
    assert result.status == "COMPLETED"
    assert result.skipped
    assert result.skipped[0]["reference"] == "X99"


@pytestmark_export
def test_tracks_preserved(tmp_path):
    """The working copy keeps every footprint of the source."""
    source = DEMO / "control_module.kicad_pcb"
    output = tmp_path / "working.kicad_pcb"
    result = apply_changeset(source, _changeset(), output)
    assert result.status == "COMPLETED", result.error
    assert result.source_footprints == result.output_footprints
