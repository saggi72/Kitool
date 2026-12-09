"""M24 Phase 8 tests: inspection reporting.

Covers the JSON, Markdown and HTML reports, the annotated PNG output and
the full output set written into <out_dir>/vision/.
"""
import json
import sys
from pathlib import Path

import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.inspection import run_inspection  # noqa: E402
from phase1.vision.models import (  # noqa: E402
    MATCHED,
    PASS,
    BoardBoundary,
    ComponentMatch,
)
from phase1.vision.component_match import MatchResult  # noqa: E402
from phase1.vision.report import (  # noqa: E402
    VISION_FILES,
    save_annotated_png,
    write_vision_html,
    write_vision_json,
    write_vision_markdown,
    write_vision_output,
)


def _inspection():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(
        matches=[
            ComponentMatch(
                detection_id="D1", reference="U1", status=MATCHED,
                confidence=0.9, evidence=["position error 0.10 mm"],
            ),
        ],
        matched_count=1,
    )
    return run_inspection(match_result=matches, board_boundary=board)


def _array(height=50, width=60):
    array = np.zeros((height, width, 4), dtype=np.uint8)
    array[:, :, 3] = 255
    return array


# --- JSON -----------------------------------------------------------------

def test_json_written(tmp_path):
    path = tmp_path / "inspection.json"
    write_vision_json(path, _inspection())
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["status"] == PASS
    assert data["findings"]


def test_json_extra(tmp_path):
    path = tmp_path / "inspection.json"
    write_vision_json(path, _inspection(), extra={"image": "board.png"})
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["image"] == "board.png"


# --- Markdown -------------------------------------------------------------

def test_markdown_written(tmp_path):
    path = tmp_path / "inspection.md"
    write_vision_markdown(path, _inspection())
    text = path.read_text(encoding="utf-8")
    assert "# Vision Inspection Report" in text
    assert "PASS" in text
    assert "VIS-001" in text


def test_markdown_extra(tmp_path):
    path = tmp_path / "inspection.md"
    write_vision_markdown(path, _inspection(), extra={"image": "board.png"})
    assert "image: board.png" in path.read_text(encoding="utf-8")


# --- HTML -----------------------------------------------------------------

def test_html_written(tmp_path):
    path = tmp_path / "report.html"
    write_vision_html(path, _inspection())
    text = path.read_text(encoding="utf-8")
    assert "<!doctype html>" in text
    assert "Vision Inspection Report" in text
    assert "VIS-001" in text


def test_html_escapes_content(tmp_path):
    """A finding description with HTML characters is escaped."""
    inspection = _inspection()
    inspection.findings[0].description = "<script>alert(1)</script>"
    path = tmp_path / "report.html"
    write_vision_html(path, inspection)
    text = path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text


# --- annotated PNG --------------------------------------------------------

def test_annotated_png_written(tmp_path):
    path = tmp_path / "annotated.png"
    save_annotated_png(path, _array())
    assert path.is_file()
    assert path.stat().st_size > 0


def test_annotated_png_rgb_input(tmp_path):
    """An RGB array without alpha is accepted."""
    path = tmp_path / "annotated.png"
    save_annotated_png(path, np.zeros((20, 20, 3), dtype=np.uint8))
    assert path.is_file()


def test_annotated_png_grayscale_input(tmp_path):
    """A 2D grayscale array is accepted."""
    path = tmp_path / "annotated.png"
    save_annotated_png(path, np.zeros((20, 20), dtype=np.uint8))
    assert path.is_file()


# --- full output set ------------------------------------------------------

def test_output_set(tmp_path):
    target = write_vision_output(tmp_path, _inspection(), _array())
    assert target == tmp_path / "vision"
    for name in VISION_FILES:
        assert (target / name).is_file(), name


def test_output_set_without_image(tmp_path):
    target = write_vision_output(tmp_path, _inspection())
    assert (target / "vision_inspection.json").is_file()
    assert not (target / "vision_annotated.png").exists()


def test_output_set_extra(tmp_path):
    target = write_vision_output(
        tmp_path, _inspection(), extra={"image": "board.png"}
    )
    data = json.loads(
        (target / "vision_inspection.json").read_text(encoding="utf-8")
    )
    assert data["image"] == "board.png"


# --- contract -------------------------------------------------------------

def test_files_list():
    assert "vision_inspection.json" in VISION_FILES
    assert "vision_inspection_report.html" in VISION_FILES


def test_report_keeps_not_verified(tmp_path):
    """A NOT_VERIFIED finding is reported, never hidden."""
    inspection = run_inspection()
    path = tmp_path / "inspection.md"
    write_vision_markdown(path, inspection)
    text = path.read_text(encoding="utf-8")
    assert "NOT_VERIFIED" in text
