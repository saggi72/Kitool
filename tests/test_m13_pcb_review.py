"""M13 PCB review tests: findings, data analyzer, DRC, review modules."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from phase1.pcb.review import (
    CAT_CONNECTIVITY,
    CAT_DFM,
    CAT_DRC,
    CAT_PLACEMENT,
    CAT_POWER,
    CAT_ROUTING,
    CAT_SIGNAL,
    CAT_THERMAL,
    CAT_ZONE,
    CRITICAL,
    ERROR,
    FAIL,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    PASS,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    DRCError,
    PCBAnalysisModel,
    PCBFinding,
    PCBFindingCollector,
    PCBReviewResult,
    PCBTrack,
    PCBVia,
    PCBZone,
    DesignSettings,
    analyze_pcb,
    build_recommendations,
    drc_to_findings,
    estimate_track_current,
    run_connectivity_review,
    run_dfm_review,
    run_kicad_drc,
    run_pcb_review,
    run_placement_review,
    run_power_review,
    run_routing_review,
    run_signal_review,
    run_thermal_review,
    run_zone_review,
    write_pcb_review_output,
)

ROOT = Path(__file__).resolve().parents[1]
DEMOS = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMO_PCB = DEMOS / "interf_u" / "interf_u.kicad_pcb"

needs_kicad = pytest.mark.skipif(
    not KICAD_CLI.is_file() or not DEMO_PCB.is_file(),
    reason="KiCad CLI or demo PCB not available",
)


# --- findings -------------------------------------------------------------

def test_finding_requires_valid_severity():
    with pytest.raises(ValueError, match="severity"):
        PCBFinding("F1", "R1", CAT_DFM, "CATASTROPHE", PASS, "d")


def test_finding_requires_valid_status():
    with pytest.raises(ValueError, match="status"):
        PCBFinding("F1", "R1", CAT_DFM, ERROR, "MAYBE", "d")


def test_finding_requires_valid_category():
    with pytest.raises(ValueError, match="category"):
        PCBFinding("F1", "R1", "NONSENSE", ERROR, FAIL, "d")


def test_finding_serializes():
    finding = PCBFinding(
        "F1", "R1", CAT_DFM, ERROR, FAIL, "desc",
        component="U1", net="GND", evidence=["e1"], confidence=0.9,
    )
    data = finding.to_dict()
    assert data["finding_id"] == "F1"
    assert data["severity"] == ERROR
    assert data["status"] == FAIL


def test_collector_assigns_unique_ids():
    collector = PCBFindingCollector()
    first = collector.add("R1", CAT_DFM, ERROR, FAIL, "d", subject="U1")
    second = collector.add("R1", CAT_DFM, ERROR, FAIL, "d", subject="U1")
    assert first.finding_id != second.finding_id


def test_collector_counts():
    collector = PCBFindingCollector()
    collector.add("R1", CAT_DFM, ERROR, FAIL, "d", subject="U1")
    collector.add("R2", CAT_POWER, WARNING, STATUS_WARNING, "d", subject="U2")
    assert collector.counts() == {ERROR: 1, WARNING: 1}
    assert collector.status_counts() == {FAIL: 1, STATUS_WARNING: 1}


# --- data analyzer --------------------------------------------------------

def test_track_length():
    track = PCBTrack(0.0, 0.0, 3.0, 4.0, 0.25)
    assert track.length_mm == pytest.approx(5.0)


def test_via_annular_ring():
    via = PCBVia(0.0, 0.0, 1.0, 0.6)
    assert via.annular_ring_mm == pytest.approx(0.2)


def test_model_net_metrics():
    model = PCBAnalysisModel()
    model.tracks = [
        PCBTrack(0.0, 0.0, 10.0, 0.0, 0.25, "F.Cu", "VCC"),
        PCBTrack(0.0, 0.0, 5.0, 0.0, 0.25, "B.Cu", "VCC"),
    ]
    model.vias = [PCBVia(0.0, 0.0, 1.0, 0.6, "VCC")]
    assert model.net_lengths()["VCC"] == pytest.approx(15.0)
    assert model.net_via_counts()["VCC"] == 1
    assert model.net_layers()["VCC"] == {"F.Cu", "B.Cu"}


@needs_kicad
def test_analyze_real_pcb():
    model = analyze_pcb(DEMO_PCB)
    assert model.kicad_version
    assert model.track_count > 0
    assert model.via_count > 0
    assert model.footprints
    assert model.design_settings.min_track_width_mm is not None


def test_analyze_missing_pcb(tmp_path):
    from phase1.pcb.pcbnew_bridge import PCBNewError

    with pytest.raises(PCBNewError, match="does not exist"):
        analyze_pcb(tmp_path / "missing.kicad_pcb")


# --- DRC ------------------------------------------------------------------

@needs_kicad
def test_run_kicad_drc():
    report = run_kicad_drc(DEMO_PCB, str(KICAD_CLI))
    assert report.kicad_version
    assert isinstance(report.violations, list)


def test_drc_missing_file(tmp_path):
    with pytest.raises(DRCError, match="does not exist"):
        run_kicad_drc(tmp_path / "missing.kicad_pcb")


@needs_kicad
def test_drc_to_findings():
    report = run_kicad_drc(DEMO_PCB, str(KICAD_CLI))
    collector = PCBFindingCollector()
    drc_to_findings(report, collector)
    for finding in collector.all():
        assert finding.category == CAT_DRC
        assert finding.verification_method == "KICAD_DRC"


# --- review modules -------------------------------------------------------

def _empty_model() -> PCBAnalysisModel:
    return PCBAnalysisModel(
        board={"x_mm": 0.0, "y_mm": 0.0, "width_mm": 50.0, "height_mm": 50.0},
        design_settings=DesignSettings(
            min_track_width_mm=0.2,
            min_via_size_mm=0.9,
            min_via_drill_mm=0.4,
            copper_edge_clearance_mm=0.5,
        ),
    )


def test_connectivity_unrouted_net():
    model = _empty_model()
    model.footprints = [
        {"reference": "U1", "fpid": "SOIC8", "pads": [
            {"number": "1", "net": "SIG", "x_mm": 0.0, "y_mm": 0.0},
            {"number": "2", "net": "SIG", "x_mm": 1.0, "y_mm": 0.0},
        ]},
    ]
    collector = PCBFindingCollector()
    run_connectivity_review(model, None, collector)
    rules = {f.rule_id for f in collector.all()}
    assert "CON-005" in rules  # unrouted net


def test_connectivity_pad_without_net():
    model = _empty_model()
    model.footprints = [
        {"reference": "U1", "fpid": "SOIC8", "pads": [
            {"number": "1", "net": "", "x_mm": 0.0, "y_mm": 0.0, "attribute": 0},
        ]},
    ]
    collector = PCBFindingCollector()
    run_connectivity_review(model, None, collector)
    assert any(f.rule_id == "CON-001" for f in collector.all())


def test_placement_outside_board():
    model = _empty_model()
    model.footprints = [
        {"reference": "U1", "fpid": "SOIC8", "x_mm": 100.0, "y_mm": 100.0,
         "courtyard_x_mm": 99.0, "courtyard_y_mm": 99.0,
         "courtyard_w_mm": 2.0, "courtyard_h_mm": 2.0, "pads": []},
    ]
    collector = PCBFindingCollector()
    run_placement_review(model, collector)
    assert any(f.rule_id == "PLC-002" for f in collector.all())


def test_placement_courtyard_overlap():
    model = _empty_model()
    model.footprints = [
        {"reference": "U1", "fpid": "A", "x_mm": 10.0, "y_mm": 10.0,
         "courtyard_x_mm": 9.0, "courtyard_y_mm": 9.0,
         "courtyard_w_mm": 4.0, "courtyard_h_mm": 4.0, "pads": []},
        {"reference": "U2", "fpid": "B", "x_mm": 11.0, "y_mm": 11.0,
         "courtyard_x_mm": 10.0, "courtyard_y_mm": 10.0,
         "courtyard_w_mm": 4.0, "courtyard_h_mm": 4.0, "pads": []},
    ]
    collector = PCBFindingCollector()
    run_placement_review(model, collector)
    assert any(f.rule_id == "PLC-003" for f in collector.all())


def test_zone_unassigned_component():
    model = _empty_model()
    model.footprints = [{"reference": "U1", "fpid": "A", "pads": []}]
    collector = PCBFindingCollector()
    run_zone_review(model, [], [], model.board, collector)
    assert any(f.rule_id == "ZON-001" for f in collector.all())


def test_power_track_below_netclass():
    model = _empty_model()
    model.net_classes = [{"name": "Default", "track_width_mm": 0.4,
                          "clearance_mm": 0.2}]
    model.tracks = [PCBTrack(0.0, 0.0, 5.0, 0.0, 0.2, "F.Cu", "VCC")]
    collector = PCBFindingCollector()
    run_power_review(model, collector)
    assert any(f.rule_id == "PWR-002" for f in collector.all())


def test_power_min_track_violation():
    model = _empty_model()
    model.tracks = [PCBTrack(0.0, 0.0, 5.0, 0.0, 0.1, "F.Cu", "VCC")]
    collector = PCBFindingCollector()
    run_power_review(model, collector)
    assert any(f.rule_id == "PWR-003" for f in collector.all())


def test_power_current_not_verified():
    model = _empty_model()
    collector = PCBFindingCollector()
    run_power_review(model, collector)
    assert any(f.rule_id == "PWR-006" and f.status == NOT_VERIFIED
               for f in collector.all())


def test_estimate_track_current():
    capacity = estimate_track_current(0.25)
    assert capacity is not None
    assert capacity > 0
    assert estimate_track_current(0.0) is None


def test_thermal_power_spacing():
    model = _empty_model()
    model.footprints = [
        {"reference": "Q1", "fpid": "SOT23", "x_mm": 10.0, "y_mm": 10.0, "pads": []},
        {"reference": "Q2", "fpid": "SOT23", "x_mm": 11.0, "y_mm": 10.0, "pads": []},
    ]
    collector = PCBFindingCollector()
    run_thermal_review(model, collector)
    assert any(f.rule_id == "THM-003" for f in collector.all())


def test_thermal_junction_not_verified():
    model = _empty_model()
    collector = PCBFindingCollector()
    run_thermal_review(model, collector)
    assert any(f.rule_id == "THM-005" and f.status == NOT_VERIFIED
               for f in collector.all())


def test_routing_long_net():
    model = _empty_model()
    model.tracks = [PCBTrack(0.0, 0.0, 250.0, 0.0, 0.25, "F.Cu", "SIG")]
    collector = PCBFindingCollector()
    run_routing_review(model, collector)
    assert any(f.rule_id == "RTG-001" for f in collector.all())


def test_routing_diff_pair_mismatch():
    model = _empty_model()
    model.tracks = [
        PCBTrack(0.0, 0.0, 100.0, 0.0, 0.25, "F.Cu", "USB_D+"),
        PCBTrack(0.0, 0.0, 50.0, 0.0, 0.25, "F.Cu", "USB_D-"),
    ]
    collector = PCBFindingCollector()
    run_routing_review(model, collector)
    assert any(f.rule_id == "RTG-004" for f in collector.all())


def test_routing_impedance_not_verified():
    model = _empty_model()
    collector = PCBFindingCollector()
    run_routing_review(model, collector)
    assert any(f.rule_id == "RTG-005" and f.status == NOT_VERIFIED
               for f in collector.all())


def test_dfm_missing_outline():
    model = PCBAnalysisModel()
    collector = PCBFindingCollector()
    run_dfm_review(model, collector)
    assert any(f.rule_id == "DFM-009" for f in collector.all())


def test_dfm_annular_ring():
    model = _empty_model()
    model.vias = [PCBVia(0.0, 0.0, 0.5, 0.45, "GND")]
    collector = PCBFindingCollector()
    run_dfm_review(model, collector)
    assert any(f.rule_id == "DFM-006" for f in collector.all())


def test_signal_long_clock():
    model = _empty_model()
    model.tracks = [PCBTrack(0.0, 0.0, 150.0, 0.0, 0.25, "F.Cu", "CLK_OUT")]
    collector = PCBFindingCollector()
    run_signal_review(model, collector)
    assert any(f.rule_id == "SIG-001" for f in collector.all())


def test_signal_crosstalk_not_verified():
    model = _empty_model()
    collector = PCBFindingCollector()
    run_signal_review(model, collector)
    assert any(f.rule_id == "SIG-004" and f.status == NOT_VERIFIED
               for f in collector.all())


# --- engine ---------------------------------------------------------------

@needs_kicad
def test_full_pcb_review():
    result = run_pcb_review(DEMO_PCB, kicad_cli=str(KICAD_CLI))
    assert result.model is not None
    assert result.findings
    assert result.drc_report is not None
    assert result.overall_status in {
        "PASS", "FAIL", "WARNING", "NEEDS_REVIEW", "NOT_VERIFIED",
    }


@needs_kicad
def test_review_never_modifies_pcb():
    before = DEMO_PCB.stat().st_mtime_ns
    run_pcb_review(DEMO_PCB, kicad_cli=str(KICAD_CLI), run_drc=False)
    assert DEMO_PCB.stat().st_mtime_ns == before


@needs_kicad
def test_review_output_files(tmp_path):
    result = run_pcb_review(DEMO_PCB, kicad_cli=str(KICAD_CLI), run_drc=False)
    out = write_pcb_review_output(tmp_path, result, DEMO_PCB)
    from phase1.pcb.review import REVIEW_FILES

    for name in REVIEW_FILES:
        assert (out / name).is_file(), name


def test_recommendations_from_findings():
    findings = [
        PCBFinding("F1", "R1", CAT_DFM, ERROR, FAIL, "d",
                   recommended_action="Fix it"),
        PCBFinding("F2", "R2", CAT_DFM, INFO, STATUS_INFO, "d"),
    ]
    recommendations = build_recommendations(findings)
    assert len(recommendations) == 1
    assert recommendations[0]["finding_id"] == "F1"
    assert recommendations[0]["human_approval_required"] is True


def test_review_result_overall_status():
    result = PCBReviewResult(
        status_counts={FAIL: 1, STATUS_WARNING: 2},
    )
    assert result.overall_status == "FAIL"
    result.status_counts = {STATUS_WARNING: 1}
    assert result.overall_status == "WARNING"
    result.status_counts = {NEEDS_REVIEW: 1}
    assert result.overall_status == "NEEDS_REVIEW"
    result.status_counts = {NOT_VERIFIED: 1}
    assert result.overall_status == "NOT_VERIFIED"
    result.status_counts = {PASS: 1}
    assert result.overall_status == "PASS"
