"""Routing DRC validation (M15.16).

Runs KiCad DRC on the routed candidate through kicad-cli and normalizes the
result. Internal geometry validation stays separate from KiCad DRC.

When a baseline PCB is given, DRC also runs on a round-trip copy of the source
board written next to the routed board, and the validation status reflects only
violations introduced by the routing. The round-trip copy is needed because
pcbnew re-saves the board (zone fill, UUIDs) and because footprint library
resolution depends on the directory; comparing against the untouched source
file would report environment differences as routing errors.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..pcbnew_bridge import PCBNewBridge
from ..review.drc import DRCError, DRCReport, DRCViolation, run_kicad_drc

# Validation statuses.
PASS = "PASS"
FAIL = "FAIL"
WARNING = "WARNING"
INFO = "INFO"
NOT_VERIFIED = "NOT_VERIFIED"
NOT_APPLICABLE = "NOT_APPLICABLE"
# DRC is clean but the routing did not finish every net.
INCOMPLETE = "INCOMPLETE"

_ROUNDTRIP_SCRIPT = r'''
import sys

import pcbnew

board = pcbnew.LoadBoard(sys.argv[1])
pcbnew.SaveBoard(sys.argv[2], board)
'''


@dataclass
class RoutingValidation:
    status: str = NOT_VERIFIED
    drc_report: DRCReport | None = None
    baseline_report: DRCReport | None = None
    error: str = ""
    violation_count: int = 0
    unconnected_count: int = 0
    baseline_violation_count: int = 0
    new_violation_count: int = 0
    new_violations: list[DRCViolation] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "violation_count": self.violation_count,
            "unconnected_count": self.unconnected_count,
            "baseline_violation_count": self.baseline_violation_count,
            "new_violation_count": self.new_violation_count,
            "new_violations": [v.to_dict() for v in self.new_violations],
            "error": self.error,
            "drc": self.drc_report.to_dict() if self.drc_report else None,
            "baseline_drc": (
                self.baseline_report.to_dict() if self.baseline_report else None
            ),
        }


def _signature(violation: DRCViolation) -> tuple:
    """Stable identity of a violation across a board copy.

    KiCad DRC is not deterministic at the item-pair level: two runs on the same
    file can report the same violation count but pair different items (zone
    fill and threading). The violation type is stable, so the comparison uses
    the type only and compares counts per type.
    """
    return (violation.type, violation.severity)


def _item_uuids(violation: DRCViolation) -> set[str]:
    """UUIDs of the items in a violation, ignoring empty ones."""
    return {item.uuid for item in violation.items if item.uuid}


def _status_for(violations: list[DRCViolation],
                unconnected: list[DRCViolation]) -> str:
    if unconnected:
        return FAIL
    if any(v.severity == "error" for v in violations):
        return FAIL
    if violations:
        return WARNING
    return PASS


def _roundtrip_baseline(
    source_pcb: Path,
    routed_pcb: Path,
    bridge: PCBNewBridge | None = None,
) -> Path | None:
    """Write a pcbnew round-trip copy of the source board next to the routed one.

    Returns the copy path, or None when pcbnew is unavailable.
    """
    bridge = bridge or PCBNewBridge()
    if not bridge.available():
        return None
    target = Path(routed_pcb).parent / "routing_baseline.kicad_pcb"
    try:
        proc = subprocess.run(
            [bridge.resolve_python(), "-c", _ROUNDTRIP_SCRIPT,
             str(source_pcb), str(target)],
            capture_output=True, text=True, timeout=bridge.timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0 or not target.is_file():
        return None
    return target


def validate_routing(
    pcb_path: Path,
    kicad_cli: str | None = None,
    baseline_pcb: Path | None = None,
    unrouted_nets: list[str] | None = None,
) -> RoutingValidation:
    """Run KiCad DRC on the routed PCB.

    With a baseline PCB the status reflects only new violations; without one
    the status reflects every violation on the routed board.

    ``unrouted_nets`` lists the nets the router could not finish. DRC can be
    clean while nets are still unrouted, so that case is reported as
    INCOMPLETE instead of PASS: a clean DRC does not mean the board is routed.
    """
    try:
        report = run_kicad_drc(pcb_path, kicad_cli, schematic_parity=False)
    except DRCError as exc:
        return RoutingValidation(status=NOT_VERIFIED, error=str(exc))

    validation = RoutingValidation(
        drc_report=report,
        violation_count=len(report.violations),
        unconnected_count=len(report.unconnected_items),
    )
    has_unrouted = bool(unrouted_nets)

    if baseline_pcb is None:
        validation.status = _status_for(
            report.violations, report.unconnected_items
        )
        if validation.status == PASS and has_unrouted:
            validation.status = INCOMPLETE
        validation.new_violations = list(report.violations)
        validation.new_violation_count = len(report.violations)
        return validation

    # Compare against a round-trip copy in the same directory as the routed
    # board, so zone re-fill and footprint library resolution match.
    baseline_path = _roundtrip_baseline(Path(baseline_pcb), Path(pcb_path))
    if baseline_path is None:
        baseline_path = Path(baseline_pcb)

    try:
        baseline = run_kicad_drc(
            baseline_path, kicad_cli, schematic_parity=False
        )
    except DRCError as exc:
        # Baseline unavailable: fall back to the absolute status.
        validation.error = f"baseline DRC failed: {exc}"
        validation.status = _status_for(
            report.violations, report.unconnected_items
        )
        validation.new_violations = list(report.violations)
        validation.new_violation_count = len(report.violations)
        return validation

    validation.baseline_report = baseline
    validation.baseline_violation_count = len(baseline.violations)

    # Compare by item UUID first: existing objects keep their UUIDs across the
    # board copy, so a violation whose items all existed on the baseline board
    # is pre-existing even when DRC pairs the items differently between runs.
    # A violation with any item that is not on the baseline board is new.
    baseline_uuids: set[str] = set()
    for violation in baseline.violations:
        baseline_uuids |= _item_uuids(violation)

    new_violations: list[DRCViolation] = []
    for violation in report.violations:
        uuids = _item_uuids(violation)
        if not uuids:
            # No UUIDs: fall back to the type comparison below.
            new_violations.append(violation)
            continue
        if not uuids <= baseline_uuids:
            new_violations.append(violation)

    # Fallback for violations without UUIDs: compare counts per type.
    def _counts(violations: list[DRCViolation]) -> dict[tuple, int]:
        counts: dict[tuple, int] = {}
        for violation in violations:
            key = _signature(violation)
            counts[key] = counts.get(key, 0) + 1
        return counts

    baseline_counts = _counts(baseline.violations)
    routed_counts = _counts(report.violations)
    for violation in report.violations:
        if _item_uuids(violation):
            continue
        key = _signature(violation)
        if routed_counts.get(key, 0) > baseline_counts.get(key, 0):
            new_violations.append(violation)
            routed_counts[key] -= 1

    baseline_unconnected = _counts(baseline.unconnected_items)
    routed_unconnected = _counts(report.unconnected_items)
    new_unconnected: list[DRCViolation] = []
    for violation in report.unconnected_items:
        key = _signature(violation)
        if routed_unconnected.get(key, 0) > baseline_unconnected.get(key, 0):
            new_unconnected.append(violation)
            routed_unconnected[key] -= 1

    validation.new_violations = new_violations
    validation.new_violation_count = len(new_violations)
    validation.status = _status_for(new_violations, new_unconnected)
    if validation.status == PASS and has_unrouted:
        validation.status = INCOMPLETE
    return validation
