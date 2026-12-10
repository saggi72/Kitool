"""M25 Phase 7 tests: reporting and working-copy integration."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    ControllerConfig,
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.models import (  # noqa: E402
    MODE_APPLY_TO_WORKING_COPY,
)
from phase1.pcb.placement_feedback.report import (  # noqa: E402
    FEEDBACK_FILES,
    write_feedback_html,
    write_feedback_json,
    write_feedback_markdown,
    write_feedback_output,
)
from phase1.vision.models import VisualInspectionFinding  # noqa: E402

BOARD = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 100.0, "height_mm": 100.0}


def _fp(reference, x, y, w=5.0, h=5.0, locked=False, nets=None):
    return {
        "reference": reference, "x_mm": x, "y_mm": y,
        "rotation": 0.0, "locked": locked,
        "courtyard_local_w_mm": w, "courtyard_local_h_mm": h,
        "pads": [{"net": n} for n in (nets or [])],
    }


def _finding():
    return VisualInspectionFinding(
        rule_id="VIS-004", category="functional_region", severity="MINOR",
        status="WARNING", description="Block fragmented",
        components=["U1"], confidence=0.7,
    )


def _result():
    footprints = [
        _fp("U1", 10.0, 10.0, nets=["SPI_CLK"]),
        _fp("C1", 15.0, 10.0, w=3.0, h=2.0, nets=["SPI_CLK"]),
    ]
    return run_placement_feedback(
        [_finding()], footprints, BOARD,
        groups={"U1": ["U1", "C1"]},
        config=ControllerConfig(mode=MODE_APPLY_TO_WORKING_COPY),
    )


# --- JSON -----------------------------------------------------------------

def test_json_written(tmp_path):
    path = tmp_path / "feedback.json"
    write_feedback_json(path, _result())
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert "execution_status" in data


def test_json_extra(tmp_path):
    path = tmp_path / "feedback.json"
    write_feedback_json(path, _result(), extra={"board": "power_module"})
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["board"] == "power_module"


# --- Markdown -------------------------------------------------------------

def test_markdown_written(tmp_path):
    path = tmp_path / "feedback.md"
    write_feedback_markdown(path, _result())
    text = path.read_text(encoding="utf-8")
    assert "# Placement Feedback Report" in text
    assert "Baseline vs optimized" in text


def test_markdown_rejected_listed(tmp_path):
    result = _result()
    path = tmp_path / "feedback.md"
    write_feedback_markdown(path, result)
    text = path.read_text(encoding="utf-8")
    if result.rejected_candidates:
        assert "Rejected candidates" in text


# --- HTML -----------------------------------------------------------------

def test_html_written(tmp_path):
    path = tmp_path / "report.html"
    write_feedback_html(path, _result())
    text = path.read_text(encoding="utf-8")
    assert "<!doctype html>" in text
    assert "Placement Feedback Report" in text


def test_html_escapes(tmp_path):
    result = _result()
    result.stopping_reason = "<script>alert(1)</script>"
    path = tmp_path / "report.html"
    write_feedback_html(path, result)
    text = path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text


# --- output set -----------------------------------------------------------

def test_output_set(tmp_path):
    target = write_feedback_output(tmp_path, _result())
    assert target == tmp_path / "placement_feedback"
    for name in FEEDBACK_FILES:
        assert (target / name).is_file(), name


def test_files_list():
    assert "placement_feedback.json" in FEEDBACK_FILES
    assert "placement_feedback_report.html" in FEEDBACK_FILES


# --- working copy safety --------------------------------------------------

def test_source_pcb_never_modified(tmp_path):
    """The controller never writes to the source PCB."""
    source = tmp_path / "board.kicad_pcb"
    source.write_text("(kicad_pcb (version 20240108))", encoding="utf-8")
    before = source.read_bytes()
    footprints = [
        _fp("U1", 10.0, 10.0, nets=["SPI_CLK"]),
        _fp("C1", 15.0, 10.0, w=3.0, h=2.0, nets=["SPI_CLK"]),
    ]
    result = run_placement_feedback(
        [_finding()], footprints, BOARD,
        groups={"U1": ["U1", "C1"]},
        pcb_path=source,
        config=ControllerConfig(mode=MODE_APPLY_TO_WORKING_COPY),
    )
    assert source.read_bytes() == before
    if result.changeset is not None:
        assert result.changeset.source_board_hash
        assert result.changeset.rollback_reference == str(source)


def test_changeset_records_change(tmp_path):
    result = _result()
    if result.changeset is not None:
        change = result.changeset.changes[0]
        assert "reference" in change
        assert "from_x_mm" in change
        assert "to_x_mm" in change
