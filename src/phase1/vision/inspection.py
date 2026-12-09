"""Visual PASS/FAIL inspection (M24.6).

Turns the vision pipeline output into inspection findings. The findings
follow the Kitool finding contract: every finding has a rule id, a
category, a severity, a status, evidence and a suggested action.

The inspection never upgrades a weak observation to a PASS: a component
that the image does not confirm is a FAIL or a WARNING, never a PASS.
KiCad data stays authoritative: a visual FAIL means "the image does not
show what KiCad says", not "KiCad is wrong".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    AMBIGUOUS,
    FAIL,
    MATCHED,
    NOT_VERIFIED,
    PASS,
    PARTIALLY_MATCHED,
    UNMATCHED,
    WARNING,
    VisualInspectionFinding,
)

# Severity levels, ordered from the most to the least urgent.
SEVERITY_CRITICAL = "CRITICAL"
SEVERITY_MAJOR = "MAJOR"
SEVERITY_MINOR = "MINOR"
SEVERITY_INFO = "INFO"

# A region with a fragmentation above this is a placement warning.
MAX_FRAGMENTATION = 0.5

# A region with a compactness below this is a placement warning.
MIN_COMPACTNESS = 0.3


@dataclass
class InspectionResult:
    """Result of one visual inspection run."""

    findings: list[VisualInspectionFinding] = field(default_factory=list)
    status: str = NOT_VERIFIED
    pass_count: int = 0
    fail_count: int = 0
    warning_count: int = 0
    not_verified_count: int = 0

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "pass_count": self.pass_count,
            "fail_count": self.fail_count,
            "warning_count": self.warning_count,
            "not_verified_count": self.not_verified_count,
            "findings": [f.to_dict() for f in self.findings],
        }


def _add(result: InspectionResult, finding: VisualInspectionFinding) -> None:
    result.findings.append(finding)
    if finding.status == PASS:
        result.pass_count += 1
    elif finding.status == FAIL:
        result.fail_count += 1
    elif finding.status == WARNING:
        result.warning_count += 1
    else:
        result.not_verified_count += 1


def inspect_matches(match_result) -> list[VisualInspectionFinding]:
    """Inspect the component matches (Phase 4 output).

    MATCHED is a PASS; PARTIALLY_MATCHED and AMBIGUOUS are WARNINGs;
    UNMATCHED is a FAIL: KiCad has the component but the image does not
    confirm it.
    """
    findings: list[VisualInspectionFinding] = []
    for match in getattr(match_result, "matches", []) or []:
        if match.status == MATCHED:
            findings.append(VisualInspectionFinding(
                rule_id="VIS-001",
                category="component_presence",
                severity=SEVERITY_INFO,
                status=PASS,
                description=(
                    f"Component {match.reference} is confirmed by the image."
                ),
                subject=match.reference,
                components=[match.reference] if match.reference else [],
                evidence=list(match.evidence),
                confidence=match.confidence,
            ))
        elif match.status in (PARTIALLY_MATCHED, AMBIGUOUS):
            findings.append(VisualInspectionFinding(
                rule_id="VIS-002",
                category="component_presence",
                severity=SEVERITY_MINOR,
                status=WARNING,
                description=(
                    f"Component {match.reference or match.detection_id} "
                    "is only partially confirmed by the image."
                ),
                subject=match.reference or match.detection_id,
                components=[match.reference] if match.reference else [],
                evidence=list(match.evidence),
                confidence=match.confidence,
                suggested_action="Review the detection manually.",
            ))
        elif match.status == UNMATCHED:
            findings.append(VisualInspectionFinding(
                rule_id="VIS-003",
                category="component_presence",
                severity=SEVERITY_MAJOR,
                status=FAIL,
                description=(
                    f"Detection {match.detection_id} does not match any "
                    "KiCad footprint."
                ),
                subject=match.detection_id,
                evidence=list(match.evidence),
                confidence=match.confidence,
                suggested_action=(
                    "Check whether the component is missing, misplaced or "
                    "hidden by another part."
                ),
            ))
    return findings


def inspect_regions(region_result) -> list[VisualInspectionFinding]:
    """Inspect the functional regions (Phase 5 output).

    A fragmented or scattered region is a placement WARNING. A compact
    region is a PASS. The inspection does not judge whether the placement
    is electrically good: only whether the block is physically together.
    """
    findings: list[VisualInspectionFinding] = []
    for region in getattr(region_result, "regions", []) or []:
        if region.fragmentation > MAX_FRAGMENTATION:
            findings.append(VisualInspectionFinding(
                rule_id="VIS-004",
                category="functional_region",
                severity=SEVERITY_MINOR,
                status=WARNING,
                description=(
                    f"Block {region.block_id} is fragmented: "
                    f"fragmentation {region.fragmentation:.2f}."
                ),
                subject=region.region_id,
                components=list(region.components),
                coordinates={
                    "x_mm": region.x_mm, "y_mm": region.y_mm,
                    "width_mm": region.width_mm,
                    "height_mm": region.height_mm,
                },
                evidence=[
                    f"fragmentation {region.fragmentation:.2f}",
                    f"compactness {region.compactness:.2f}",
                ],
                confidence=0.6,
                suggested_action=(
                    "Consider grouping the block components; power and "
                    "thermal blocks may need deliberate spacing."
                ),
            ))
        elif region.compactness < MIN_COMPACTNESS:
            findings.append(VisualInspectionFinding(
                rule_id="VIS-005",
                category="functional_region",
                severity=SEVERITY_MINOR,
                status=WARNING,
                description=(
                    f"Block {region.block_id} is scattered: "
                    f"compactness {region.compactness:.2f}."
                ),
                subject=region.region_id,
                components=list(region.components),
                evidence=[f"compactness {region.compactness:.2f}"],
                confidence=0.5,
                suggested_action="Review the block placement.",
            ))
        else:
            findings.append(VisualInspectionFinding(
                rule_id="VIS-006",
                category="functional_region",
                severity=SEVERITY_INFO,
                status=PASS,
                description=(
                    f"Block {region.block_id} is physically together."
                ),
                subject=region.region_id,
                components=list(region.components),
                evidence=[
                    f"fragmentation {region.fragmentation:.2f}",
                    f"compactness {region.compactness:.2f}",
                ],
                confidence=0.7,
            ))
    return findings


def inspect_registration(registration_result) -> list[VisualInspectionFinding]:
    """Inspect the registration (Phase 3 output).

    A registration that is not verified blocks every coordinate-based
    finding: the inspection reports it and does not guess.
    """
    if registration_result is None:
        return [VisualInspectionFinding(
            rule_id="VIS-007",
            category="registration",
            severity=SEVERITY_MAJOR,
            status=NOT_VERIFIED,
            description="No registration was run.",
            suggested_action="Register the image to the PCB before inspection.",
        )]
    if registration_result.status == NOT_VERIFIED:
        return [VisualInspectionFinding(
            rule_id="VIS-007",
            category="registration",
            severity=SEVERITY_MAJOR,
            status=NOT_VERIFIED,
            description="The image is not registered to the PCB.",
            evidence=[registration_result.reason]
            if registration_result.reason else [],
            confidence=registration_result.confidence,
            suggested_action=(
                "Provide a KiCad render or two or more anchor points."
            ),
        )]
    return [VisualInspectionFinding(
        rule_id="VIS-008",
        category="registration",
        severity=SEVERITY_INFO,
        status=PASS,
        description="The image is registered to the PCB.",
        evidence=[
            f"anchors {registration_result.anchor_count}",
            f"position error {registration_result.position_error_mm:.2f} mm",
        ],
        confidence=registration_result.confidence,
    )]


def inspect_board(board_boundary) -> list[VisualInspectionFinding]:
    """Inspect the board boundary (Phase 2 output)."""
    if board_boundary is None or board_boundary.status == NOT_VERIFIED:
        return [VisualInspectionFinding(
            rule_id="VIS-009",
            category="board_boundary",
            severity=SEVERITY_MAJOR,
            status=NOT_VERIFIED,
            description="The board boundary was not detected.",
            suggested_action="Use a render with a transparent background.",
        )]
    return [VisualInspectionFinding(
        rule_id="VIS-010",
        category="board_boundary",
        severity=SEVERITY_INFO,
        status=PASS,
        description="The board boundary was detected.",
        evidence=[
            f"size {board_boundary.width_mm:.0f} x "
            f"{board_boundary.height_mm:.0f} px",
        ],
        confidence=board_boundary.confidence,
    )]


def run_inspection(
    match_result=None,
    region_result=None,
    registration_result=None,
    board_boundary=None,
) -> InspectionResult:
    """Run every visual inspection rule and aggregate the result.

    The overall status is FAIL when any finding fails, WARNING when any
    finding warns, PASS when every finding passes, and NOT_VERIFIED when
    nothing could be checked.
    """
    result = InspectionResult()
    for finding in inspect_board(board_boundary):
        _add(result, finding)
    for finding in inspect_registration(registration_result):
        _add(result, finding)
    for finding in inspect_matches(match_result):
        _add(result, finding)
    for finding in inspect_regions(region_result):
        _add(result, finding)

    if result.fail_count:
        result.status = FAIL
    elif result.warning_count:
        result.status = WARNING
    elif result.pass_count:
        result.status = PASS
    else:
        result.status = NOT_VERIFIED
    return result
