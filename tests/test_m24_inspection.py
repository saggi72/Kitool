"""M24 Phase 6 tests: visual PASS/FAIL inspection.

Covers the match inspection (PASS/WARNING/FAIL per match status), the
region inspection (fragmentation, compactness), the registration and
board boundary inspection, the aggregation and the finding contract.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.component_match import (  # noqa: E402
    FootprintCandidate,
    MatchResult,
    match_components,
)
from phase1.vision.inspection import (  # noqa: E402
    MAX_FRAGMENTATION,
    MIN_COMPACTNESS,
    SEVERITY_MAJOR,
    inspect_board,
    inspect_matches,
    inspect_regions,
    inspect_registration,
    run_inspection,
)
from phase1.vision.models import (  # noqa: E402
    AMBIGUOUS,
    FAIL,
    MATCHED,
    NOT_VERIFIED,
    PASS,
    UNMATCHED,
    WARNING,
    BoardBoundary,
    ComponentDetection,
    ComponentMatch,
    FunctionalRegion,
    RegistrationResult,
)
from phase1.vision.region_analysis import (  # noqa: E402
    RegionAnalysisResult,
    RegionComponent,
    analyze_regions,
)


def _detection(det_id="D1", x=100, y=100, w=50, h=30):
    return ComponentDetection(
        detection_id=det_id, x_mm=x, y_mm=y, width_mm=w, height_mm=h,
    )


def _candidate(ref="U1", x=125, y=115, w=50, h=30):
    return FootprintCandidate(
        reference=ref, footprint=f"Package:{ref}",
        x_mm=x, y_mm=y, width_mm=w, height_mm=h,
    )


def _match(status, ref="U1", det_id="D1"):
    return ComponentMatch(
        detection_id=det_id, reference=ref, status=status,
        confidence=0.8, evidence=["test evidence"],
    )


def _region(block="POWER", fragmentation=0.0, compactness=0.8):
    return FunctionalRegion(
        region_id=f"REGION-{block}", block_id=block,
        components=["U1", "C1"],
        x_mm=0, y_mm=0, width_mm=10, height_mm=10,
        compactness=compactness, fragmentation=fragmentation,
        status="SUGGESTED",
    )


# --- match inspection -----------------------------------------------------

def test_match_pass():
    result = MatchResult(matches=[_match(MATCHED)], matched_count=1)
    findings = inspect_matches(result)
    assert len(findings) == 1
    assert findings[0].status == PASS
    assert findings[0].rule_id == "VIS-001"


def test_match_unmatched_fails():
    result = MatchResult(matches=[_match(UNMATCHED, ref="")], unmatched_count=1)
    findings = inspect_matches(result)
    assert findings[0].status == FAIL
    assert findings[0].severity == SEVERITY_MAJOR


def test_match_ambiguous_warns():
    result = MatchResult(matches=[_match(AMBIGUOUS)], ambiguous_count=1)
    findings = inspect_matches(result)
    assert findings[0].status == WARNING


def test_match_finding_has_evidence():
    result = MatchResult(matches=[_match(MATCHED)], matched_count=1)
    finding = inspect_matches(result)[0]
    assert finding.evidence
    assert finding.components == ["U1"]


def test_match_empty():
    assert inspect_matches(MatchResult()) == []


# --- region inspection ----------------------------------------------------

def test_region_pass():
    result = RegionAnalysisResult(regions=[_region()])
    findings = inspect_regions(result)
    assert findings[0].status == PASS


def test_region_fragmented_warns():
    result = RegionAnalysisResult(
        regions=[_region(fragmentation=MAX_FRAGMENTATION + 0.1)]
    )
    findings = inspect_regions(result)
    assert findings[0].status == WARNING
    assert findings[0].rule_id == "VIS-004"


def test_region_scattered_warns():
    result = RegionAnalysisResult(
        regions=[_region(fragmentation=0.0, compactness=MIN_COMPACTNESS - 0.1)]
    )
    findings = inspect_regions(result)
    assert findings[0].status == WARNING
    assert findings[0].rule_id == "VIS-005"


def test_region_finding_has_coordinates():
    result = RegionAnalysisResult(regions=[_region()])
    finding = inspect_regions(result)[0]
    assert finding.components == ["U1", "C1"]


# --- registration inspection ----------------------------------------------

def test_registration_missing():
    findings = inspect_registration(None)
    assert findings[0].status == NOT_VERIFIED
    assert findings[0].rule_id == "VIS-007"


def test_registration_not_verified():
    result = RegistrationResult(status=NOT_VERIFIED, reason="aspect mismatch")
    findings = inspect_registration(result)
    assert findings[0].status == NOT_VERIFIED
    assert "aspect mismatch" in findings[0].evidence


def test_registration_pass():
    result = RegistrationResult(
        status="SUGGESTED", anchor_count=2,
        position_error_mm=0.1, confidence=0.9,
    )
    findings = inspect_registration(result)
    assert findings[0].status == PASS
    assert findings[0].rule_id == "VIS-008"


# --- board inspection -----------------------------------------------------

def test_board_missing():
    findings = inspect_board(None)
    assert findings[0].status == NOT_VERIFIED


def test_board_pass():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    findings = inspect_board(board)
    assert findings[0].status == PASS


# --- aggregation ----------------------------------------------------------

def test_run_inspection_pass():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    registration = RegistrationResult(
        status="SUGGESTED", anchor_count=2, confidence=0.9,
    )
    matches = MatchResult(matches=[_match(MATCHED)], matched_count=1)
    regions = RegionAnalysisResult(regions=[_region()])
    result = run_inspection(matches, regions, registration, board)
    assert result.status == PASS
    assert result.fail_count == 0


def test_run_inspection_fail_dominates():
    """One FAIL makes the whole inspection FAIL, even with passes."""
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(
        matches=[_match(MATCHED), _match(UNMATCHED, ref="", det_id="D2")],
        matched_count=1, unmatched_count=1,
    )
    result = run_inspection(match_result=matches, board_boundary=board)
    assert result.status == FAIL
    assert result.fail_count == 1


def test_run_inspection_warning():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(matches=[_match(AMBIGUOUS)], ambiguous_count=1)
    result = run_inspection(match_result=matches, board_boundary=board)
    assert result.status == WARNING


def test_run_inspection_nothing():
    result = run_inspection()
    assert result.status == NOT_VERIFIED


def test_run_inspection_counts():
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(matches=[_match(MATCHED)], matched_count=1)
    result = run_inspection(match_result=matches, board_boundary=board)
    total = (
        result.pass_count + result.fail_count
        + result.warning_count + result.not_verified_count
    )
    assert total == len(result.findings)


def test_run_inspection_to_dict():
    result = run_inspection()
    data = result.to_dict()
    assert data["schema_version"] == 1
    assert data["status"] == NOT_VERIFIED
    assert isinstance(data["findings"], list)


def test_finding_contract():
    """Every finding carries the full Kitool finding contract."""
    board = BoardBoundary(
        x_mm=0, y_mm=0, width_mm=1000, height_mm=500,
        confidence=0.9, status="SUGGESTED",
    )
    matches = MatchResult(
        matches=[_match(MATCHED), _match(UNMATCHED, ref="", det_id="D2")],
        matched_count=1, unmatched_count=1,
    )
    result = run_inspection(match_result=matches, board_boundary=board)
    for finding in result.findings:
        assert finding.rule_id
        assert finding.category
        assert finding.severity
        assert finding.status
        assert finding.description


def test_inspection_with_real_pipeline():
    """The inspection runs on the real Phase 4 and Phase 5 output."""
    detections = [
        _detection("D1", x=100, y=100),
        _detection("D2", x=300, y=100),
    ]
    candidates = [
        _candidate("U1", x=125, y=115),
        _candidate("R1", x=325, y=115),
    ]
    matches = match_components(detections, candidates)
    components = [
        RegionComponent("U1", "POWER", 10, 10),
        RegionComponent("C1", "POWER", 15, 12),
    ]
    regions = analyze_regions(components)
    result = run_inspection(match_result=matches, region_result=regions)
    assert result.status in (PASS, WARNING, FAIL)
    assert result.findings


# --- limits ---------------------------------------------------------------

def test_limits_are_sane():
    assert 0 < MAX_FRAGMENTATION < 1
    assert 0 < MIN_COMPACTNESS < 1
