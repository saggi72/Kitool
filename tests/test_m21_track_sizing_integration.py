"""M21.1 tests: track sizing integrated into the M13 PCB review.

The tests cover the adapter (track sizing result -> PCB finding), the copper
weight detection, the NOT_VERIFIED behaviour when data is missing, and the
full review through the CLI entry point.

KiCad-dependent tests are skipped when kicad-cli is not installed.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.review.findings import (  # noqa: E402
    CAT_TRACK_SIZING,
    PCBFindingCollector,
)
from phase1.pcb.review.track_sizing_review import (  # noqa: E402
    copper_oz_from_thickness,
    run_track_sizing_review,
)
from phase1.pcb.track_sizing import ViaInfo  # noqa: E402

KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMO_DIR = ROOT / "tests" / "demo_circuits"
DEMOS = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
INTERF_U = DEMOS / "interf_u" / "interf_u.kicad_pcb"

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file(),
    reason="kicad-cli not available",
)


# --- copper weight detection ---------------------------------------------

def test_copper_oz_1oz():
    assert copper_oz_from_thickness(0.035) == "1oz"


def test_copper_oz_2oz():
    assert copper_oz_from_thickness(0.070) == "2oz"


def test_copper_oz_half_oz():
    assert copper_oz_from_thickness(0.0175) == "0.5oz"


def test_copper_oz_missing():
    assert copper_oz_from_thickness(None) is None
    assert copper_oz_from_thickness(0.0) is None


def test_copper_oz_non_standard():
    """A thickness far from every standard weight is not guessed."""
    assert copper_oz_from_thickness(0.5) is None


def test_copper_oz_within_tolerance():
    """A thickness within 20 percent of a standard weight maps to it."""
    # 0.038 mm is 8.6 percent above 1 oz.
    assert copper_oz_from_thickness(0.038) == "1oz"


# --- adapter: result -> finding ------------------------------------------

class _FakeModel:
    """Minimal model for the adapter tests."""

    def __init__(self, tracks, vias=None, net_classes=None,
                 net_class_by_net=None, copper_thickness_mm=None,
                 min_track_width_mm=None, min_via_drill_mm=None):
        self.tracks = tracks
        self.vias = vias or []
        self.net_classes = net_classes or []
        self.net_class_by_net = net_class_by_net or {}
        self.copper_thickness_mm = copper_thickness_mm
        self.design_settings = _FakeSettings(
            min_track_width_mm, min_via_drill_mm
        )


class _FakeSettings:
    def __init__(self, min_track_width_mm, min_via_drill_mm):
        self.min_track_width_mm = min_track_width_mm
        self.min_via_drill_mm = min_via_drill_mm


class _FakeTrack:
    def __init__(self, net, width_mm, length_mm=10.0, layer="F.Cu"):
        self.net = net
        self.width_mm = width_mm
        self.length_mm = length_mm
        self.layer = layer


def test_adapter_fail_becomes_finding():
    """A track too narrow for its current becomes a TS-001 FAIL finding."""
    model = _FakeModel(
        tracks=[_FakeTrack("+5V", 0.2)],
        copper_thickness_mm=0.035,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector, net_currents={"+5V": 2.0})
    findings = collector.all()
    ts001 = [f for f in findings if f.rule_id == "TS-001"]
    assert ts001
    assert ts001[0].status == "FAIL"
    assert ts001[0].category == CAT_TRACK_SIZING
    assert ts001[0].net == "+5V"


def test_adapter_pass_is_not_a_finding():
    """A passing rule is not reported: the review lists problems and gaps."""
    model = _FakeModel(
        tracks=[_FakeTrack("+5V", 2.0)],
        copper_thickness_mm=0.035,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector, net_currents={"+5V": 1.0})
    assert not [f for f in collector.all() if f.rule_id == "TS-001"]


def test_adapter_missing_current_not_verified():
    """Without current data TS-001 reports NOT_VERIFIED, never PASS."""
    model = _FakeModel(
        tracks=[_FakeTrack("+5V", 0.2)],
        copper_thickness_mm=0.035,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector)
    ts001 = [f for f in collector.all() if f.rule_id == "TS-001"]
    assert ts001
    assert ts001[0].status == "NOT_VERIFIED"


def test_adapter_missing_copper_not_verified():
    """Without a copper weight the current capacity cannot be computed."""
    model = _FakeModel(tracks=[_FakeTrack("+5V", 0.2)])
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector, net_currents={"+5V": 2.0})
    ts001 = [f for f in collector.all() if f.rule_id == "TS-001"]
    assert ts001
    assert ts001[0].status == "NOT_VERIFIED"
    assert any("copper" in e for e in ts001[0].evidence)


def test_adapter_explicit_copper_overrides_stackup():
    """An explicit copper weight is used even without a stackup."""
    model = _FakeModel(tracks=[_FakeTrack("+5V", 0.2)])
    collector = PCBFindingCollector()
    run_track_sizing_review(
        model, collector, net_currents={"+5V": 2.0}, copper_oz="1oz"
    )
    ts001 = [f for f in collector.all() if f.rule_id == "TS-001"]
    assert ts001
    assert ts001[0].status == "FAIL"


def test_adapter_net_class_minimum():
    """A track below the net class width becomes a TS-002 finding."""
    model = _FakeModel(
        tracks=[_FakeTrack("SIG", 0.15)],
        net_classes=[{"name": "Default", "track_width_mm": 0.25}],
        net_class_by_net={"SIG": "Default"},
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector)
    ts002 = [f for f in collector.all() if f.rule_id == "TS-002"]
    assert ts002
    assert ts002[0].status == "WARNING"


def test_adapter_board_minimum():
    """A track below the board minimum becomes a TS-006 finding."""
    model = _FakeModel(
        tracks=[_FakeTrack("SIG", 0.1)],
        min_track_width_mm=0.15,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector)
    ts006 = [f for f in collector.all() if f.rule_id == "TS-006"]
    assert ts006
    assert ts006[0].status == "WARNING"


def test_adapter_via_drill():
    """A via drill below the manufacturer minimum becomes TS-004."""
    model = _FakeModel(
        tracks=[_FakeTrack("SIG", 0.3)],
        vias=[ViaInfo(net="SIG", drill_mm=0.2)],
        min_via_drill_mm=0.3,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector)
    ts004 = [f for f in collector.all() if f.rule_id == "TS-004"]
    assert ts004
    assert ts004[0].status == "WARNING"


def test_adapter_rule_ids_do_not_collide():
    """Track sizing IDs (TS-xxx) never collide with power (PWR-xxx)."""
    model = _FakeModel(
        tracks=[_FakeTrack("+5V", 0.2)],
        copper_thickness_mm=0.035,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector, net_currents={"+5V": 2.0})
    for finding in collector.all():
        assert finding.rule_id.startswith("TS-")


def test_adapter_no_duplicate_findings():
    """Running the adapter twice gives unique finding IDs."""
    model = _FakeModel(
        tracks=[_FakeTrack("+5V", 0.2)],
        copper_thickness_mm=0.035,
    )
    collector = PCBFindingCollector()
    run_track_sizing_review(model, collector, net_currents={"+5V": 2.0})
    run_track_sizing_review(model, collector, net_currents={"+5V": 2.0})
    ids = [f.finding_id for f in collector.all()]
    assert len(ids) == len(set(ids))


# --- copper thickness from the board file --------------------------------

def test_read_copper_thickness_from_stackup(tmp_path):
    """The stackup thickness is read from the board file."""
    from phase1.pcb.review.data_analyzer import read_copper_thickness_mm

    board = tmp_path / "board.kicad_pcb"
    board.write_text(
        '(kicad_pcb\n'
        '  (setup\n'
        '    (stackup\n'
        '      (layer "F.SilkS" (type "Top Silk Screen"))\n'
        '      (layer "F.Cu" (type "copper") (thickness 0.070))\n'
        '      (layer "dielectric 1" (type "core") (thickness 1.51))\n'
        '      (layer "B.Cu" (type "copper") (thickness 0.070))\n'
        '    )\n'
        '  )\n'
        ')\n',
        encoding="utf-8",
    )
    assert read_copper_thickness_mm(board) == pytest.approx(0.070)


def test_read_copper_thickness_missing_stackup(tmp_path):
    from phase1.pcb.review.data_analyzer import read_copper_thickness_mm

    board = tmp_path / "board.kicad_pcb"
    board.write_text("(kicad_pcb (version 20250114))\n", encoding="utf-8")
    assert read_copper_thickness_mm(board) is None


def test_read_copper_thickness_missing_file(tmp_path):
    from phase1.pcb.review.data_analyzer import read_copper_thickness_mm

    assert read_copper_thickness_mm(tmp_path / "missing.kicad_pcb") is None


# --- full review through the engine --------------------------------------

@needs_kicad
def test_full_review_has_track_sizing_module():
    """run_pcb_review runs the track sizing module and records its count."""
    from phase1.pcb.review import run_pcb_review

    result = run_pcb_review(INTERF_U, kicad_cli=str(KICAD_CLI), run_drc=False)
    assert "track_sizing" in result.module_findings
    ts_findings = [
        f for f in result.findings if f.category == CAT_TRACK_SIZING
    ]
    assert ts_findings
    for finding in ts_findings:
        assert finding.rule_id.startswith("TS-")


@needs_kicad
def test_full_review_copper_thickness_detected():
    """The interf_u board stackup gives a 1 oz copper weight."""
    from phase1.pcb.review import run_pcb_review

    result = run_pcb_review(INTERF_U, kicad_cli=str(KICAD_CLI), run_drc=False)
    assert result.model.copper_thickness_mm == pytest.approx(0.035)


@needs_kicad
def test_full_review_with_currents(tmp_path):
    """With net currents the current capacity rule produces a real result."""
    from phase1.pcb.review import run_pcb_review

    result = run_pcb_review(
        INTERF_U,
        kicad_cli=str(KICAD_CLI),
        run_drc=False,
        net_currents={"VCC": 2.0},
        copper_oz="1oz",
    )
    ts001 = [f for f in result.findings if f.rule_id == "TS-001"]
    assert ts001
    # VCC is routed at 0.4 mm, which does not carry 2 A on 1 oz copper.
    assert any(f.status == "FAIL" for f in ts001)


@needs_kicad
def test_full_review_existing_rules_unchanged():
    """The track sizing module does not change the other review results."""
    from phase1.pcb.review import run_pcb_review

    result = run_pcb_review(INTERF_U, kicad_cli=str(KICAD_CLI), run_drc=False)
    # The eight original modules still run.
    for name in ("connectivity", "placement", "zone", "power", "thermal",
                 "routing", "dfm", "signal"):
        assert name in result.module_findings
    # Findings from other categories are still present.
    categories = {f.category for f in result.findings}
    assert "CONNECTIVITY" in categories or "POWER_INTEGRITY" in categories


@needs_kicad
def test_review_output_has_track_sizing_report(tmp_path):
    """The review output set includes track_sizing_report.json."""
    from phase1.pcb.review import run_pcb_review, write_pcb_review_output

    result = run_pcb_review(INTERF_U, kicad_cli=str(KICAD_CLI), run_drc=False)
    out = write_pcb_review_output(tmp_path, result, pcb_path=INTERF_U)
    report = out / "track_sizing_report.json"
    assert report.is_file()
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["category"] == CAT_TRACK_SIZING
    assert data["finding_count"] >= 1


# --- CLI integration ------------------------------------------------------

@needs_kicad
def test_cli_pcb_review_runs_track_sizing(tmp_path):
    """phase1 pcb-review produces the track sizing report."""
    from phase1.cli import main

    schematic = DEMOS / "interf_u" / "interf_u.kicad_sch"
    out = tmp_path / "out"
    code = main([
        "pcb-review", str(schematic),
        "--pcb", str(INTERF_U),
        "--output", str(out),
        "--kicad-cli", str(KICAD_CLI),
    ])
    assert code in (0, 2)
    reports = list(out.rglob("track_sizing_report.json"))
    assert reports
    data = json.loads(reports[0].read_text(encoding="utf-8"))
    assert data["finding_count"] >= 1


@needs_kicad
def test_cli_pcb_review_with_net_currents(tmp_path):
    """The --net-currents option feeds the current capacity rule."""
    from phase1.cli import main

    currents = tmp_path / "currents.json"
    currents.write_text('{"VCC": 2.0}', encoding="utf-8")
    schematic = DEMOS / "interf_u" / "interf_u.kicad_sch"
    out = tmp_path / "out"
    code = main([
        "pcb-review", str(schematic),
        "--pcb", str(INTERF_U),
        "--output", str(out),
        "--kicad-cli", str(KICAD_CLI),
        "--net-currents", str(currents),
        "--copper-oz", "1oz",
    ])
    assert code in (0, 2)
    reports = list(out.rglob("track_sizing_report.json"))
    assert reports
    data = json.loads(reports[0].read_text(encoding="utf-8"))
    ts001 = [f for f in data["findings"] if f["rule_id"] == "TS-001"]
    assert ts001
    assert any(f["status"] == "FAIL" for f in ts001)


@needs_kicad
def test_cli_pcb_review_bad_net_currents(tmp_path):
    """A broken --net-currents file fails with a clear error."""
    from phase1.cli import main

    currents = tmp_path / "currents.json"
    currents.write_text("not json", encoding="utf-8")
    schematic = DEMOS / "interf_u" / "interf_u.kicad_sch"
    code = main([
        "pcb-review", str(schematic),
        "--pcb", str(INTERF_U),
        "--output", str(tmp_path / "out"),
        "--net-currents", str(currents),
    ])
    assert code == 1
